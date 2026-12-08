"""OpenAI-compatible chat provider. The API key is sent as a header and not logged."""

from __future__ import annotations

import json
import re

import httpx

from app.core.exceptions import ExplanationError
from app.integrations.llm.base import SYSTEM_INSTRUCTION
from app.integrations.llm.schemas import build_user_payload
from app.schemas.explanation import Explanation, ExplanationInput

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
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
        try:
            try:
                response = client.post(
                    f"{self._base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                )
                response.raise_for_status()
            except httpx.TimeoutException as exc:
                raise ExplanationError("The language-model provider timed out.") from exc
            except httpx.HTTPError as exc:
                raise ExplanationError("The language-model provider request failed.") from exc
        finally:
            if close_client:
                client.close()
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            parsed = json.loads(_FENCE.sub("", content.strip()))
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ExplanationError("The language-model provider returned invalid JSON.") from exc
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
        except Exception as exc:
            raise ExplanationError(
                "The language-model response did not match the explanation schema."
            ) from exc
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
