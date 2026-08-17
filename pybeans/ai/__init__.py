"""
AI Assistant module (SRS 2.1, FR-013..016).

Importing this package registers all built-in providers with the
registry in pybeans.ai.provider. Actual prompt-based UI generation,
event handler generation, code explanation, and error assistance land
in a future assistant.py once the Design Canvas + Code Generator exist
for them to operate on.
"""

from . import providers  # noqa: F401  (import triggers provider registration)
