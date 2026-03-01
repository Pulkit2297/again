import json
import os
import sys
from pathlib import Path
from typing import Any

import psycopg2
import redis
from flask import Flask, jsonify, request
from pydantic import BaseModel, Field, ValidationError

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from adapters import adapter_live_records, merged_deterministic_records, response_hash_payload
from common_py.protocol_common import deterministic_hash

app = Flask(__name__)

pg_conn = None
cache = None
SERVICE_API_KEY = os.getenv("SERVICE_API_KEY", "replace_me_service_key")
USE_LOCAL_FALLBACK = False
ALLOW_LIVE_DATASETS = os.getenv("ALLOW_LIVE_DATASETS", "false").lower() == "true"
local_cache: dict[str, str] = {}
local_datasets: list[dict[str, Any]] = []


def load_local_dataset_files() -> list[dict[str, Any]]:
    root = APP_DIR.parents[1]
    lib_dir = root / "datasets" / "library"
    files = sorted(lib_dir.glob("*.json"))
    datasets: list[dict[str, Any]] = []
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and "dataset_id" in payload and "data" in payload:
                datasets.append(payload)
        except Exception:
            continue
    return datasets


def init_connections() -> None:
    global pg_conn, cache, USE_LOCAL_FALLBACK
    try:
        pg_conn = psycopg2.connect(
            host=os.getenv("POSTGRES_HOST", "postgres"),
            dbname=os.getenv("POSTGRES_DB", "protocol_db"),
            user=os.getenv("POSTGRES_USER", "protocol"),
            password=os.getenv("POSTGRES_PASSWORD", "protocol"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
        )
    except Exception:
        USE_LOCAL_FALLBACK = True
    try:
        cache = redis.Redis(
            host=os.getenv("REDIS_HOST", "redis"),
            port=int(os.getenv("REDIS_PORT", "6379")),
            decode_responses=True,
            socket_connect_timeout=1,
        )
        cache.ping()
    except Exception:
        cache = None
        USE_LOCAL_FALLBACK = True


def cache_get(key: str) -> str | None:
    if cache is not None:
        return cache.get(key)
    return local_cache.get(key)


def cache_setex(key: str, _ttl: int, value: str) -> None:
    if cache is not None:
        cache.setex(key, _ttl, value)
        return
    local_cache[key] = value


def cache_delete(key: str) -> None:
    if cache is not None:
        cache.delete(key)
        return
    local_cache.pop(key, None)


class DatasetRegisterRequest(BaseModel):
    dataset_id: str = Field(min_length=2, max_length=128)
    version: str = Field(min_length=2, max_length=32)
    endpoint: str = Field(min_length=8, max_length=500)
    source_category: str = Field(min_length=2, max_length=64)
    reliability_weight: float = Field(ge=0, le=1)
    data: dict[str, Any]


def load_active_datasets() -> list[dict[str, Any]]:
    if USE_LOCAL_FALLBACK or pg_conn is None:
        return local_datasets
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            SELECT dataset_id, version, endpoint, source_category, reliability_weight, data
            FROM datasets
            WHERE active = TRUE
            ORDER BY dataset_id, version
            """
        )
        rows = cur.fetchall()

    datasets = []
    for dataset_id, version, endpoint, source_category, reliability_weight, data in rows:
        datasets.append(
            {
                "dataset_id": dataset_id,
                "version": version,
                "endpoint": endpoint,
                "source_category": source_category,
                "reliability_weight": float(reliability_weight),
                "data": data if isinstance(data, dict) else json.loads(data),
            }
        )
    return datasets


def observe_claim(dataset: dict[str, Any], claim: dict[str, Any]) -> dict[str, Any]:
    records = dataset.get("data", {}).get("records", {})
    claim_key = claim["claim_key"]
    candidate_keys = claim.get("candidate_keys", [claim_key])

    observed = None
    matched_key = None
    match_type = "none"

    for key in candidate_keys:
        if key in records:
            observed = records[key]
            matched_key = key
            match_type = "exact_or_alias"
            break

    if observed is None:
        normalized_records = {normalize_key(k): (k, v) for k, v in records.items()}
        for key in candidate_keys:
            nk = normalize_key(key)
            if nk in normalized_records:
                matched_key, observed = normalized_records[nk]
                match_type = "normalized"
                break

    return {
        "claim_id": claim["id"],
        "claim_key": claim_key,
        "dataset_id": dataset["dataset_id"],
        "dataset_version": dataset["version"],
        "endpoint": dataset["endpoint"],
        "source_category": dataset["source_category"],
        "reliability_weight": dataset["reliability_weight"],
        "observed_value": observed,
        "normalized_observed_value": observed,
        "matched_record_key": matched_key,
        "match_type": match_type,
        "dataset_response_hash": deterministic_hash(response_hash_payload(records)),
    }


def normalize_key(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return {"status": "ok", "service": "dataset-connector"}, 200


@app.get("/datasets/active")
def active_datasets() -> tuple[Any, int]:
    cached = cache_get("datasets:active")
    if cached:
        payload = json.loads(cached)
        return jsonify(payload), 200

    datasets = load_active_datasets()
    registry_hash = deterministic_hash(
        [{"dataset_id": d["dataset_id"], "version": d["version"], "data": d["data"]} for d in datasets]
    )
    payload = {"datasets": datasets, "dataset_registry_hash": registry_hash}
    cache_setex("datasets:active", 30, json.dumps(payload))
    return jsonify(payload), 200


@app.post("/datasets/register")
def register_dataset() -> tuple[Any, int]:
    if request.headers.get("x-service-api-key") != SERVICE_API_KEY:
        return jsonify({"error": "unauthorized"}), 401
    if request.headers.get("x-role", "") not in ("admin", "provider"):
        return jsonify({"error": "forbidden"}), 403

    try:
        payload = DatasetRegisterRequest.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    if USE_LOCAL_FALLBACK or pg_conn is None:
        local_datasets.append(payload.model_dump())
        cache_delete("datasets:active")
        return jsonify({"status": "registered", "mode": "local-fallback"}), 201

    with pg_conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO datasets (dataset_id, version, endpoint, source_category, reliability_weight, data, active)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, TRUE)
            """,
            (
                payload.dataset_id,
                payload.version,
                payload.endpoint,
                payload.source_category,
                payload.reliability_weight,
                json.dumps(payload.data),
            ),
        )
    pg_conn.commit()
    cache_delete("datasets:active")
    return jsonify({"status": "registered"}), 201


