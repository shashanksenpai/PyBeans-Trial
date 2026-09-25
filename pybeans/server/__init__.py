"""
Phase 9: browser-based (React) design canvas backend.

Runs alongside the PySide6 desktop app -- not a replacement. Reuses
pybeans/design, pybeans/core, pybeans/codegen, pybeans/database,
pybeans/ai as-is (all already framework-agnostic, zero PySide6
imports); this package is the only new PySide6-free consumer of them
besides pybeans/ui itself. See docs/PROJECT_CONTEXT.md's Phase 9 entry
for the full architecture writeup.
"""
