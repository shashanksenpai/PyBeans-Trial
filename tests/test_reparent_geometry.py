"""
Regression tests for FR-012 reparent geometry translation
(DesignDocument.reparent_widget / absolute_position). Pure Python,
no PySide6 -- run directly: python tests/test_reparent_geometry.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design.model import DesignDocument


class ReparentIntoRootLevelContainer(unittest.TestCase):
    """Widget starts as a direct child of root, gets reparented into a
    sibling container -- the simple, single-level-of-nesting case."""

    def setUp(self) -> None:
        self.doc = DesignDocument()
        self.container = self.doc.add_widget(
            "QGroupBox", x=25, y=25, width=200, height=150, parent_id="root",
        )
        self.widget = self.doc.add_widget(
            "QLabel", x=100, y=80, width=80, height=20, parent_id="root",
        )

    def test_geometry_translated_into_container_local_space(self) -> None:
        original_absolute = self.doc.absolute_position(self.widget.node_id)
        self.assertEqual(original_absolute, (100.0, 80.0))

        self.doc.reparent_widget(self.widget.node_id, self.container.node_id)

        # container sits at (25, 25) in root space, so the widget's
        # root-relative (100, 80) becomes container-relative (75, 55).
        self.assertEqual((self.widget.x, self.widget.y), (75.0, 55.0))
        self.assertIs(self.doc.parent_of(self.widget.node_id), self.container)

        # the on-screen (absolute/root-relative) position must be unchanged
        self.assertEqual(
            self.doc.absolute_position(self.widget.node_id), original_absolute,
        )

    def test_position_survives_to_dict_from_dict_round_trip(self) -> None:
        self.doc.reparent_widget(self.widget.node_id, self.container.node_id)
        expected_xy = (self.widget.x, self.widget.y)
        expected_absolute = self.doc.absolute_position(self.widget.node_id)

        reloaded = DesignDocument.from_dict(self.doc.to_dict())
        reloaded_widget = reloaded.find(self.widget.node_id)

        self.assertEqual((reloaded_widget.x, reloaded_widget.y), expected_xy)
        self.assertIs(
            reloaded.parent_of(self.widget.node_id).node_id, self.container.node_id,
        )
        self.assertEqual(
            reloaded.absolute_position(self.widget.node_id), expected_absolute,
        )


class ReparentBetweenNestedContainers(unittest.TestCase):
    """Both the old and new parent are themselves nested containers (not
    root), so a correct fix must walk the full ancestor chain on both
    sides, not just look at the immediate parent."""

    def setUp(self) -> None:
        self.doc = DesignDocument()
        # outer container A, direct child of root
        self.outer = self.doc.add_widget(
            "QGroupBox", x=25, y=25, width=400, height=400, parent_id="root",
        )
        # inner container B, nested inside A
        self.inner_b = self.doc.add_widget(
            "QGroupBox", x=10, y=10, width=150, height=150, parent_id=self.outer.node_id,
        )
        # sibling container C, also nested inside A
        self.inner_c = self.doc.add_widget(
            "QGroupBox", x=200, y=50, width=150, height=150, parent_id=self.outer.node_id,
        )
        # widget starts inside B
        self.widget = self.doc.add_widget(
            "QCheckBox", x=5, y=5, width=60, height=20, parent_id=self.inner_b.node_id,
        )

    def test_absolute_positions_of_containers(self) -> None:
        # sanity-check the helper itself before relying on it
        self.assertEqual(self.doc.absolute_position(self.inner_b.node_id), (35.0, 35.0))
        self.assertEqual(self.doc.absolute_position(self.inner_c.node_id), (225.0, 75.0))
        self.assertEqual(self.doc.absolute_position(self.widget.node_id), (40.0, 40.0))

    def test_reparent_between_two_non_root_containers(self) -> None:
        original_absolute = self.doc.absolute_position(self.widget.node_id)

        self.doc.reparent_widget(self.widget.node_id, self.inner_c.node_id)

        # B is at absolute (35, 35), C is at absolute (225, 75); the
        # widget's old local (5, 5) must become (35 + 5 - 225, 35 + 5 - 75).
        self.assertEqual((self.widget.x, self.widget.y), (-185.0, -35.0))
        self.assertIs(self.doc.parent_of(self.widget.node_id), self.inner_c)

        # on-screen position is preserved across the reparent
        self.assertEqual(
            self.doc.absolute_position(self.widget.node_id), original_absolute,
        )

    def test_nested_reparent_survives_round_trip(self) -> None:
        self.doc.reparent_widget(self.widget.node_id, self.inner_c.node_id)
        expected_xy = (self.widget.x, self.widget.y)
        expected_absolute = self.doc.absolute_position(self.widget.node_id)

        reloaded = DesignDocument.from_dict(self.doc.to_dict())
        reloaded_widget = reloaded.find(self.widget.node_id)

        self.assertEqual((reloaded_widget.x, reloaded_widget.y), expected_xy)
        self.assertEqual(
            reloaded.parent_of(self.widget.node_id).node_id, self.inner_c.node_id,
        )
        self.assertEqual(
            reloaded.absolute_position(self.widget.node_id), expected_absolute,
        )


class ReparentToSameParentIsANoOp(unittest.TestCase):
    """Reordering within the same parent (index change only) must not
    perturb geometry -- the translation only applies when the parent
    actually changes."""

    def test_same_parent_reparent_leaves_xy_untouched(self) -> None:
        doc = DesignDocument()
        container = doc.add_widget(
            "QGroupBox", x=25, y=25, width=200, height=150, parent_id="root",
        )
        a = doc.add_widget("QLabel", x=10, y=10, width=50, height=20, parent_id=container.node_id)
        b = doc.add_widget("QLabel", x=10, y=40, width=50, height=20, parent_id=container.node_id)

        doc.reparent_widget(a.node_id, container.node_id, index=1)  # just reorder after b

        self.assertEqual((a.x, a.y), (10.0, 10.0))
        self.assertEqual([c.node_id for c in container.children], [b.node_id, a.node_id])


if __name__ == "__main__":
    unittest.main()
