import json
import os

import requests


class ClaimExtractionError(RuntimeError):
    pass


def _get_api_key() -> str:
    return (
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("GOOGLE_API_KEY", "").strip()
        or os.getenv("OPENAI_API_KEY", "").strip()
    )


def _candidate_models() -> list[str]:
    primary = os.getenv("AI_MODEL", "gemini-2.0-flash").strip() or "gemini-2.0-flash"
    fallbacks = [m.strip() for m in os.getenv("AI_MODEL_FALLBACKS", "gemini-1.5-flash,gemini-1.5-flash-latest").split(",") if m.strip()]
    ordered = [primary, *fallbacks]
    seen: set[str] = set()
    unique: list[str] = []
    for model in ordered:
        if model not in seen:
            seen.add(model)
            unique.append(model)
    return unique


def _extract_text(body: dict) -> str:
    candidates = body.get("candidates", [])
    if not candidates:
        raise ClaimExtractionError("Gemini returned no candidates")
    content = candidates[0].get("content", {})
    parts = content.get("parts", [])
    text = "".join(str(part.get("text", "")) for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise ClaimExtractionError("Gemini returned empty extraction output")
    return text


def _extract_json_array(text: str) -> list[dict[str, str]]:
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end < start:
        raise ClaimExtractionError("No JSON array found in extraction output")

    candidate = text[start : end + 1]
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ClaimExtractionError(f"Invalid JSON from extractor: {exc}") from exc

    if not isinstance(parsed, list):
        raise ClaimExtractionError("Extraction output is not an array")

    normalized: list[dict[str, str]] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        subject = str(item.get("subject", "")).strip()
        predicate = str(item.get("predicate", "")).strip()
        obj = str(item.get("object", "")).strip()
        if subject and predicate and obj:
            normalized.append({"subject": subject, "predicate": predicate, "object": obj})

    return normalized


def _call_gemini(prompt: str, api_key: str, model: str, timeout: int) -> str:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0},
    }
    urls = [
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        f"https://generativelanguage.googleapis.com/v1/models/{model}:generateContent",
    ]

    last_error: str | None = None
    for url in urls:
        try:
            response = requests.post(
                url,
                params={"key": api_key},
                headers={"Content-Type": "application/json"},
                json=payload,
                timeout=timeout,
            )
            if response.status_code == 404:
                last_error = f"404 for {url}"
                continue
            response.raise_for_status()
            return _extract_text(response.json())
        except requests.RequestException as exc:
            last_error = str(exc)
            break

    raise ClaimExtractionError(last_error or "Gemini request failed")


def extract_atomic_claims(ai_answer: str) -> list[dict[str, str]]:
    api_key = _get_api_key()
    if not api_key:
        raise ClaimExtractionError("GEMINI_API_KEY is not configured")

    timeout = int(os.getenv("AI_TIMEOUT_SECONDS", "30"))
    prompt = (
        "Extract only atomic factual claims from the answer below. "
        "Return strict JSON array only. Each object must be exactly: "
        '{"subject":"...","predicate":"...","object":"..."}. '
        "No markdown, no explanations, no extra keys.\n\n"
        f"Answer:\n{ai_answer}"
    )

    last_error: str | None = None
    raw = ""
    for model in _candidate_models():
        try:
            raw = _call_gemini(prompt, api_key, model, timeout)
            break
        except ClaimExtractionError as exc:
            last_error = f"{model}: {exc}"
            continue

    if not raw:
        raise ClaimExtractionError(f"Claim extraction request failed: {last_error or 'unknown error'}")

    claims = _extract_json_array(raw)
    if not claims:
        raise ClaimExtractionError("No valid atomic claims extracted")
    return claims
