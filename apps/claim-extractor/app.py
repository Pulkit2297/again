import os
import re
from typing import Any

from flask import Flask, jsonify, request
from pydantic import BaseModel, Field, ValidationError

from common_py.protocol_common import deterministic_hash

app = Flask(__name__)


class ExtractRequest(BaseModel):
    claim_text: str = Field(min_length=5, max_length=5000)


def normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


SUBJECT_ALIASES = {
    "us": "united_states",
    "u.s.": "united_states",
    "usa": "united_states",
    "united states": "united_states",
}

METRIC_ALIASES = {
    "revolves around sun": "orbits_sun",
    "orbits around sun": "orbits_sun",
    "orbits sun": "orbits_sun",
    "population": "population",
    "gdp": "gdp_usd_trillion",
    "gdp usd trillion": "gdp_usd_trillion",
    "life expectancy": "life_expectancy",
    "literacy rate": "literacy_rate_percent",
    "internet users percent": "internet_users_percent",
    "renewable share percent": "renewable_share_percent",
    "labor force participation percent": "labor_force_participation_percent",
    "unemployment percent": "unemployment_percent",
    "speed of light": "speed_of_light_km_s",
    "largest planet": "largest_planet",
}


def canonical_subject(subject: str) -> str:
    s = normalize(subject)
    return SUBJECT_ALIASES.get(s, s.replace(" ", "_"))


def canonical_metric(metric: str) -> str:
    m = normalize(metric)
    return METRIC_ALIASES.get(m, m.replace(" ", "_"))


def infer_candidate_keys(subject: str, metric: str, year: int | None) -> list[str]:
    keys = []
    base = f"{subject}_{metric}".strip("_")
    if base:
        keys.append(base)
    if year is not None and base:
        keys.append(f"{base}_{year}")

    # Domain-specific deterministic aliases
    if subject == "earth" and metric in ("orbits_sun", "revolves_around_sun"):
        keys.append("earth_orbits_sun")
    if metric == "speed_of_light_km_s":
        keys.append("speed_of_light_km_s")
    if subject == "jupiter" and metric == "largest_planet":
        keys.append("jupiter_largest_planet")

    # Deduplicate while preserving order
    seen = set()
    unique = []
    for key in keys:
        if key not in seen:
            seen.add(key)
            unique.append(key)
    return unique


def parse_structured(fragment: str) -> dict[str, Any]:
    normalized = normalize(fragment)
    year_match = re.search(r"\b(19|20)\d{2}\b", normalized)
    year = int(year_match.group()) if year_match else None

    # Deterministic extraction pattern:
    # "<subject> <metric> is <value> [in <year>]"
    claim_type = "entity_relation"
    subject = ""
    metric = ""
    value: Any = ""

    pattern = re.compile(r"^(?P<left>.+?)\s+(is|was|equals|=)\s+(?P<right>.+)$")
    match = pattern.match(normalized)
    if match:
        left = match.group("left")
        right = match.group("right")
        rhs = right.replace(f"in {year}", "").strip() if year else right.strip()
        rhs = rhs.rstrip(".,;:!?")
        tokens = left.split()
        if len(tokens) >= 2:
            subject = canonical_subject(tokens[0])
            metric = canonical_metric(" ".join(tokens[1:]))
        else:
            subject = canonical_subject(left)
            metric = "value"

        if rhs in ("true", "false"):
            value = rhs == "true"
            claim_type = "boolean"
        elif re.search(r"^-?\d+(\.\d+)?$", re.sub(r"[,%$ ]", "", rhs)):
            numeric = re.sub(r"[^0-9.\-]", "", rhs)
            value = float(numeric) if "." in numeric else int(numeric)
            claim_type = "numeric"
        else:
            value = rhs
            claim_type = "entity_relation"
    else:
        subject = canonical_subject(normalized)
        metric = "statement"
        value = normalized
        claim_type = "temporal"

    claim_key_parts = [subject, metric]
    if year is not None and metric in ("population", "gdp_usd_trillion", "life_expectancy"):
        claim_key_parts.append(str(year))
    claim_key = "_".join(part for part in claim_key_parts if part)
    candidate_keys = infer_candidate_keys(subject, metric, year)
    if claim_key not in candidate_keys:
        candidate_keys.insert(0, claim_key)

    return {
        "id": deterministic_hash(fragment),
        "original_text": fragment,
        "normalized_text": normalized,
        "claim_type": claim_type,
        "subject": subject,
        "metric": metric,
        "value": value,
        "year": year,
        "claim_key": claim_key,
        "candidate_keys": candidate_keys,
    }


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return {"status": "ok", "service": "claim-extractor"}, 200


@app.post("/extract")
def extract() -> tuple[Any, int]:
    try:
        payload = ExtractRequest.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    # Avoid splitting on decimal points (e.g., 3.57) while still splitting multi-claim text.
    split_pattern = r"(?<!\d)\.(?!\d)|[;\n]"
    fragments = [piece.strip() for piece in re.split(split_pattern, payload.claim_text) if piece.strip()]
    claims = [parse_structured(fragment) for fragment in fragments]
    claim_hash = deterministic_hash(
        [
            {
                "subject": c["subject"],
                "metric": c["metric"],
                "value": c["value"],
                "year": c["year"],
                "claim_key": c["claim_key"],
            }
            for c in claims
        ]
    )
    return jsonify({"claim_hash": claim_hash, "claims": claims}), 200


if __name__ == "__main__":
    port = int(os.getenv("CLAIM_EXTRACTOR_PORT", "8081"))
    app.run(host="0.0.0.0", port=port)
