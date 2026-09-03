"""
Tests for ui/panels/pages_panel.py (Phase 8 multi-page scope
extension). Needs PySide6 + a QApplication. Run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_pages_panel`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from pybeans.ui.panels.pages_panel import PagesPanel

_app = QApplication.instance() or QApplication([])


class PagesPanelTests(unittest.TestCase):
    def test_empty_state_with_no_pages(self) -> None:
        panel = PagesPanel()
        self.assertFalse(panel._empty_label.isHidden())
        self.assertTrue(panel._list.isHidden())

    def test_set_pages_populates_the_list_and_marks_the_start_page(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home", "p2": "Settings"}, start_page_id="p1", active_page_id="p1")

        self.assertFalse(panel._list.isHidden())
        self.assertEqual(panel._list.count(), 2)
        self.assertEqual(panel._list.item(0).text(), "★ Home")
        self.assertEqual(panel._list.item(1).text(), "Settings")

    def test_active_page_is_selected(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home", "p2": "Settings"}, start_page_id="p1", active_page_id="p2")

        self.assertEqual(panel._list.currentItem().text(), "Settings")

    def test_selecting_a_different_row_emits_page_activated(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home", "p2": "Settings"}, start_page_id="p1", active_page_id="p1")
        received = []
        panel.page_activated.connect(received.append)

        panel._list.setCurrentRow(1)

        self.assertEqual(received, ["p2"])

    def test_set_pages_does_not_re_emit_page_activated_for_the_already_active_page(self) -> None:
        # Regression guard: rebuilding the list (e.g. after a rename)
        # must not look like the user re-selecting the same page.
        panel = PagesPanel()
        received = []
        panel.page_activated.connect(received.append)

        panel.set_pages({"p1": "Home"}, start_page_id="p1", active_page_id="p1")

        self.assertEqual(received, [])

    def test_editing_an_item_emits_page_renamed_with_the_star_stripped(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home"}, start_page_id="p1", active_page_id="p1")
        received = []
        panel.page_renamed.connect(lambda page_id, name: received.append((page_id, name)))

        panel._list.item(0).setText("★ New Name")

        self.assertEqual(received, [("p1", "New Name")])

    def test_delete_button_disabled_with_only_one_page(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home"}, start_page_id="p1", active_page_id="p1")
        self.assertFalse(panel._delete_btn.isEnabled())

    def test_delete_button_enabled_with_multiple_pages(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home", "p2": "Settings"}, start_page_id="p1", active_page_id="p1")
        self.assertTrue(panel._delete_btn.isEnabled())

    def test_delete_button_click_emits_page_delete_requested(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home", "p2": "Settings"}, start_page_id="p1", active_page_id="p2")
        received = []
        panel.page_delete_requested.connect(received.append)

        panel._delete_btn.click()

        self.assertEqual(received, ["p2"])

    def test_set_pages_with_empty_dict_shows_empty_state(self) -> None:
        panel = PagesPanel()
        panel.set_pages({"p1": "Home"}, start_page_id="p1", active_page_id="p1")
        panel.set_pages({}, start_page_id=None, active_page_id=None)

        self.assertFalse(panel._empty_label.isHidden())
        self.assertEqual(panel._list.count(), 0)


if __name__ == "__main__":
    unittest.main()
