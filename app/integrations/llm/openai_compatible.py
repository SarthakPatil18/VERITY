"""OpenAI-compatible chat provider. The API key is sent as a header and not logged."""

from __future__ import annotations

import json
import logging
import re

import httpx

from app.core.exceptions import ExplanationError
from app.integrations.llm.base import SYSTEM_INSTRUCTION
from app.integrations.llm.schemas import build_user_payload
from app.schemas.explanation import Explanation, ExplanationInput

logger = logging.getLogger(__name__)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
ABSOLUTE_MAX_EXPLANATION_RETRIES = 2


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float,
        max_retries: int = 1,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key or not str(api_key).strip():
            raise ExplanationError("The language-model provider is missing an API key.")
        if max_retries < 0 or max_retries > ABSOLUTE_MAX_EXPLANATION_RETRIES:
            raise ExplanationError(
                f"Explanation retries must be between 0 and {ABSOLUTE_MAX_EXPLANATION_RETRIES}."
            )
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._max_retries = max_retries
        self._client = client

    def generate(self, packet: ExplanationInput) -> Explanation:
        payload = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTION},
                {"role": "user", "content": build_user_payload(packet)},
            ],
        }
        client = self._client or httpx.Client(timeout=self._timeout)
        close_client = self._client is None
        response: httpx.Response | None = None
        attempts = self._max_retries + 1
        try:
            for attempt in range(attempts):
                try:
                    response = client.post(
                        f"{self._base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json=payload,
                    )
                    response.raise_for_status()
                    break
                except httpx.TimeoutException:
                    logger.warning(
                        "explanation provider timeout on attempt %s of %s",
                        attempt + 1,
                        attempts,
                    )
                    if attempt + 1 >= attempts:
                        raise ExplanationError("The language-model provider timed out.") from None
                except httpx.HTTPStatusError as exc:
                    status = exc.response.status_code
                    logger.warning(
                        "explanation provider HTTP %s on attempt %s of %s",
                        status,
                        attempt + 1,
                        attempts,
                    )
                    retry = status in _RETRY_STATUS and attempt + 1 < attempts
                    if not retry:
                        raise ExplanationError(
                            "The language-model provider request failed."
                        ) from None
                except httpx.HTTPError:
                    logger.warning("explanation provider transport error")
                    raise ExplanationError("The language-model provider request failed.") from None
        finally:
            if close_client:
                client.close()
        if response is None:
            raise ExplanationError("The language-model provider request failed.")
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise TypeError("content is not a JSON string")
            parsed = json.loads(_FENCE.sub("", content.strip()))
            if not isinstance(parsed, dict):
                raise TypeError("explanation payload is not an object")
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValueError):
            raise ExplanationError("The language-model provider returned invalid JSON.") from None
        discarded = []
        for key in ("verdict", "predicted_label", "calibrated_confidence", "raw_scores"):
            if key in parsed:
                discarded.append(key)
                parsed.pop(key)
        usage = body.get("usage") or {}
        parsed["provider"] = self.name
        parsed.setdefault("interpretation", "")
        parsed.setdefault("summary", "")
        try:
            explanation = Explanation.model_validate(parsed)
        except Exception:
            raise ExplanationError(
                "The language-model response did not match the explanation schema."
            ) from None
        if discarded:
            explanation = explanation.model_copy(
                update={
                    "limitations": [
                        *explanation.limitations,
                        "The provider returned decision fields and they were discarded.",
                    ]
                }
            )
        return explanation.model_copy(
            update={
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
            }
        )
