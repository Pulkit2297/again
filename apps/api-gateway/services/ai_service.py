import os

import requests


class AIServiceError(RuntimeError):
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
        raise AIServiceError("Gemini returned no candidates")
    content = candidates[0].get("content", {})
    parts = content.get("parts", [])
    text = "".join(str(part.get("text", "")) for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise AIServiceError("Gemini returned empty content")
    return text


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

    raise AIServiceError(last_error or "Gemini request failed")


def generate_ai_answer(question: str) -> str:
    api_key = _get_api_key()
    if not api_key:
        raise AIServiceError("GEMINI_API_KEY is not configured")

    timeout = int(os.getenv("AI_TIMEOUT_SECONDS", "30"))
    prompt = (
        "Answer the user's factual question concisely. "
        "Prefer concrete statements that can be verified against datasets.\n\n"
        f"Question: {question}"
    )

    last_error: str | None = None
    for model in _candidate_models():
        try:
            return _call_gemini(prompt, api_key, model, timeout)
        except AIServiceError as exc:
            last_error = f"{model}: {exc}"
            continue

    raise AIServiceError(f"LLM request failed: {last_error or 'unknown error'}")
