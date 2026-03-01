import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import psycopg2
import redis
import requests
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from pydantic import BaseModel, Field, ValidationError

from services.ai_service import AIServiceError, generate_ai_answer
from services.claim_extractor import ClaimExtractionError, extract_atomic_claims

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}, r"/health": {"origins": "*"}})
rate_limit = f"{os.getenv('GATEWAY_RATE_LIMIT_MAX', '120')} per minute"
limiter = Limiter(get_remote_address, app=app, default_limits=[rate_limit])

CLAIM_EXTRACTOR_URL = os.getenv("CLAIM_EXTRACTOR_URL", "http://localhost:8081")
VERIFICATION_ENGINE_URL = os.getenv("VERIFICATION_ENGINE_URL", "http://localhost:8082")
DATASET_CONNECTOR_URL = os.getenv("DATASET_CONNECTOR_URL", "http://localhost:8083")
ZK_PROOF_SERVICE_URL = os.getenv("ZK_PROOF_SERVICE_URL", "http://localhost:8084")
BLOCKCHAIN_SERVICE_URL = os.getenv("BLOCKCHAIN_SERVICE_URL", "http://localhost:8085")
SERVICE_API_KEY = os.getenv("SERVICE_API_KEY", "replace_me_service_key")


def normalize_local_url(url: str, fallback: str) -> str:
    # Docker hostnames are not resolvable in direct local process mode on Windows.
    if any(name in url for name in ["claim-extractor", "verification-engine", "dataset-connector", "zk-proof-service", "blockchain-service"]):
        return fallback
    return url


CLAIM_EXTRACTOR_URL = normalize_local_url(CLAIM_EXTRACTOR_URL, "http://localhost:8081")
VERIFICATION_ENGINE_URL = normalize_local_url(VERIFICATION_ENGINE_URL, "http://localhost:8082")
DATASET_CONNECTOR_URL = normalize_local_url(DATASET_CONNECTOR_URL, "http://localhost:8083")
ZK_PROOF_SERVICE_URL = normalize_local_url(ZK_PROOF_SERVICE_URL, "http://localhost:8084")
BLOCKCHAIN_SERVICE_URL = normalize_local_url(BLOCKCHAIN_SERVICE_URL, "http://localhost:8085")

pg_conn = None
cache = None
USE_LOCAL_FALLBACK = False
local_cache: dict[str, str] = {}
local_audit_logs: list[dict[str, Any]] = []
local_verification_requests: list[dict[str, Any]] = []


class VerificationSubmission(BaseModel):
    claim_text: str = Field(min_length=5, max_length=5000)
    client_reference: str | None = Field(default=None, max_length=128)


class AIVerifySubmission(BaseModel):
    question: str = Field(min_length=5, max_length=5000)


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


def cache_setex(key: str, ttl: int, value: str) -> None:
    if cache is not None:
        cache.setex(key, ttl, value)
        return
    local_cache[key] = value


