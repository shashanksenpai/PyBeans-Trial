"""
Built-in AI provider implementations. Each module registers itself
with pybeans.ai.provider.registry on import.

Adding a new provider (e.g. a local/self-hosted model) means adding
one file here and importing it below -- nothing else in the app needs
to change (SRS 2.5: "AI services shall remain modular").
"""

from . import anthropic_provider  # noqa: F401
from . import openai_provider  # noqa: F401

__all__ = ["anthropic_provider", "openai_provider"]
