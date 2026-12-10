import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from common import state

TODAY = date(2026, 12, 10)


class StateTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "sub" / "state.json"

    def test_missing_file_is_empty(self):
        self.assertEqual(state.load(self.path, TODAY, 60), state.empty())

    def test_expired_keys_are_dropped_and_extra_keys_kept(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"version": 1, "seen": {"new": "2026-12-01", "old": "2026-09-01", "bad": "x"},
                                         "deliveries": {}, "recent": ["a"]}), encoding="utf-8")
        data = state.load(self.path, TODAY, 60)
        self.assertEqual(list(data["seen"]), ["new"])
        self.assertEqual(data["recent"], ["a"])

    def test_broken_file_raises(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{깨짐", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            state.load(self.path, TODAY, 60)

    def test_mark_deliver_and_roundtrip(self):
        data = state.empty()
        state.mark(data, ["k1"], TODAY)
        state.record_delivery(data, "career", TODAY, 123)
        state.save(self.path, data)
        again = state.load(self.path, TODAY, 60)
        self.assertTrue(state.is_seen(again, "k1"))
        self.assertTrue(state.delivered(again, "career", TODAY))
        self.assertFalse(state.delivered(again, "activities", TODAY))
        self.assertEqual(again["deliveries"]["career"]["message_id"], "123")
