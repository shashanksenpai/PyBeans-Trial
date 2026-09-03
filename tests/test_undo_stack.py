"""
Tests for FR-026 Undo/Redo (UndoStack). Pure Python, no PySide6/display
needed -- run with `python -m unittest tests.test_undo_stack`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design.undo_stack import UndoStack


class ResetEstablishesBaseline(unittest.TestCase):
    def test_fresh_stack_cannot_undo_or_redo(self) -> None:
        stack = UndoStack()
        stack.reset({"state": 0})
        self.assertFalse(stack.can_undo)
        self.assertFalse(stack.can_redo)
        self.assertIsNone(stack.undo())
        self.assertIsNone(stack.redo())

    def test_reset_discards_prior_history(self) -> None:
        stack = UndoStack()
        stack.reset({"state": 0})
        stack.push({"state": 1})
        stack.reset({"state": "fresh"})
        self.assertFalse(stack.can_undo)
        self.assertFalse(stack.can_redo)


class PushUndoRedo(unittest.TestCase):
    def setUp(self) -> None:
        self.stack = UndoStack()
        self.stack.reset({"state": 0})

    def test_push_makes_undo_available(self) -> None:
        self.stack.push({"state": 1})
        self.assertTrue(self.stack.can_undo)
        self.assertFalse(self.stack.can_redo)

    def test_undo_returns_previous_state(self) -> None:
        self.stack.push({"state": 1})
        self.stack.push({"state": 2})
        self.assertEqual(self.stack.undo(), {"state": 1})
        self.assertTrue(self.stack.can_undo)
        self.assertTrue(self.stack.can_redo)

    def test_undo_to_baseline_then_cannot_undo_further(self) -> None:
        self.stack.push({"state": 1})
        self.assertEqual(self.stack.undo(), {"state": 0})
        self.assertFalse(self.stack.can_undo)
        self.assertIsNone(self.stack.undo())

    def test_redo_replays_the_undone_state(self) -> None:
        self.stack.push({"state": 1})
        self.stack.push({"state": 2})
        self.stack.undo()
        self.assertEqual(self.stack.redo(), {"state": 2})
        self.assertFalse(self.stack.can_redo)

    def test_push_after_undo_discards_redo_tail(self) -> None:
        self.stack.push({"state": 1})
        self.stack.push({"state": 2})
        self.stack.undo()  # cursor back at state 1; state 2 is now a redo candidate
        self.stack.push({"state": "branched"})
        self.assertFalse(self.stack.can_redo)
        self.assertEqual(self.stack.undo(), {"state": 1})

    def test_multiple_undo_then_multiple_redo_round_trips(self) -> None:
        for n in range(1, 6):
            self.stack.push({"state": n})
        for expected in (4, 3, 2, 1, 0):
            self.assertEqual(self.stack.undo(), {"state": expected})
        self.assertIsNone(self.stack.undo())
        for expected in (1, 2, 3, 4, 5):
            self.assertEqual(self.stack.redo(), {"state": expected})
        self.assertIsNone(self.stack.redo())


class MaxDepthEviction(unittest.TestCase):
    def test_oldest_entries_dropped_beyond_max_depth(self) -> None:
        stack = UndoStack(max_depth=3)
        stack.reset({"state": 0})
        for n in range(1, 6):  # push 5 more; only 3 total may survive
            stack.push({"state": n})
        # Should be able to undo exactly twice (3 states retained: 3, 4, 5)
        self.assertEqual(stack.undo(), {"state": 4})
        self.assertEqual(stack.undo(), {"state": 3})
        self.assertFalse(stack.can_undo)

    def test_invalid_max_depth_raises(self) -> None:
        with self.assertRaises(ValueError):
            UndoStack(max_depth=0)


if __name__ == "__main__":
    unittest.main()
