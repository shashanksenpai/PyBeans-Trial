"""
Framework-agnostic design model: WidgetNode tree, DesignDocument,
widget-type registry, snap/alignment math, and layout algorithms.

Deliberately has zero PySide6 imports. The Design Canvas (Qt layer,
in pybeans/ui/) reads and writes this model; the Code Generator
(future phase) will consume it too, without either of them needing to
agree on a Qt-specific representation.
"""
