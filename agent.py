from __future__ import annotations

import json
import os
from typing import Any

import anthropic

DEFAULT_MODEL = "claude-sonnet-5-6"


def _client(api_key: str | None = None) -> anthropic.Anthropic:
    """Create an Anthropic client without persisting credentials."""
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("Enter an Anthropic API key or set ANTHROPIC_API_KEY.")
    return anthropic.Anthropic(api_key=key)


def _image_block(image_bytes: bytes, media_type: str) -> dict[str, Any]:
    import base64

    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": base64.b64encode(image_bytes).decode("ascii"),
        },
    }


def _extract_json(text: str) -> dict[str, Any]:
    """Parse a JSON object, tolerating a surrounding Markdown fence."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The AI response did not contain a JSON object.")
    payload = json.loads(cleaned[start : end + 1])
    if not isinstance(payload, dict):
        raise ValueError("The AI response must be a JSON object.")
    return payload


def read_document(
    image_bytes: bytes,
    media_type: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    feedback: str | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Read a receipt/notebook photo into structured bookkeeping rows."""
    if media_type not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
        raise ValueError(f"Unsupported image type: {media_type}")
    ai = client or _client(api_key)
    prompt = (
        "Read this shop business document. Return ONLY a JSON object with keys "
        "document_type, document_date, supplier, invoice_number, payment_method, "
        "and rows. Each row must contain item, quantity, unit_price, total, "
        "and notes. Use null for information that is absent or unreadable. "
        "Do not guess. Preserve the written values and currency."
    )
    if feedback:
        prompt += "\nRe-examine the image carefully using this validation feedback: " + feedback
    response = ai.messages.create(
        model=model or os.environ.get("SHOP_AGENT_MODEL", DEFAULT_MODEL),
        max_tokens=3000,
        messages=[
            {
                "role": "user",
                "content": [
                    _image_block(image_bytes, media_type),
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    )
    text = "\n".join(block.text for block in response.content if getattr(block, "type", None) == "text")
    return _extract_json(text)


def review_after_validation(
    image_bytes: bytes,
    media_type: str,
    validation_feedback: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Ask the model for one second look after deterministic checks flag a row."""
    return read_document(
        image_bytes,
        media_type,
        api_key=api_key,
        model=model,
        feedback=validation_feedback,
        client=client,
    )
