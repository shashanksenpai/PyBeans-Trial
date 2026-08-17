"""
Anthropic (Claude) AI provider.

Requires the `anthropic` package (`pip install anthropic`) only if this
provider is actually selected -- imported lazily inside complete() so
that installing PyBeans doesn't force every user to pull in every
provider's SDK (SRS 2.5 modularity).
"""

from __future__ import annotations

from typing import Any

from ..provider import AIProvider, AIMessage, AIResponse, AIProviderError, registry

_REQUEST_TIMEOUT_SECONDS = 60.0


class AnthropicProvider(AIProvider):
    provider_id = "anthropic"
    display_name = "Anthropic (Claude)"

    @property
    def default_model(self) -> str:
        return "claude-sonnet-4-6"

    def complete(self, messages: list[AIMessage], **kwargs: Any) -> AIResponse:
        try:
            import anthropic  # type: ignore
        except ImportError as exc:
            raise AIProviderError(
                "The 'anthropic' package is required for the Anthropic provider. "
                "Install it with `pip install anthropic`."
            ) from exc

        if not self.api_key:
            raise AIProviderError("No Anthropic API key configured.")

        client = anthropic.Anthropic(api_key=self.api_key, timeout=_REQUEST_TIMEOUT_SECONDS)

        system_parts = [m.content for m in messages if m.role == "system"]
        conversation = [
            {"role": m.role, "content": m.content}
            for m in messages if m.role in ("user", "assistant")
        ]

        try:
            response = client.messages.create(
                model=self.model,
                max_tokens=kwargs.pop("max_tokens", 2048),
                system="\n\n".join(system_parts) or None,
                messages=conversation,
                **kwargs,
            )
        except Exception as exc:  # anthropic raises various APIError subtypes
            raise AIProviderError(f"Anthropic request failed: {exc}") from exc

        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        )
        return AIResponse(
            text=text,
            provider_id=self.provider_id,
            model=self.model,
            raw=response.model_dump() if hasattr(response, "model_dump") else {},
        )


registry.register(AnthropicProvider)