def audit(request_id: str, service_name: str, event_type: str, payload: dict[str, Any]) -> None:
    if USE_LOCAL_FALLBACK or pg_conn is None:
        local_audit_logs.append(
            {
                "request_id": request_id,
                "service_name": service_name,
                "event_type": event_type,
                "payload": payload,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO audit_logs (request_id, service_name, event_type, payload, created_at)
            VALUES (%s, %s, %s, %s::jsonb, NOW())
            """,
            (request_id, service_name, event_type, json.dumps(payload)),
        )
    pg_conn.commit()


def call_json(method: str, url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    url = (
        url.replace("claim-extractor:8081", "localhost:8081")
        .replace("verification-engine:8082", "localhost:8082")
        .replace("dataset-connector:8083", "localhost:8083")
        .replace("zk-proof-service:8084", "localhost:8084")
        .replace("blockchain-service:8085", "localhost:8085")
    )
    kwargs: dict[str, Any] = {"timeout": 15, "headers": headers}
    if method.upper() == "GET":
        kwargs["params"] = payload
    else:
        kwargs["json"] = payload
    response = requests.request(method, url, **kwargs)
    response.raise_for_status()
    return response.json()


def build_ai_trust_score(
    extracted_claims: list[dict[str, str]],
    normalized_claims: list[dict[str, Any]],
    verify_steps: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], float]:
    steps_by_claim: dict[str, list[dict[str, Any]]] = {}
    for step in verify_steps:
        steps_by_claim.setdefault(step["claim_id"], []).append(step)

    verification_results: list[dict[str, Any]] = []
    weighted_sum = 0.0
    weight_total = 0.0

    for index, normalized in enumerate(normalized_claims):
        raw_claim = extracted_claims[index] if index < len(extracted_claims) else {}
        claim_steps = steps_by_claim.get(normalized["id"], [])
        observed_steps = [step for step in claim_steps if step.get("observed") is not None]
        if observed_steps:
            claim_weight = sum(float(step.get("weight_reference", 0.0)) for step in observed_steps) / len(observed_steps)
            matched_weight = sum(float(step.get("weight_reference", 0.0)) for step in observed_steps if step.get("matched"))
            claim_score = matched_weight / max(sum(float(step.get("weight_reference", 0.0)) for step in observed_steps), 0.0001)
            status = "verified" if claim_score >= 0.5 else "likely_false"
        else:
            claim_weight = 0.2
            claim_score = 0.0
            status = "insufficient_data"

        weighted_sum += claim_score * claim_weight
        weight_total += claim_weight

        verification_results.append(
            {
                "raw_claim": raw_claim,
                "normalized_claim": {
                    "id": normalized.get("id"),
                    "subject": normalized.get("subject"),
                    "metric": normalized.get("metric"),
                    "value": normalized.get("value"),
                    "year": normalized.get("year"),
                    "claim_key": normalized.get("claim_key"),
                },
                "status": status,
                "claim_score": round(claim_score, 4),
                "observed_sources": len(observed_steps),
                "steps": claim_steps,
            }
        )

    ai_trust_score = round(max(0.0, min(1.0, (weighted_sum / weight_total) if weight_total > 0 else 0.0)), 4)
    return verification_results, ai_trust_score


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return {"status": "ok", "service": "api-gateway"}, 200


@app.post("/api/v1/verify")
@limiter.limit("30 per minute")
def verify_claim() -> tuple[Any, int]:
    try:
        payload = VerificationSubmission.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    request_id = str(uuid.uuid4())
    audit(request_id, "api-gateway", "request_received", payload.model_dump())

    extractor_res = call_json("POST", f"{CLAIM_EXTRACTOR_URL}/extract", {"claim_text": payload.claim_text})
    audit(request_id, "claim-extractor", "claims_extracted", extractor_res)

    datasets_res = call_json("GET", f"{DATASET_CONNECTOR_URL}/datasets/active", {})
    audit(request_id, "dataset-connector", "datasets_loaded", {"count": len(datasets_res.get("datasets", []))})

    dataset_query_res = call_json("POST", f"{DATASET_CONNECTOR_URL}/datasets/query", {"claims": extractor_res["claims"]})
    audit(request_id, "dataset-connector", "dataset_observations_resolved", {"count": len(dataset_query_res["observations"])})

    verify_res = call_json(
        "POST",
        f"{VERIFICATION_ENGINE_URL}/verify",
        {
            "request_id": request_id,
            "claims": extractor_res["claims"],
            "observations": dataset_query_res["observations"],
            "numeric_tolerance": 0.01,
        },
    )
    audit(request_id, "verification-engine", "verification_completed", verify_res)

    zk_res = call_json(
        "POST",
        f"{ZK_PROOF_SERVICE_URL}/prove",
        {
            "request_id": request_id,
            "claim_hash": extractor_res["claim_hash"],
            "dataset_registry_hash": datasets_res["dataset_registry_hash"],
            "trace_hash": verify_res["trace_hash"],
            "truth_score": verify_res["truth_score"],
            "result_hash": verify_res["result_hash"],
        },
    )
    audit(request_id, "zk-proof-service", "proof_generated", {"commitment": zk_res["commitment"]})

    chain_res = call_json(
        "POST",
        f"{BLOCKCHAIN_SERVICE_URL}/submit",
        {
            "request_id": request_id,
            "claim_hash": extractor_res["claim_hash"],
            "result_hash": verify_res["result_hash"],
            "commitment": zk_res["commitment"],
            "truth_score": verify_res["truth_score"],
            "proof_signature": zk_res["proof"]["signature"],
            "prover_address": zk_res["proof"]["prover_address"],
        },
    )
    audit(request_id, "blockchain-service", "proof_submitted", chain_res)

    if USE_LOCAL_FALLBACK or pg_conn is None:
        local_verification_requests.append(
            {
                "id": request_id,
                "submitter": payload.client_reference or "anonymous",
                "claim_text": payload.claim_text,
                "claim_hash": extractor_res["claim_hash"],
                "truth_score": verify_res["truth_score"],
                "proof_commitment": zk_res["commitment"],
                "onchain_tx_hash": chain_res.get("tx_hash"),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
    else:
        with pg_conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO verification_requests
                (id, submitter, claim_text, claim_hash, truth_score, proof_commitment, onchain_tx_hash, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    request_id,
                    payload.client_reference or "anonymous",
                    payload.claim_text,
                    extractor_res["claim_hash"],
                    verify_res["truth_score"],
                    zk_res["commitment"],
                    chain_res.get("tx_hash"),
                ),
            )
        pg_conn.commit()

    result = {
        "request_id": request_id,
        "claim_hash": extractor_res["claim_hash"],
        "dataset_registry_hash": datasets_res["dataset_registry_hash"],
        "truth_score": verify_res["truth_score"],
        "confidence": verify_res["confidence"],
        "coverage": verify_res["coverage"],
        "verification_status": verify_res["verification_status"],
        "verification_steps": verify_res["steps"],
        "result_hash": verify_res["result_hash"],
        "trace_hash": verify_res["trace_hash"],
        "zk_proof": zk_res,
        "onchain": chain_res,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }
    cache_setex(f"verify:{request_id}", 300, json.dumps(result))
    return jsonify(result), 200


@app.post("/api/ai-verify")
@limiter.limit("20 per minute")
def ai_verify() -> tuple[Any, int]:
    try:
        payload = AIVerifySubmission.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    request_id = str(uuid.uuid4())
    audit(request_id, "api-gateway", "ai_verify_request_received", payload.model_dump())

    try:
        ai_answer = generate_ai_answer(payload.question)
    except AIServiceError as exc:
        audit(request_id, "api-gateway", "ai_answer_failed", {"error": str(exc)})
        return jsonify({"error": "llm_failure", "details": str(exc)}), 502

    try:
        extracted_claims = extract_atomic_claims(ai_answer)
    except ClaimExtractionError as exc:
        audit(request_id, "api-gateway", "ai_claim_extraction_failed", {"error": str(exc)})
        return jsonify({"error": "invalid_json_extraction", "details": str(exc)}), 502

    if not extracted_claims:
        response = {
            "request_id": request_id,
            "ai_answer": ai_answer,
            "extracted_claims": [],
            "verification_results": [],
            "ai_trust_score": 0.0,
            "truth_score": 0.0,
            "confidence": 0.0,
            "coverage": 0.0,
            "verification_status": "insufficient_data",
            "zk_proof": None,
            "onchain": None,
        }
        cache_setex(f"ai_verify:{request_id}", 300, json.dumps(response))
        return jsonify(response), 200

    extracted_texts: list[str] = []
    for claim in extracted_claims:
        subject = str(claim.get("subject", "")).strip()
        predicate = str(claim.get("predicate", "")).strip().lower()
        obj = str(claim.get("object", "")).strip()
        if predicate in {"orbits", "orbits around", "revolves around"} and "sun" in obj.lower():
            extracted_texts.append(f"{subject} orbits sun is true")
        else:
            extracted_texts.append(f"{subject} {predicate} is {obj}")
    claims_text = ". ".join(text for text in extracted_texts if text.strip())

    extractor_res = call_json("POST", f"{CLAIM_EXTRACTOR_URL}/extract", {"claim_text": claims_text})
    audit(request_id, "claim-extractor", "claims_extracted_from_ai", {"count": len(extractor_res["claims"])})

    datasets_res = call_json("GET", f"{DATASET_CONNECTOR_URL}/datasets/active", {})
    dataset_query_res = call_json("POST", f"{DATASET_CONNECTOR_URL}/datasets/query", {"claims": extractor_res["claims"]})
    verify_res = call_json(
        "POST",
        f"{VERIFICATION_ENGINE_URL}/verify",
        {
            "request_id": request_id,
            "claims": extractor_res["claims"],
            "observations": dataset_query_res["observations"],
            "numeric_tolerance": 0.01,
        },
    )

    verification_results, ai_trust_score = build_ai_trust_score(
        extracted_claims,
        extractor_res["claims"],
        verify_res.get("steps", []),
    )

    zk_res = call_json(
        "POST",
        f"{ZK_PROOF_SERVICE_URL}/prove",
        {
            "request_id": request_id,
            "claim_hash": extractor_res["claim_hash"],
            "dataset_registry_hash": datasets_res["dataset_registry_hash"],
            "trace_hash": verify_res["trace_hash"],
            "truth_score": verify_res["truth_score"],
            "result_hash": verify_res["result_hash"],
        },
    )

    chain_res = call_json(
        "POST",
        f"{BLOCKCHAIN_SERVICE_URL}/submit",
        {
            "request_id": request_id,
            "claim_hash": extractor_res["claim_hash"],
            "result_hash": verify_res["result_hash"],
            "commitment": zk_res["commitment"],
            "truth_score": verify_res["truth_score"],
            "proof_signature": zk_res["proof"]["signature"],
            "prover_address": zk_res["proof"]["prover_address"],
        },
    )

    response = {
        "request_id": request_id,
        "ai_answer": ai_answer,
        "extracted_claims": extracted_claims,
        "verification_results": verification_results,
        "ai_trust_score": ai_trust_score,
        "truth_score": verify_res["truth_score"],
        "confidence": verify_res["confidence"],
        "coverage": verify_res["coverage"],
        "verification_status": verify_res["verification_status"],
        "zk_proof": zk_res,
        "onchain": chain_res,
    }
    cache_setex(f"ai_verify:{request_id}", 300, json.dumps(response))
    audit(request_id, "api-gateway", "ai_verify_completed", {"ai_trust_score": ai_trust_score})
    return jsonify(response), 200


@app.get("/api/v1/audit/<request_id>")
def get_audit(request_id: str) -> tuple[Any, int]:
    if request.headers.get("x-role", "") != "admin":
        return jsonify({"error": "forbidden"}), 403
    if USE_LOCAL_FALLBACK or pg_conn is None:
        return jsonify([log for log in local_audit_logs if log["request_id"] == request_id]), 200
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            SELECT service_name, event_type, payload, created_at
            FROM audit_logs
            WHERE request_id = %s
            ORDER BY id ASC
            """,
            (request_id,),
        )
        rows = cur.fetchall()
    return (
        jsonify(
            [
                {
                    "service_name": row[0],
                    "event_type": row[1],
                    "payload": row[2],
                    "created_at": row[3].isoformat(),
                }
                for row in rows
            ]
        ),
        200,
    )


@app.get("/api/v1/metrics")
def metrics() -> tuple[Any, int]:
    if USE_LOCAL_FALLBACK or pg_conn is None:
        return jsonify({"total_verifications": len(local_verification_requests), "mode": "local-fallback"}), 200
    with pg_conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM verification_requests")
        total = cur.fetchone()[0]
    return jsonify({"total_verifications": total, "uptime_hint": "integrate Prometheus in production"}), 200


if __name__ == "__main__":
    init_connections()
    port = int(os.getenv("API_GATEWAY_PORT", "8080"))
    app.run(host="0.0.0.0", port=port)

