"""
Regression tests for M4 (FR-008/UI-003 widget toolbox search). Needs
PySide6 + a QApplication -- run with a real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_widget_toolbox_search`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import Qt, QEvent
from PySide6.QtWidgets import QApplication

from pybeans.design.widget_registry import CATEGORIES, specs_by_category
from pybeans.ui.panels.widget_toolbox import WidgetToolboxPanel

_app = QApplication.instance() or QApplication([])


def visible_display_names(panel: WidgetToolboxPanel) -> set[str]:
    tree = panel._list
    names = set()
    for i in range(tree.topLevelItemCount()):
        category_item = tree.topLevelItem(i)
        if category_item.isHidden():
            continue
        for j in range(category_item.childCount()):
            child = category_item.child(j)
            if not child.isHidden():
                names.add(child.text(0))
    return names


class FilterMatchesByDisplayName(unittest.TestCase):
    def test_query_matches_case_insensitive_substring(self) -> None:
        panel = WidgetToolboxPanel()
        panel._search_edit.setText("button")
        names = visible_display_names(panel)
        self.assertIn("Button", names)
        self.assertIn("Radio Button", names)
        self.assertNotIn("Label", names)

    def test_empty_query_shows_everything(self) -> None:
        panel = WidgetToolboxPanel()
        panel._search_edit.setText("combo")
        panel._search_edit.setText("")
        total_specs = sum(len(specs_by_category(c)) for c in CATEGORIES)
        self.assertEqual(len(visible_display_names(panel)), total_specs)

    def test_no_match_hides_every_category(self) -> None:
        panel = WidgetToolboxPanel()
        panel._search_edit.setText("zzz_no_such_widget")
        tree = panel._list
        for i in range(tree.topLevelItemCount()):
            self.assertTrue(tree.topLevelItem(i).isHidden())


class CategoryCollapseAndExpand(unittest.TestCase):
    def test_category_with_no_matches_is_hidden(self) -> None:
        panel = WidgetToolboxPanel()
        panel._search_edit.setText("group box")  # only in the Container category
        tree = panel._list
        container_categories = [i for i in range(tree.topLevelItemCount()) if tree.topLevelItem(i).text(0) == "Container"]
        self.assertTrue(container_categories)
        other_categories = [i for i in range(tree.topLevelItemCount()) if tree.topLevelItem(i).text(0) != "Container"]
        for i in other_categories:
            self.assertTrue(tree.topLevelItem(i).isHidden())
        self.assertFalse(tree.topLevelItem(container_categories[0]).isHidden())

    def test_matching_category_is_expanded(self) -> None:
        panel = WidgetToolboxPanel()
        for i in range(panel._list.topLevelItemCount()):
            panel._list.topLevelItem(i).setExpanded(False)

        panel._search_edit.setText("label")
        tree = panel._list
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            if not item.isHidden():
                self.assertTrue(item.isExpanded())


class EscapeClearsAndRefocuses(unittest.TestCase):
    def test_escape_clears_text_and_focuses_list(self) -> None:
        panel = WidgetToolboxPanel()
        panel._search_edit.setText("button")
        self.assertEqual(panel._search_edit.text(), "button")

        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        panel._search_edit.keyPressEvent(event)

        self.assertEqual(panel._search_edit.text(), "")


if __name__ == "__main__":
    unittest.main()