@app.post("/datasets/query")
def query_datasets() -> tuple[Any, int]:
    body = request.get_json(force=True, silent=False) or {}
    claims = body.get("claims", [])
    if not isinstance(claims, list):
        return jsonify({"error": "claims must be a list"}), 400

    datasets = load_active_datasets()
    claim_keys = sorted(
        {
            key
            for claim in claims
            for key in claim.get("candidate_keys", [])
            if isinstance(key, str) and key
        }
    )
    hydrated_datasets: list[dict[str, Any]] = []
    for dataset in datasets:
        snapshot_records = dataset.get("data", {}).get("records", {})
        live_cache_key = f"dataset:live:{dataset['dataset_id']}:{dataset['version']}:{deterministic_hash(claim_keys)}"
        cached_live = cache_get(live_cache_key)
        if cached_live:
            live_records = json.loads(cached_live)
        elif ALLOW_LIVE_DATASETS:
            live_records = adapter_live_records(dataset["dataset_id"], claim_keys)
            cache_setex(live_cache_key, 300, json.dumps(live_records))
        else:
            live_records = {}

        merged_records = merged_deterministic_records(snapshot_records, live_records)
        hydrated = dict(dataset)
        hydrated["data"] = {"records": merged_records}
        hydrated_datasets.append(hydrated)

    observations: list[dict[str, Any]] = []
    for claim in sorted(claims, key=lambda c: c.get("id", "")):
        for dataset in sorted(hydrated_datasets, key=lambda d: (d["dataset_id"], d["version"])):
            cache_key = (
                f"dataset:obs:{dataset['dataset_id']}:{dataset['version']}:"
                f"{claim.get('claim_key', '')}:{claim.get('id', '')}"
            )
            cached = cache_get(cache_key)
            if cached:
                observations.append(json.loads(cached))
                continue
            observation = observe_claim(dataset, claim)
            cache_setex(cache_key, 120, json.dumps(observation))
            observations.append(observation)

    return jsonify({"observations": observations}), 200


if __name__ == "__main__":
    local_datasets.extend(load_local_dataset_files())
    init_connections()
    port = int(os.getenv("DATASET_CONNECTOR_PORT", "8083"))
    app.run(host="0.0.0.0", port=port)
