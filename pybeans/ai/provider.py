"""
Pluggable AI provider interface.

The Design and Implementation Constraints (SRS 2.5) require: "AI
services shall remain modular to allow replacement or addition of
different providers." This module defines that contract. FR-013..016
(GUI-from-prompt, event-handler generation, code explanation, error
assistance) will be implemented in pybeans/ai/assistant.py, calling
through AIProvider rather than any single vendor's SDK.

No network calls happen in this phase -- providers are registered and
selectable, but AIManager.generate() below is intentionally the single
choke point where real HTTP calls will later be added (CI-001..CI-005).
"""

from __future__ import annotations

import abc
import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("pybeans.ai.provider")


@dataclass
class AIMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class AIResponse:
    text: str
    provider_id: str
    model: str
    raw: dict[str, Any] = field(default_factory=dict)


class AIProviderError(Exception):
    """Raised for auth failures, network errors, or malformed responses."""


class AIProvider(abc.ABC):
    """
    Base class every AI backend (Anthropic, OpenAI, a local model, ...)
    implements. Kept intentionally small: one method to complete a
    conversation. Higher-level tasks (FR-013..016) are built on top of
    this in the AI Assistant module, not baked into providers.
    """

    provider_id: str = "base"
    display_name: str = "Base Provider"

    def __init__(self, api_key: str | None = None, model: str | None = None, **options: Any) -> None:
        self.api_key = api_key
        self.model = model or self.default_model
        self.options = options

    @property
    @abc.abstractmethod
    def default_model(self) -> str:
        ...

    @abc.abstractmethod
    def complete(self, messages: list[AIMessage], **kwargs: Any) -> AIResponse:
        """Send `messages` to the provider and return its reply."""
        ...

    def is_configured(self) -> bool:
        return bool(self.api_key)


class _ProviderRegistry:
    """Maps provider_id -> AIProvider subclass. Populated by providers/*.py."""

    def __init__(self) -> None:
        self._providers: dict[str, type[AIProvider]] = {}

    def register(self, provider_cls: type[AIProvider]) -> None:
        self._providers[provider_cls.provider_id] = provider_cls
        logger.debug("Registered AI provider '%s'", provider_cls.provider_id)

    def get(self, provider_id: str) -> type[AIProvider]:
        try:
            return self._providers[provider_id]
        except KeyError as exc:
            raise AIProviderError(f"Unknown AI provider '{provider_id}'.") from exc

    def available(self) -> list[str]:
        return sorted(self._providers.keys())


registry = _ProviderRegistry()


class AIManager:
    """
    Facade used by the rest of the app: holds the currently-selected
    provider and exposes a single generate() entry point (NFR-004: UI
    stays responsive -- callers are expected to invoke this from a
    worker thread / QThread, not the GUI thread, once wired up).
    """

    def __init__(self, credential_store: "CredentialStore | None" = None) -> None:
        self._credential_store = credential_store or CredentialStore()
        self._active_provider: AIProvider | None = None

    def configure(self, provider_id: str, model: str | None = None, **options: Any) -> None:
        provider_cls = registry.get(provider_id)
        api_key = self._credential_store.get_api_key(provider_id)
        self._active_provider = provider_cls(api_key=api_key, model=model, **options)

    @property
    def active_provider(self) -> AIProvider | None:
        return self._active_provider

    def generate(self, messages: list[AIMessage], **kwargs: Any) -> AIResponse:
        if self._active_provider is None:
            raise AIProviderError("No AI provider configured. Call configure() first.")
        if not self._active_provider.is_configured():
            raise AIProviderError(
                f"AI provider '{self._active_provider.provider_id}' has no API key configured. "
                f"NFR-011: non-AI functionality remains available regardless."
            )
        return self._active_provider.complete(messages, **kwargs)


class CredentialStore:
    """
    NFR-012: API credentials shall not be stored in plain text.

    Uses the OS keyring (Windows Credential Manager / macOS Keychain /
    Secret Service on Linux) via the `keyring` package when available.
    Falls back to a warning + refusal to persist in plaintext, rather
    than silently writing an insecure file -- a locked-down environment
    without a keyring backend should be a loud failure, not a silent
    security gap.
    """

    SERVICE_NAME = "PyBeans"

    def __init__(self) -> None:
        try:
            import keyring  # type: ignore
            self._keyring = keyring
        except ImportError:
            self._keyring = None
            logger.warning(
                "The 'keyring' package is not installed; AI API keys cannot be "
                "stored securely. Install it with `pip install keyring`."
            )

    def set_api_key(self, provider_id: str, api_key: str) -> None:
        if self._keyring is None:
            raise AIProviderError(
                "Cannot store API key: no secure credential backend available "
                "(install the 'keyring' package)."
            )
        self._keyring.set_password(self.SERVICE_NAME, provider_id, api_key)

    def get_api_key(self, provider_id: str) -> str | None:
        if self._keyring is None:
            return None
        try:
            return self._keyring.get_password(self.SERVICE_NAME, provider_id)
        except Exception as exc:  # keyring backends raise various errors
            logger.warning("Could not read API key for '%s': %s", provider_id, exc)
            return None

    def delete_api_key(self, provider_id: str) -> None:
        if self._keyring is None:
            return
        try:
            self._keyring.delete_password(self.SERVICE_NAME, provider_id)
        except Exception:
            pass
