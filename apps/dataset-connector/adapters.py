import json
import re
from typing import Any

import requests


def normalize_country_name(country: str) -> str:
    aliases = {
        "united_states": "united states",
        "us": "united states",
        "usa": "united states",
    }
    return aliases.get(country, country).replace("_", " ").strip()


def _safe_get_json(url: str, timeout_s: int = 4) -> Any | None:
    try:
        resp = requests.get(url, timeout=timeout_s)
        if resp.status_code != 200:
            return None
        return resp.json()
    except Exception:
        return None


def world_bank_live_records(claim_keys: list[str]) -> dict[str, Any]:
    records: dict[str, Any] = {}
    for key in claim_keys:
        m = re.match(r"^(?P<country>[a-z_]+)_population_(?P<year>\d{4})$", key)
        if not m:
            continue
        country = normalize_country_name(m.group("country"))
        year = m.group("year")
        url = (
            "https://api.worldbank.org/v2/country/"
            f"{country}/indicator/SP.POP.TOTL?format=json&date={year}:{year}"
        )
        data = _safe_get_json(url)
        if isinstance(data, list) and len(data) > 1 and data[1]:
            value = data[1][0].get("value")
            if value is not None:
                records[key] = int(value)
    return records


def imf_live_records(claim_keys: list[str]) -> dict[str, Any]:
    # Public IMF API shapes vary by dataset; keep deterministic fallback model for now.
    # This hook is present for production connector expansion.
    _ = claim_keys
    return {}


def who_live_records(claim_keys: list[str]) -> dict[str, Any]:
    # WHO API integration placeholder for deterministic production connector.
    _ = claim_keys
    return {}


def nasa_live_records(claim_keys: list[str]) -> dict[str, Any]:
    # NASA facts in this protocol are primarily snapshot-based deterministic constants.
    _ = claim_keys
    return {}


def adapter_live_records(dataset_id: str, claim_keys: list[str]) -> dict[str, Any]:
    if dataset_id == "world_bank_population":
        return world_bank_live_records(claim_keys)
    if dataset_id == "imf_macro_db":
        return imf_live_records(claim_keys)
    if dataset_id == "who_health_stats":
        return who_live_records(claim_keys)
    if dataset_id == "nasa_planetary":
        return nasa_live_records(claim_keys)
    return {}


def merged_deterministic_records(snapshot_records: dict[str, Any], live_records: dict[str, Any]) -> dict[str, Any]:
    merged = dict(snapshot_records)
    for key in sorted(live_records.keys()):
        merged[key] = live_records[key]
    return dict(sorted(merged.items(), key=lambda item: item[0]))


def response_hash_payload(records: dict[str, Any]) -> str:
    return json.dumps(records, sort_keys=True, separators=(",", ":"))
