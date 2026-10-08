"""
Tests for pybeans/server/ (Phase 9 browser backend). Pure Python +
FastAPI's TestClient -- no real Uvicorn process, no PySide6, no
browser. Run the same way as every other test in this repo:
python -m unittest tests.test_server_api

Mirrors this project's existing temp-project fixture pattern (see
tests/test_codegen_service.py) -- every test gets its own tempdir and
a fresh FastAPI app (create_app() builds a fresh ProjectSession per
call, so tests never share server-side state).
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from pybeans.core.app_database import AppDatabase
from pybeans.design.widget_registry import WIDGET_REGISTRY
from pybeans.server.app import create_app


class ServerApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_server_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        # Isolated AppDatabase -- never the real per-user one (see
        # CLAUDE.md's documented MainWindow-smoke-script mistake this
        # is deliberately avoiding repeating for the server's tests).
        app_db = AppDatabase(db_path=self.root / "app.db")
        self.client = TestClient(create_app(app_db=app_db))

    def _create_project(self, name: str = "ServerTestProject") -> dict:
        response = self.client.post(
            "/api/projects",
            json={"name": name, "parent_directory": str(self.root), "author": "tester"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _add_widget(
        self, widget_type: str = "QPushButton", x: float = 0, y: float = 0,
        width: float = 60, height: float = 24, parent_id: str = "root",
    ) -> dict:
        response = self.client.post(
            "/api/widgets",
            json={"widget_type": widget_type, "x": x, "y": y, "width": width, "height": height, "parent_id": parent_id},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    # ------------------------------------------------------------------
    def test_get_active_project_is_none_before_anything_is_open(self) -> None:
        response = self.client.get("/api/projects")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json())

    def test_create_project_returns_a_real_project_and_becomes_active(self) -> None:
        created = self._create_project()
        self.assertEqual(created["name"], "ServerTestProject")
        self.assertTrue(Path(created["root_path"]).is_dir())

        active = self.client.get("/api/projects").json()
        self.assertEqual(active["project_id"], created["project_id"])

    def test_open_project_reopens_a_saved_project_by_path(self) -> None:
        created = self._create_project()
        self.client.post("/api/projects/close")
        self.assertIsNone(self.client.get("/api/projects").json())

        reopened = self.client.post("/api/projects/open", json={"path": created["root_path"]}).json()
        self.assertEqual(reopened["project_id"], created["project_id"])

    def test_a_new_project_starts_with_exactly_one_page(self) -> None:
        self._create_project()
        pages = self.client.get("/api/pages").json()
        self.assertEqual(len(pages["pages"]), 1)
        self.assertEqual(pages["start_page_id"], pages["current_page_id"])

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------
    def test_add_switch_rename_and_set_start_page(self) -> None:
        self._create_project()
        page_id = self.client.post("/api/pages", json={"name": "Settings"}).json()["page_id"]

        pages = self.client.get("/api/pages").json()
        self.assertEqual(pages["pages"][page_id]["name"], "Settings")

        switch_response = self.client.post(f"/api/pages/{page_id}/switch")
        self.assertEqual(switch_response.status_code, 200)
        self.assertEqual(self.client.get("/api/pages").json()["current_page_id"], page_id)

        self.client.patch(f"/api/pages/{page_id}", json={"name": "Renamed"})
        self.assertEqual(self.client.get("/api/pages").json()["pages"][page_id]["name"], "Renamed")

        self.client.post(f"/api/pages/{page_id}/set-start")
        self.assertEqual(self.client.get("/api/pages").json()["start_page_id"], page_id)

    def test_deleting_the_only_page_is_rejected(self) -> None:
        self._create_project()
        pages = self.client.get("/api/pages").json()
        (only_page_id,) = pages["pages"].keys()

        response = self.client.delete(f"/api/pages/{only_page_id}")
        self.assertEqual(response.status_code, 400)

    def test_deleting_a_page_falls_back_to_the_start_page_if_it_was_current(self) -> None:
        self._create_project()
        original_page_id = self.client.get("/api/pages").json()["current_page_id"]
        new_page_id = self.client.post("/api/pages", json={"name": "Second"}).json()["page_id"]
        self.client.post(f"/api/pages/{new_page_id}/switch")

        self.client.delete(f"/api/pages/{new_page_id}")

        self.assertEqual(self.client.get("/api/pages").json()["current_page_id"], original_page_id)

    # ------------------------------------------------------------------
    # Widget registry + document mutations
    # ------------------------------------------------------------------
    def test_widget_registry_matches_the_real_registry(self) -> None:
        response = self.client.get("/api/widgets/registry")
        self.assertEqual(response.status_code, 200)
        specs = response.json()
        self.assertEqual({s["type_id"] for s in specs}, set(WIDGET_REGISTRY))
        push_button = next(s for s in specs if s["type_id"] == "QPushButton")
        self.assertIn("clicked", push_button["signals"])

    def test_get_document_starts_empty(self) -> None:
        self._create_project()
        document = self.client.get("/api/widgets/document").json()
        self.assertEqual(document["root"]["children"], [])

    def test_add_widget_appears_in_the_document(self) -> None:
        self._create_project()
        response = self.client.post(
            "/api/widgets",
            json={"widget_type": "QPushButton", "x": 10, "y": 10, "width": 100, "height": 30, "properties": {"text": "Go"}},
        )
        self.assertEqual(response.status_code, 200, response.text)
        node = response.json()
        self.assertEqual(node["widget_type"], "QPushButton")

        document = self.client.get("/api/widgets/document").json()
        self.assertEqual(len(document["root"]["children"]), 1)
        self.assertEqual(document["root"]["children"][0]["node_id"], node["node_id"])

    def test_move_resize_rename_and_set_properties(self) -> None:
        self._create_project()
        node = self.client.post(
            "/api/widgets", json={"widget_type": "QLabel", "x": 0, "y": 0, "width": 50, "height": 20},
        ).json()
        node_id = node["node_id"]

        self.client.patch(f"/api/widgets/{node_id}/position", json={"x": 40, "y": 60})
        self.client.patch(f"/api/widgets/{node_id}/size", json={"width": 120, "height": 40})
        self.client.patch(f"/api/widgets/{node_id}/name", json={"object_name": "my_label"})
        self.client.patch(f"/api/widgets/{node_id}/properties", json={"properties": {"text": "Hello"}})

        document = self.client.get("/api/widgets/document").json()
        updated = document["root"]["children"][0]
        self.assertEqual((updated["x"], updated["y"]), (40, 60))
        self.assertEqual((updated["width"], updated["height"]), (120, 40))
        self.assertEqual(updated["object_name"], "my_label")
        self.assertEqual(updated["properties"]["text"], "Hello")

    def test_duplicate_and_remove_widget(self) -> None:
        self._create_project()
        node = self.client.post(
            "/api/widgets", json={"widget_type": "QCheckBox", "x": 0, "y": 0, "width": 80, "height": 20},
        ).json()

        duplicate = self.client.post(f"/api/widgets/{node['node_id']}/duplicate").json()
        self.assertNotEqual(duplicate["node_id"], node["node_id"])
        self.assertEqual(len(self.client.get("/api/widgets/document").json()["root"]["children"]), 2)

        self.client.delete(f"/api/widgets/{node['node_id']}")
        remaining = self.client.get("/api/widgets/document").json()["root"]["children"]
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["node_id"], duplicate["node_id"])

    def test_reparent_widget_into_a_container(self) -> None:
        self._create_project()
        frame = self.client.post(
            "/api/widgets", json={"widget_type": "QFrame", "x": 0, "y": 0, "width": 200, "height": 200},
        ).json()
        button = self.client.post(
            "/api/widgets", json={"widget_type": "QPushButton", "x": 5, "y": 5, "width": 60, "height": 24},
        ).json()

        response = self.client.post(f"/api/widgets/{button['node_id']}/reparent", json={"new_parent_id": frame["node_id"]})
        self.assertEqual(response.status_code, 200)

        document = self.client.get("/api/widgets/document").json()
        top_level_ids = {c["node_id"] for c in document["root"]["children"]}
        self.assertEqual(top_level_ids, {frame["node_id"]})
        frame_node = document["root"]["children"][0]
        self.assertEqual(frame_node["children"][0]["node_id"], button["node_id"])

    def test_operating_on_an_unknown_widget_returns_404(self) -> None:
        self._create_project()
        response = self.client.delete("/api/widgets/does-not-exist")
        self.assertEqual(response.status_code, 404)

    # ------------------------------------------------------------------
    # Phase 13 Unit 1: layout mode (FR-010, previously desktop-only)
    # ------------------------------------------------------------------
    def test_set_layout_mode_on_a_container_rearranges_its_children(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=200)
        a = self._add_widget(x=5, y=5, width=60, height=24, parent_id=frame["node_id"])
        b = self._add_widget(x=90, y=80, width=60, height=24, parent_id=frame["node_id"])

        response = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-mode", json={"mode": "vertical"})
        self.assertEqual(response.status_code, 200, response.text)
        rearranged = response.json()
        self.assertEqual(rearranged["layout_mode"], "vertical")
        first, second = rearranged["children"]
        self.assertEqual({first["node_id"], second["node_id"]}, {a["node_id"], b["node_id"]})
        # vertical layout: both children share the same x (margin), stacked in y
        self.assertEqual(first["x"], second["x"])
        self.assertNotEqual(first["y"], second["y"])

    def test_set_layout_mode_to_none_clears_it_without_moving_children(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=200)
        child = self._add_widget(x=17, y=23, width=60, height=24, parent_id=frame["node_id"])

        response = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-mode", json={"mode": None})
        self.assertEqual(response.status_code, 200)
        cleared = response.json()
        self.assertIsNone(cleared["layout_mode"])
        # apply_layout() was never called (mode is None) -- geometry untouched
        self.assertEqual(cleared["children"][0]["x"], 17)
        self.assertEqual(cleared["children"][0]["y"], 23)
        self.assertEqual(child["node_id"], cleared["children"][0]["node_id"])

    def test_set_layout_mode_on_a_non_container_is_rejected(self) -> None:
        self._create_project()
        button = self._add_widget()  # QPushButton, not a container
        response = self.client.patch(f"/api/widgets/{button['node_id']}/layout-mode", json={"mode": "vertical"})
        self.assertEqual(response.status_code, 400)

    def test_set_layout_mode_with_an_unsupported_mode_is_rejected(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=200)
        response = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-mode", json={"mode": "diagonal"})
        self.assertEqual(response.status_code, 400)

    # ------------------------------------------------------------------
    # Phase 13 Unit 2: per-container layout spacing/margin
    # ------------------------------------------------------------------
    def test_set_layout_spacing_on_an_active_layout_rearranges_immediately(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=200)
        a = self._add_widget(x=5, y=5, width=60, height=24, parent_id=frame["node_id"])
        b = self._add_widget(x=90, y=80, width=60, height=24, parent_id=frame["node_id"])
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-mode", json={"mode": "vertical"})

        response = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-spacing", json={"spacing": 50})
        self.assertEqual(response.status_code, 200, response.text)
        rearranged = response.json()
        self.assertEqual(rearranged["layout_spacing"], 50)
        first, second = rearranged["children"]
        self.assertEqual({first["node_id"], second["node_id"]}, {a["node_id"], b["node_id"]})
        self.assertEqual(second["y"] - (first["y"] + first["height"]), 50)

    def test_set_layout_margin_with_no_active_layout_mode_only_stores_the_value(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=200)
        child = self._add_widget(x=17, y=23, width=60, height=24, parent_id=frame["node_id"])

        response = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-margin", json={"margin": 99})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["layout_margin"], 99)
        # no layout_mode active -- nothing to rearrange, child untouched
        self.assertEqual(result["children"][0]["x"], 17)
        self.assertEqual(result["children"][0]["y"], 23)
        self.assertEqual(child["node_id"], result["children"][0]["node_id"])

    def test_set_layout_spacing_on_a_non_container_is_rejected(self) -> None:
        self._create_project()
        button = self._add_widget()
        response = self.client.patch(f"/api/widgets/{button['node_id']}/layout-spacing", json={"spacing": 10})
        self.assertEqual(response.status_code, 400)

    def test_layout_spacing_and_margin_persist_through_save_and_reload(self) -> None:
        created = self._create_project()
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=200)
        self._add_widget(x=5, y=5, width=60, height=24, parent_id=frame["node_id"])
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-mode", json={"mode": "vertical"})
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-spacing", json={"spacing": 25})
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-margin", json={"margin": 40})

        self.client.post("/api/projects/save")
        self.client.post("/api/projects/close")
        self.client.post("/api/projects/open", json={"path": created["root_path"]})
        reloaded = self.client.get("/api/widgets/document").json()["root"]["children"][0]
        self.assertEqual(reloaded["layout_spacing"], 25)
        self.assertEqual(reloaded["layout_margin"], 40)
        self.assertEqual(reloaded["children"][0]["x"], 40)  # margin still reflected in the persisted geometry

    # ------------------------------------------------------------------
    # Phase 13 Unit 3: per-container alignment (layout_align/layout_justify)
    # ------------------------------------------------------------------
    def _vertical_frame_with_three_children(self) -> tuple[dict, list[dict]]:
        """A 200x300 vertical container, margin/spacing at the defaults
        (12/8), holding three 100x30 widgets."""
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=300)
        kids = [
            self._add_widget(x=5, y=5, width=100, height=30, parent_id=frame["node_id"]) for _ in range(3)
        ]
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-mode", json={"mode": "vertical"})
        return frame, kids

    def test_set_layout_justify_on_an_active_layout_rearranges_immediately(self) -> None:
        self._create_project()
        frame, _ = self._vertical_frame_with_three_children()

        response = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-justify", json={"justify": "end"})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["layout_justify"], "end")
        last = result["children"][-1]
        self.assertEqual(last["y"] + last["height"], 300 - 12)  # flush to the bottom margin

    def test_set_layout_align_on_an_active_layout_rearranges_immediately(self) -> None:
        self._create_project()
        frame, _ = self._vertical_frame_with_three_children()
        # The vertical layout already stretched every child to the full width, and
        # layout application is one-shot (it never shrinks), so narrow them first.
        for kid in self.client.get("/api/widgets/document").json()["root"]["children"][0]["children"]:
            self.client.patch(f"/api/widgets/{kid['node_id']}/size", json={"width": 100, "height": 30})

        response = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-align", json={"align": "center"})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["layout_align"], "center")
        for child in result["children"]:
            self.assertEqual((child["x"], child["width"]), (50, 100))  # (200 - 24 - 100) / 2 + 12

    def test_alignment_with_no_active_layout_mode_only_stores_the_value(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", x=0, y=0, width=200, height=300)
        child = self._add_widget(x=17, y=23, width=60, height=24, parent_id=frame["node_id"])

        for endpoint, body, field in (
            ("layout-align", {"align": "end"}, "layout_align"),
            ("layout-justify", {"justify": "center"}, "layout_justify"),
        ):
            response = self.client.patch(f"/api/widgets/{frame['node_id']}/{endpoint}", json=body)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()[field], next(iter(body.values())))
        moved = response.json()["children"][0]
        self.assertEqual((moved["x"], moved["y"]), (17, 23))
        self.assertEqual(moved["node_id"], child["node_id"])

    def test_alignment_on_a_grid_container_is_stored_but_moves_nothing(self) -> None:
        self._create_project()
        frame, _ = self._vertical_frame_with_three_children()
        grid = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-mode", json={"mode": "grid"}).json()
        before = [(c["x"], c["y"]) for c in grid["children"]]

        result = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-justify", json={"justify": "end"}).json()
        self.assertEqual(result["layout_justify"], "end")
        self.assertEqual([(c["x"], c["y"]) for c in result["children"]], before)

    def test_clearing_alignment_with_null_reverts_to_the_default(self) -> None:
        self._create_project()
        frame, _ = self._vertical_frame_with_three_children()
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-justify", json={"justify": "end"})
        cleared = self.client.patch(f"/api/widgets/{frame['node_id']}/layout-justify", json={"justify": None}).json()
        self.assertIsNone(cleared["layout_justify"])
        self.assertEqual(cleared["children"][0]["y"], 12)  # back to packed-at-start

    def test_alignment_on_a_non_container_is_rejected(self) -> None:
        self._create_project()
        button = self._add_widget()
        for endpoint, body in (("layout-align", {"align": "center"}), ("layout-justify", {"justify": "center"})):
            response = self.client.patch(f"/api/widgets/{button['node_id']}/{endpoint}", json=body)
            self.assertEqual(response.status_code, 400, endpoint)

    def test_an_unsupported_alignment_value_is_rejected_without_changing_anything(self) -> None:
        self._create_project()
        frame, _ = self._vertical_frame_with_three_children()
        for endpoint, body in (("layout-align", {"align": "diagonal"}), ("layout-justify", {"justify": "spread"})):
            response = self.client.patch(f"/api/widgets/{frame['node_id']}/{endpoint}", json=body)
            self.assertEqual(response.status_code, 400, endpoint)
        document = self.client.get("/api/widgets/document").json()["root"]["children"][0]
        self.assertIsNone(document["layout_align"])
        self.assertIsNone(document["layout_justify"])

    def test_alignment_is_one_undo_step_and_undo_restores_the_geometry(self) -> None:
        self._create_project()
        frame, _ = self._vertical_frame_with_three_children()
        packed_y = [c["y"] for c in self.client.get("/api/widgets/document").json()["root"]["children"][0]["children"]]

        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-justify", json={"justify": "space_between"})
        spread_y = [c["y"] for c in self.client.get("/api/widgets/document").json()["root"]["children"][0]["children"]]
        self.assertNotEqual(spread_y, packed_y)

        undone = self.client.post("/api/undo/undo").json()["root"]["children"][0]
        self.assertIsNone(undone["layout_justify"])
        self.assertEqual([c["y"] for c in undone["children"]], packed_y)

    def test_alignment_persists_through_save_and_reload(self) -> None:
        created = self._create_project()
        frame, _ = self._vertical_frame_with_three_children()
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-align", json={"align": "end"})
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-justify", json={"justify": "space_between"})

        self.client.post("/api/projects/save")
        self.client.post("/api/projects/close")
        self.client.post("/api/projects/open", json={"path": created["root_path"]})
        reloaded = self.client.get("/api/widgets/document").json()["root"]["children"][0]
        self.assertEqual(reloaded["layout_align"], "end")
        self.assertEqual(reloaded["layout_justify"], "space_between")
        last = reloaded["children"][-1]
        self.assertEqual(last["y"] + last["height"], 300 - 12)  # distribution survives in the persisted geometry

    def test_duplicating_a_container_carries_its_alignment(self) -> None:
        self._create_project()
        frame, _ = self._vertical_frame_with_three_children()
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-align", json={"align": "center"})
        self.client.patch(f"/api/widgets/{frame['node_id']}/layout-justify", json={"justify": "end"})

        clone = self.client.post(f"/api/widgets/{frame['node_id']}/duplicate").json()
        self.assertEqual((clone["layout_align"], clone["layout_justify"]), ("center", "end"))

    # ------------------------------------------------------------------
    # Phase 13 Unit 4: per-widget min/max width-height (size-limits)
    # ------------------------------------------------------------------
    def _limits(self, node_id: str, **limits):
        """PATCH size-limits with the four keys defaulting to null."""
        body = {"min_width": None, "max_width": None, "min_height": None, "max_height": None, **limits}
        return self.client.patch(f"/api/widgets/{node_id}/size-limits", json=body)

    def _node(self, node_id: str) -> dict:
        def walk(n):
            if n["node_id"] == node_id:
                return n
            for c in n["children"]:
                found = walk(c)
                if found:
                    return found
        return walk(self.client.get("/api/widgets/document").json()["root"])

    def test_setting_limits_stores_them_and_reclamps_the_current_size(self) -> None:
        self._create_project()
        btn = self._add_widget(x=0, y=0, width=300, height=100)

        response = self._limits(btn["node_id"], max_width=150, min_height=120)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual((result["max_width"], result["min_height"]), (150, 120))
        self.assertEqual((result["width"], result["height"]), (150, 120))  # 300->150, 100->120

    def test_resize_after_setting_limits_is_clamped(self) -> None:
        self._create_project()
        btn = self._add_widget(x=0, y=0, width=100, height=30)
        self._limits(btn["node_id"], min_width=80, max_width=200)

        self.client.patch(f"/api/widgets/{btn['node_id']}/size", json={"width": 900, "height": 30})
        self.assertEqual(self._node(btn["node_id"])["width"], 200)
        self.client.patch(f"/api/widgets/{btn['node_id']}/size", json={"width": 10, "height": 30})
        self.assertEqual(self._node(btn["node_id"])["width"], 80)

    def test_null_clears_a_limit(self) -> None:
        self._create_project()
        btn = self._add_widget(x=0, y=0, width=100, height=30)
        self._limits(btn["node_id"], max_width=150)
        cleared = self._limits(btn["node_id"]).json()
        self.assertIsNone(cleared["max_width"])
        self.client.patch(f"/api/widgets/{btn['node_id']}/size", json={"width": 900, "height": 30})
        self.assertEqual(self._node(btn["node_id"])["width"], 900)

    def test_invalid_limits_are_rejected_without_changing_anything(self) -> None:
        self._create_project()
        btn = self._add_widget(x=0, y=0, width=100, height=30)
        self._limits(btn["node_id"], max_width=150)

        for label, bad in (
            ("min greater than max", {"min_width": 300, "max_width": 200}),
            ("min height greater than max height", {"min_height": 90, "max_height": 40}),
            ("zero", {"min_width": 0}),
            ("negative", {"max_height": -5}),
        ):
            with self.subTest(label):
                response = self._limits(btn["node_id"], **bad)
                self.assertEqual(response.status_code, 400, response.text)
        after = self._node(btn["node_id"])
        self.assertEqual((after["max_width"], after["min_width"], after["width"]), (150, None, 100))

    def test_limits_apply_to_any_widget_type_not_just_containers(self) -> None:
        self._create_project()
        label = self._add_widget(widget_type="QLabel", x=0, y=0, width=100, height=30)
        self.assertEqual(self._limits(label["node_id"], max_width=60).status_code, 200)

    def test_an_unknown_widget_is_a_404(self) -> None:
        self._create_project()
        self.assertEqual(self._limits("nope", max_width=10).status_code, 404)

    def test_changing_a_childs_limits_re_applies_its_parents_layout(self) -> None:
        self._create_project()
        frame, kids = self._vertical_frame_with_three_children()  # stretched to 176 wide, 12/50/88 down
        # Cap the first child's HEIGHT-axis: shrinks it, so the two below it must move up.
        self._limits(kids[0]["node_id"], max_height=10)
        children = self._node(frame["node_id"])["children"]
        self.assertEqual(children[0]["height"], 10)
        self.assertEqual([c["y"] for c in children], [12, 12 + 10 + 8, 12 + 10 + 8 + 30 + 8])

    def test_a_vertical_childs_max_width_caps_the_stretch(self) -> None:
        self._create_project()
        frame, kids = self._vertical_frame_with_three_children()
        self._limits(kids[1]["node_id"], max_width=120)
        widths = [c["width"] for c in self._node(frame["node_id"])["children"]]
        self.assertEqual(widths[1], 120)
        self.assertEqual((widths[0], widths[2]), (176, 176))  # untouched siblings still fill (200 - 2*12)

    def test_setting_limits_is_one_undo_step(self) -> None:
        self._create_project()
        btn = self._add_widget(x=0, y=0, width=300, height=30)
        self._limits(btn["node_id"], max_width=150)
        self.assertEqual(self._node(btn["node_id"])["width"], 150)

        undone = self.client.post("/api/undo/undo").json()["root"]["children"][0]
        self.assertEqual((undone["width"], undone["max_width"]), (300, None))  # size AND limit both restored
        redone = self.client.post("/api/undo/redo").json()["root"]["children"][0]
        self.assertEqual((redone["width"], redone["max_width"]), (150, 150))

    def test_limits_persist_through_save_and_reload(self) -> None:
        created = self._create_project()
        btn = self._add_widget(x=0, y=0, width=100, height=30)
        self._limits(btn["node_id"], min_width=60, max_width=140, min_height=20, max_height=50)

        self.client.post("/api/projects/save")
        self.client.post("/api/projects/close")
        self.client.post("/api/projects/open", json={"path": created["root_path"]})
        reloaded = self.client.get("/api/widgets/document").json()["root"]["children"][0]
        self.assertEqual(
            (reloaded["min_width"], reloaded["max_width"], reloaded["min_height"], reloaded["max_height"]),
            (60, 140, 20, 50),
        )

    def test_duplicating_a_widget_carries_its_limits(self) -> None:
        self._create_project()
        btn = self._add_widget(x=0, y=0, width=100, height=30)
        self._limits(btn["node_id"], max_width=140, min_height=20)
        clone = self.client.post(f"/api/widgets/{btn['node_id']}/duplicate").json()
        self.assertEqual((clone["max_width"], clone["min_height"]), (140, 20))

    # ------------------------------------------------------------------
    # Undo / redo
    # ------------------------------------------------------------------
    def test_undo_reverts_the_last_mutation_and_redo_reapplies_it(self) -> None:
        self._create_project()
        self.assertFalse(self.client.get("/api/undo").json()["can_undo"])

        self.client.post(
            "/api/widgets", json={"widget_type": "QLabel", "x": 0, "y": 0, "width": 50, "height": 20},
        )
        self.assertTrue(self.client.get("/api/undo").json()["can_undo"])
        self.assertEqual(len(self.client.get("/api/widgets/document").json()["root"]["children"]), 1)

        undo_response = self.client.post("/api/undo/undo")
        self.assertEqual(undo_response.status_code, 200)
        self.assertEqual(len(self.client.get("/api/widgets/document").json()["root"]["children"]), 0)

        redo_response = self.client.post("/api/undo/redo")
        self.assertEqual(len(redo_response.json()["root"]["children"]), 1)

    # ------------------------------------------------------------------
    # Nudge (Phase 10): batched multi-widget move, one undo entry
    # ------------------------------------------------------------------
    def test_nudge_moves_every_widget_in_the_batch(self) -> None:
        self._create_project()
        a = self.client.post(
            "/api/widgets", json={"widget_type": "QLabel", "x": 0, "y": 0, "width": 50, "height": 20},
        ).json()
        b = self.client.post(
            "/api/widgets", json={"widget_type": "QLabel", "x": 100, "y": 100, "width": 50, "height": 20},
        ).json()

        response = self.client.post(
            "/api/widgets/nudge",
            json=[{"node_id": a["node_id"], "x": 1, "y": 0}, {"node_id": b["node_id"], "x": 101, "y": 100}],
        )
        self.assertEqual(response.status_code, 200)

        children = {c["node_id"]: c for c in response.json()["root"]["children"]}
        self.assertEqual((children[a["node_id"]]["x"], children[a["node_id"]]["y"]), (1, 0))
        self.assertEqual((children[b["node_id"]]["x"], children[b["node_id"]]["y"]), (101, 100))

    def test_nudge_creates_exactly_one_undo_entry_for_the_whole_batch(self) -> None:
        self._create_project()
        a = self.client.post(
            "/api/widgets", json={"widget_type": "QLabel", "x": 0, "y": 0, "width": 50, "height": 20},
        ).json()
        b = self.client.post(
            "/api/widgets", json={"widget_type": "QLabel", "x": 100, "y": 100, "width": 50, "height": 20},
        ).json()

        self.client.post(
            "/api/widgets/nudge",
            json=[{"node_id": a["node_id"], "x": 1, "y": 0}, {"node_id": b["node_id"], "x": 101, "y": 100}],
        )

        # One undo() must revert BOTH widgets, not just the last one moved --
        # proving the batch committed as a single snapshot, not two.
        undo_response = self.client.post("/api/undo/undo")
        children = {c["node_id"]: c for c in undo_response.json()["root"]["children"]}
        self.assertEqual((children[a["node_id"]]["x"], children[a["node_id"]]["y"]), (0, 0))
        self.assertEqual((children[b["node_id"]]["x"], children[b["node_id"]]["y"]), (100, 100))

        # And there's nothing left to undo beyond that one entry (plus
        # the two add_widget commits from setup).
        self.client.post("/api/undo/undo")  # undo b's add_widget
        self.client.post("/api/undo/undo")  # undo a's add_widget
        self.assertFalse(self.client.get("/api/undo").json()["can_undo"])

    def test_nudge_with_an_empty_batch_is_a_harmless_no_op(self) -> None:
        self._create_project()
        response = self.client.post("/api/widgets/nudge", json=[])
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.get("/api/undo").json()["can_undo"])

    def test_undo_history_is_independent_per_page(self) -> None:
        self._create_project()
        original_page_id = self.client.get("/api/pages").json()["current_page_id"]
        self.client.post(
            "/api/widgets", json={"widget_type": "QLabel", "x": 0, "y": 0, "width": 50, "height": 20},
        )
        self.assertTrue(self.client.get("/api/undo").json()["can_undo"])

        new_page_id = self.client.post("/api/pages", json={"name": "Second"}).json()["page_id"]
        self.client.post(f"/api/pages/{new_page_id}/switch")
        self.assertFalse(self.client.get("/api/undo").json()["can_undo"])

        self.client.post(f"/api/pages/{original_page_id}/switch")
        self.assertTrue(self.client.get("/api/undo").json()["can_undo"])

    # ------------------------------------------------------------------
    # Save round trip
    # ------------------------------------------------------------------
    def test_save_project_persists_the_current_page_design_to_disk(self) -> None:
        created = self._create_project()
        self.client.post(
            "/api/widgets", json={"widget_type": "QPushButton", "x": 0, "y": 0, "width": 80, "height": 24},
        )

        response = self.client.post("/api/projects/save")
        self.assertEqual(response.status_code, 200)

        config_file = Path(created["root_path"]) / "project.pybeans.json"
        payload = json.loads(config_file.read_text(encoding="utf-8"))
        page_id = next(iter(payload["data"]["pages"]))
        self.assertEqual(len(payload["data"]["pages"][page_id]["design"]["root"]["children"]), 1)

    # ------------------------------------------------------------------
    # Recent projects + default location
    # ------------------------------------------------------------------
    def test_recent_projects_lists_a_project_after_it_is_created(self) -> None:
        created = self._create_project()
        recent = self.client.get("/api/projects/recent").json()
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]["project_path"], created["root_path"])
        self.assertEqual(recent[0]["project_name"], created["name"])

    def test_recent_projects_lists_a_project_after_it_is_opened_again(self) -> None:
        created = self._create_project()
        self.client.post("/api/projects/close")
        self.client.post("/api/projects/open", json={"path": created["root_path"]})
        recent = self.client.get("/api/projects/recent").json()
        self.assertEqual(len(recent), 1)  # same path -> upsert, not a second entry

    def test_default_location_round_trips(self) -> None:
        self.assertIsNone(self.client.get("/api/projects/default-location").json()["path"])
        response = self.client.patch("/api/projects/default-location", json={"path": str(self.root)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.client.get("/api/projects/default-location").json()["path"], str(self.root),
        )

    # ------------------------------------------------------------------
    # Filesystem browsing (the "Browse..." directory picker)
    # ------------------------------------------------------------------
    def test_browse_lists_immediate_subdirectories_of_the_given_path(self) -> None:
        (self.root / "alpha").mkdir()
        (self.root / "beta").mkdir()
        (self.root / "not_a_dir.txt").write_text("x")

        response = self.client.get("/api/filesystem/browse", params={"path": str(self.root)})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["current_path"], str(self.root.resolve()))
        names = sorted(d["name"] for d in body["directories"])
        self.assertEqual(names, ["alpha", "beta"])
        self.assertFalse(all(d["is_project"] for d in body["directories"]))

    def test_browse_flags_a_subdirectory_that_is_a_pybeans_project(self) -> None:
        created = self._create_project()
        response = self.client.get("/api/filesystem/browse", params={"path": str(self.root)})
        body = response.json()
        entry = next(d for d in body["directories"] if d["path"] == created["root_path"])
        self.assertTrue(entry["is_project"])

    def test_browse_parent_path_is_none_at_a_filesystem_root(self) -> None:
        drive_root = Path(self.root.anchor)
        response = self.client.get("/api/filesystem/browse", params={"path": str(drive_root)})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["parent_path"])

    def test_browse_falls_back_to_home_directory_for_a_nonexistent_path(self) -> None:
        response = self.client.get(
            "/api/filesystem/browse", params={"path": str(self.root / "does_not_exist")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["current_path"], str(Path.home().resolve()))

    # ------------------------------------------------------------------
    # Assets (image widget upload/list/serve)
    # ------------------------------------------------------------------
    def test_asset_upload_list_and_serve_round_trip(self) -> None:
        self._create_project()
        upload = self.client.post(
            "/api/projects/assets", files={"file": ("pic.png", b"\x89PNG\r\n\x1a\nfakebytes", "image/png")},
        )
        self.assertEqual(upload.status_code, 200, upload.text)
        relative_path = upload.json()["path"]
        self.assertEqual(relative_path, "pic.png")

        listed = self.client.get("/api/projects/assets").json()
        self.assertEqual(listed, ["pic.png"])

        served = self.client.get(f"/api/projects/assets/{relative_path}")
        self.assertEqual(served.status_code, 200)
        self.assertEqual(served.content, b"\x89PNG\r\n\x1a\nfakebytes")

    def test_asset_upload_rejects_a_collision_with_an_existing_name(self) -> None:
        self._create_project()
        self.client.post("/api/projects/assets", files={"file": ("pic.png", b"one", "image/png")})
        second = self.client.post("/api/projects/assets", files={"file": ("pic.png", b"two", "image/png")})
        self.assertEqual(second.status_code, 400)

    def test_serving_a_missing_asset_is_a_clean_404(self) -> None:
        self._create_project()
        response = self.client.get("/api/projects/assets/does-not-exist.png")
        self.assertEqual(response.status_code, 404)

    def test_serving_an_asset_cannot_escape_the_resources_directory(self) -> None:
        self._create_project()
        response = self.client.get("/api/projects/assets/../../project.pybeans.json")
        self.assertEqual(response.status_code, 404)

    # ------------------------------------------------------------------
    # Phase 10 Round 2: copy/cut/paste/duplicate/delete/lock/hide/group
    # ------------------------------------------------------------------
    def test_copy_then_paste_creates_a_new_widget_alongside_the_original(self) -> None:
        self._create_project()
        node = self._add_widget(x=10, y=10)

        self.assertEqual(self.client.post("/api/widgets/copy", json=[node["node_id"]]).status_code, 200)
        pasted = self.client.post("/api/widgets/paste").json()
        self.assertEqual(len(pasted["new_node_ids"]), 1)
        self.assertNotEqual(pasted["new_node_ids"][0], node["node_id"])
        self.assertEqual(len(pasted["document"]["root"]["children"]), 2)

    def test_paste_still_works_after_the_copied_widget_was_cut(self) -> None:
        self._create_project()
        node = self._add_widget()

        self.client.post("/api/widgets/copy", json=[node["node_id"]])
        cut_result = self.client.post("/api/widgets/cut", json=[node["node_id"]])
        self.assertEqual(len(cut_result.json()["root"]["children"]), 0)

        pasted = self.client.post("/api/widgets/paste").json()
        self.assertEqual(len(pasted["document"]["root"]["children"]), 1)
        self.assertNotEqual(pasted["new_node_ids"][0], node["node_id"])

    def test_paste_falls_back_to_root_when_the_original_parent_is_gone(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", width=200, height=200)
        child = self._add_widget(x=5, y=5, parent_id=frame["node_id"])

        self.client.post("/api/widgets/copy", json=[child["node_id"]])
        # Removing the frame removes its child too -- the clipboard's
        # stored parent_id (the frame) no longer exists.
        self.client.delete(f"/api/widgets/{frame['node_id']}")

        pasted = self.client.post("/api/widgets/paste").json()
        top_level_ids = {c["node_id"] for c in pasted["document"]["root"]["children"]}
        self.assertEqual(top_level_ids, {pasted["new_node_ids"][0]})

    def test_paste_with_an_empty_clipboard_is_a_harmless_no_op(self) -> None:
        self._create_project()
        pasted = self.client.post("/api/widgets/paste").json()
        self.assertEqual(pasted["new_node_ids"], [])
        self.assertEqual(len(pasted["document"]["root"]["children"]), 0)

    def test_duplicate_many_is_multi_select_aware_and_batches_one_undo_entry(self) -> None:
        self._create_project()
        a = self._add_widget(x=0, y=0)
        b = self._add_widget(x=100, y=0)
        self.assertTrue(self.client.get("/api/undo").json()["can_undo"])  # the two add_widget calls

        result = self.client.post("/api/widgets/duplicate", json=[a["node_id"], b["node_id"]]).json()
        self.assertEqual(len(result["new_node_ids"]), 2)
        self.assertEqual(len(result["document"]["root"]["children"]), 4)

        # ONE undo reverts BOTH clones at once, not just the last one.
        self.client.post("/api/undo/undo")
        remaining = self.client.get("/api/widgets/document").json()["root"]["children"]
        self.assertEqual(len(remaining), 2)
        self.assertEqual({c["node_id"] for c in remaining}, {a["node_id"], b["node_id"]})

    def test_remove_many_deletes_every_widget_in_the_batch_with_one_undo_entry(self) -> None:
        self._create_project()
        a = self._add_widget(x=0, y=0)
        b = self._add_widget(x=100, y=0)

        result = self.client.post("/api/widgets/remove-many", json=[a["node_id"], b["node_id"]]).json()
        self.assertEqual(len(result["root"]["children"]), 0)

        self.client.post("/api/undo/undo")
        remaining = self.client.get("/api/widgets/document").json()["root"]["children"]
        self.assertEqual({c["node_id"] for c in remaining}, {a["node_id"], b["node_id"]})

    def test_remove_many_with_a_container_and_its_own_child_does_not_crash(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", width=200, height=200)
        child = self._add_widget(x=5, y=5, parent_id=frame["node_id"])

        response = self.client.post("/api/widgets/remove-many", json=[frame["node_id"], child["node_id"]])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()["root"]["children"]), 0)

    def test_duplicate_many_with_a_container_and_its_own_child_clones_only_once(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", width=200, height=200)
        child = self._add_widget(x=5, y=5, parent_id=frame["node_id"])

        result = self.client.post("/api/widgets/duplicate", json=[frame["node_id"], child["node_id"]]).json()
        # Only the frame's own clone is new -- the child was pruned from
        # the batch since its ancestor (the frame) is already in it, so
        # it's only cloned once as part of the frame's recursive clone,
        # not a second redundant time on its own.
        self.assertEqual(len(result["new_node_ids"]), 1)
        top_level = result["document"]["root"]["children"]
        self.assertEqual(len(top_level), 2)  # original frame + its one clone
        cloned_frame = next(c for c in top_level if c["node_id"] == result["new_node_ids"][0])
        self.assertEqual(len(cloned_frame["children"]), 1)

    def test_copy_with_a_container_and_its_own_child_pastes_only_one_subtree(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", width=200, height=200)
        child = self._add_widget(x=5, y=5, parent_id=frame["node_id"])

        self.client.post("/api/widgets/copy", json=[frame["node_id"], child["node_id"]])
        pasted = self.client.post("/api/widgets/paste").json()
        # Only the frame's own clone is new -- pasting a copied
        # container+its-own-child selection should reproduce ONE
        # subtree (frame + its child), not the child a second time.
        self.assertEqual(len(pasted["new_node_ids"]), 1)
        cloned_frame = next(
            c for c in pasted["document"]["root"]["children"] if c["node_id"] == pasted["new_node_ids"][0]
        )
        self.assertEqual(len(cloned_frame["children"]), 1)

    def test_locked_and_visible_round_trip_and_persist_through_save_and_reload(self) -> None:
        created = self._create_project()
        node = self._add_widget()

        self.client.patch(f"/api/widgets/{node['node_id']}/locked", json={"locked": True})
        self.client.patch(f"/api/widgets/{node['node_id']}/visible", json={"visible": False})
        document = self.client.get("/api/widgets/document").json()
        widget = document["root"]["children"][0]
        self.assertTrue(widget["locked"])
        self.assertFalse(widget["visible"])

        self.client.post("/api/projects/save")
        self.client.post("/api/projects/close")
        self.client.post("/api/projects/open", json={"path": created["root_path"]})
        reloaded = self.client.get("/api/widgets/document").json()["root"]["children"][0]
        self.assertTrue(reloaded["locked"])
        self.assertFalse(reloaded["visible"])

    def test_group_wraps_selected_widgets_in_a_new_container(self) -> None:
        self._create_project()
        a = self._add_widget(x=0, y=0, width=50, height=20)
        b = self._add_widget(x=100, y=50, width=50, height=20)

        result = self.client.post("/api/widgets/group", json=[a["node_id"], b["node_id"]]).json()
        self.assertEqual(len(result["new_node_ids"]), 1)
        top_level = result["document"]["root"]["children"]
        self.assertEqual(len(top_level), 1)
        group = top_level[0]
        self.assertEqual(group["node_id"], result["new_node_ids"][0])
        self.assertTrue(group["properties"]["is_group"])
        self.assertEqual({c["node_id"] for c in group["children"]}, {a["node_id"], b["node_id"]})
        # bounding box covers both members
        self.assertEqual(group["x"], 0)
        self.assertEqual(group["y"], 0)
        self.assertEqual(group["width"], 150)
        self.assertEqual(group["height"], 70)

    def test_group_preserves_z_order_relative_to_an_untouched_sibling_between_members(self) -> None:
        """Regression test for a real bug found while designing this
        round: grouping two non-adjacent members naively always
        appended the new group last (topmost), even over a sibling
        that used to sit strictly between the two grouped members in
        z-order. The group must land where the topmost grouped member
        used to be, relative to what's left."""
        self._create_project()
        a = self._add_widget(x=0, y=0)
        c = self._add_widget(x=50, y=0)  # stays behind, between a and b in z-order
        b = self._add_widget(x=100, y=0)

        result = self.client.post("/api/widgets/group", json=[a["node_id"], b["node_id"]]).json()
        top_level_ids = [c_["node_id"] for c_ in result["document"]["root"]["children"]]
        # c (untouched) must still be BEFORE the group in paint order --
        # the group represents where `b` (the topmost grouped member)
        # used to be, which was after `c`.
        self.assertEqual(top_level_ids, [c["node_id"], result["new_node_ids"][0]])

    def test_group_requires_at_least_two_widgets(self) -> None:
        self._create_project()
        node = self._add_widget()
        response = self.client.post("/api/widgets/group", json=[node["node_id"]])
        self.assertEqual(response.status_code, 400)

    def test_group_rejects_widgets_with_different_parents(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", width=200, height=200)
        inside = self._add_widget(x=5, y=5, parent_id=frame["node_id"])
        outside = self._add_widget(x=250, y=0)

        response = self.client.post("/api/widgets/group", json=[inside["node_id"], outside["node_id"]])
        self.assertEqual(response.status_code, 400)

    def test_ungroup_restores_children_to_the_groups_former_slot(self) -> None:
        self._create_project()
        a = self._add_widget(x=0, y=0)
        c = self._add_widget(x=50, y=0)
        b = self._add_widget(x=100, y=0)
        grouped = self.client.post("/api/widgets/group", json=[a["node_id"], b["node_id"]]).json()
        group_id = grouped["new_node_ids"][0]

        result = self.client.post(f"/api/widgets/{group_id}/ungroup").json()
        self.assertEqual(set(result["new_node_ids"]), {a["node_id"], b["node_id"]})
        top_level_ids = [n["node_id"] for n in result["document"]["root"]["children"]]
        # restored to roughly where the group sat: c, then a, then b
        self.assertEqual(top_level_ids, [c["node_id"], a["node_id"], b["node_id"]])

    def test_ungroup_rejects_a_widget_that_is_not_a_group(self) -> None:
        self._create_project()
        frame = self._add_widget(widget_type="QFrame", width=200, height=200)
        self._add_widget(x=5, y=5, parent_id=frame["node_id"])  # a real, hand-nested container -- not a synthetic group

        response = self.client.post(f"/api/widgets/{frame['node_id']}/ungroup")
        self.assertEqual(response.status_code, 400)

    def test_ungroup_rejects_a_group_with_no_children(self) -> None:
        self._create_project()
        a = self._add_widget(x=0, y=0)
        b = self._add_widget(x=100, y=0)
        group_id = self.client.post("/api/widgets/group", json=[a["node_id"], b["node_id"]]).json()["new_node_ids"][0]
        self.client.post(f"/api/widgets/{a['node_id']}/reparent", json={"new_parent_id": "root"})
        self.client.post(f"/api/widgets/{b['node_id']}/reparent", json={"new_parent_id": "root"})

        response = self.client.post(f"/api/widgets/{group_id}/ungroup")
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
