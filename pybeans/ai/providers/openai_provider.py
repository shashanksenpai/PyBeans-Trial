"""
OpenAI AI provider.

Requires the `openai` package (`pip install openai`) only if this
provider is actually selected -- imported lazily, mirroring
anthropic_provider.py.
"""

from __future__ import annotations

from typing import Any

from ..provider import AIProvider, AIMessage, AIResponse, AIProviderError, registry

_REQUEST_TIMEOUT_SECONDS = 60.0


class OpenAIProvider(AIProvider):
    provider_id = "openai"
    display_name = "OpenAI"

    @property
    def default_model(self) -> str:
        return "gpt-4.1"

    def complete(self, messages: list[AIMessage], **kwargs: Any) -> AIResponse:
        try:
            import openai  # type: ignore
        except ImportError as exc:
            raise AIProviderError(
                "The 'openai' package is required for the OpenAI provider. "
                "Install it with `pip install openai`."
            ) from exc

        if not self.api_key:
            raise AIProviderError("No OpenAI API key configured.")

        client = openai.OpenAI(api_key=self.api_key, timeout=_REQUEST_TIMEOUT_SECONDS)
        conversation = [{"role": m.role, "content": m.content} for m in messages]

        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=conversation,
                **kwargs,
            )
        except Exception as exc:  # openai raises various APIError subtypes
            raise AIProviderError(f"OpenAI request failed: {exc}") from exc

        text = response.choices[0].message.content or ""
        return AIResponse(
            text=text,
            provider_id=self.provider_id,
            model=self.model,
            raw=response.model_dump() if hasattr(response, "model_dump") else {},
        )


registry.register(OpenAIProvider)
