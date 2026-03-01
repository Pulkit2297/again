import os
from typing import Any

from flask import Flask, jsonify, request
from pydantic import BaseModel, Field, ValidationError

from common_py.protocol_common import clamp_score, deterministic_hash

app = Flask(__name__)

CLAIM_TYPE_WEIGHTS = {
    "numeric": 1.0,
    "boolean": 1.0,
    "entity_relation": 0.9,
    "temporal": 0.8,
}

MATCH_TYPE_FACTORS = {
    "exact_or_alias": 1.0,
    "normalized": 0.9,
    "none": 0.0,
}


class VerifyRequest(BaseModel):
    request_id: str = Field(min_length=8)
    claims: list[dict[str, Any]]
    observations: list[dict[str, Any]]
    numeric_tolerance: float = Field(default=0.01, ge=0, le=1)


def match_with_tolerance(expected: Any, observed: Any, tolerance: float) -> tuple[bool, bool]:
    if isinstance(expected, (int, float)) and isinstance(observed, (int, float)):
        if observed == 0:
            return expected == observed, False
        deviation = abs(float(expected) - float(observed)) / abs(float(observed))
        return deviation <= tolerance, True
    return expected == observed, False


def verify_claim(claim: dict[str, Any], observations: list[dict[str, Any]], tolerance: float) -> list[dict[str, Any]]:
    results = []
    expected = claim["value"]
    claim_type = claim.get("claim_type", "entity_relation")
    claim_weight = CLAIM_TYPE_WEIGHTS.get(claim_type, 0.9)
    claim_observations = [obs for obs in observations if obs["claim_id"] == claim["id"]]
    for obs in sorted(claim_observations, key=lambda o: (o["dataset_id"], o["dataset_version"])):
        observed = obs["normalized_observed_value"]
        matched, tolerance_applied = match_with_tolerance(expected, observed, tolerance)
        match_type = obs.get("match_type", "none")
        match_factor = MATCH_TYPE_FACTORS.get(match_type, 0.0)
        base = float(obs["reliability_weight"]) * claim_weight * match_factor

        deviation = None
        if isinstance(expected, (int, float)) and isinstance(observed, (int, float)) and observed != 0:
            deviation = abs(float(expected) - float(observed)) / abs(float(observed))

        if matched:
            if deviation is not None:
                proximity = max(0.0, 1 - (deviation / max(tolerance, 0.0001)))
                confidence = base * (0.6 + 0.4 * proximity)
            else:
                confidence = base
        else:
            confidence = 0.0

        results.append(
            {
                "claim_id": claim["id"],
                "dataset_id": obs["dataset_id"],
                "dataset_version": obs["dataset_version"],
                "endpoint": obs["endpoint"],
                "source_category": obs["source_category"],
                "claim_key": claim["claim_key"],
                "claim_type": claim_type,
                "expected": expected,
                "observed": observed,
                "matched": matched,
                "tolerance_applied": tolerance_applied,
                "confidence": round(confidence, 4),
                "weight_reference": round(base, 4),
                "match_type": match_type,
                "reason": "matched" if matched else ("no_data" if observed is None else "mismatch"),
            }
        )
    return results


def compute_truth_score(steps: list[dict[str, Any]], observations: list[dict[str, Any]]) -> float:
    if not steps:
        return 0.0
    observed_steps = [step for step in steps if step["observed"] is not None]
    if not observed_steps:
        return 0.0
    reference = sum(step.get("weight_reference", 0.0) for step in observed_steps)
    if reference <= 0:
        return 0.0
    accumulated = sum(step["confidence"] for step in observed_steps)
    contradictory = sum(1 for step in observed_steps if step["reason"] == "mismatch")
    contradiction_penalty = 1 - min(0.35, contradictory / max(len(observed_steps), 1) * 0.35)
    return clamp_score((accumulated / reference) * contradiction_penalty)


def compute_confidence(steps: list[dict[str, Any]]) -> float:
    if not steps:
        return 0.0
    observed_steps = [step for step in steps if step["observed"] is not None]
    if not observed_steps:
        return 0.0
    matched = sum(1 for step in observed_steps if step["matched"])
    return clamp_score(matched / len(observed_steps))


def compute_coverage(steps: list[dict[str, Any]]) -> float:
    if not steps:
        return 0.0
    observed = sum(1 for step in steps if step["observed"] is not None)
    return clamp_score(observed / len(steps))


def classify_status(truth_score: float, coverage: float) -> str:
    if coverage == 0:
        return "insufficient_data"
    if truth_score >= 0.8:
        return "verified"
    if truth_score >= 0.5:
        return "uncertain"
    return "likely_false"


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return {"status": "ok", "service": "verification-engine"}, 200


@app.post("/verify")
def verify() -> tuple[Any, int]:
    try:
        payload = VerifyRequest.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    all_steps: list[dict[str, Any]] = []
    ordered_claims = sorted(payload.claims, key=lambda c: c["id"])
    ordered_observations = sorted(payload.observations, key=lambda o: (o["dataset_id"], o["dataset_version"]))
    for claim in ordered_claims:
        all_steps.extend(verify_claim(claim, ordered_observations, payload.numeric_tolerance))

    truth_score = compute_truth_score(all_steps, ordered_observations)
    confidence = compute_confidence(all_steps)
    coverage = compute_coverage(all_steps)
    verification_status = classify_status(truth_score, coverage)
    result_hash = deterministic_hash({"truth_score": truth_score, "confidence": confidence, "steps": all_steps})
    trace_hash = deterministic_hash({"steps": all_steps, "truth_score": truth_score, "result_hash": result_hash})

    return (
        jsonify(
            {
                "request_id": payload.request_id,
                "truth_score": truth_score,
                "confidence": confidence,
                "coverage": coverage,
                "verification_status": verification_status,
                "steps": all_steps,
                "result_hash": result_hash,
                "trace_hash": trace_hash,
            }
        ),
        200,
    )


if __name__ == "__main__":
    port = int(os.getenv("VERIFICATION_ENGINE_PORT", "8082"))
    app.run(host="0.0.0.0", port=port)
