"""
Tests for ai/provider.py's AIManager/registry (Phase 6 prerequisite):
confirms the pluggable-provider seam works end-to-end without any real
network call or keyring access, via a local fake provider. Pure
Python, no PySide6 -- run directly: python tests/test_ai_provider_manager.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.ai.provider import AIManager, AIMessage, AIProvider, AIProviderError, AIResponse, registry


class _StubCredentialStore:
    def __init__(self, key: str | None = "fake-api-key") -> None:
        self._key = key

    def get_api_key(self, provider_id: str) -> str | None:
        return self._key


class _FakeProvider(AIProvider):
    provider_id = "fake-test-provider"
    display_name = "Fake Test Provider"

    @property
    def default_model(self) -> str:
        return "fake-model-1"

    def complete(self, messages: list[AIMessage], **kwargs) -> AIResponse:
        return AIResponse(text="canned response", provider_id=self.provider_id, model=self.model)


registry.register(_FakeProvider)


class AIManagerTests(unittest.TestCase):
    def test_generate_returns_canned_response_after_configure(self) -> None:
        manager = AIManager(_StubCredentialStore())
        manager.configure("fake-test-provider")
        response = manager.generate([AIMessage(role="user", content="hi")])
        self.assertEqual(response.text, "canned response")
        self.assertEqual(response.provider_id, "fake-test-provider")

    def test_generate_before_configure_raises(self) -> None:
        manager = AIManager(_StubCredentialStore())
        with self.assertRaises(AIProviderError):
            manager.generate([AIMessage(role="user", content="hi")])

    def test_configured_but_no_key_raises_on_generate(self) -> None:
        manager = AIManager(_StubCredentialStore(key=None))
        manager.configure("fake-test-provider")
        self.assertFalse(manager.active_provider.is_configured())
        with self.assertRaises(AIProviderError):
            manager.generate([AIMessage(role="user", content="hi")])

    def test_unknown_provider_raises(self) -> None:
        manager = AIManager(_StubCredentialStore())
        with self.assertRaises(AIProviderError):
            manager.configure("does-not-exist")

    def test_registry_available_includes_fake_provider(self) -> None:
        self.assertIn("fake-test-provider", registry.available())


if __name__ == "__main__":
    unittest.main()
