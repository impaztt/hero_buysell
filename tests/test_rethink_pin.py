"""해의 기준을 못박는 장치(sim/rethink.py의 PIN): 비어 있으면 그대로, 있으면 그해만 덮어쓴다."""
import json
import os
import tempfile
import unittest

from sim import rethink as RT

PICKED = {"A": {"2026": {"a": 0.58, "g": 99.0, "n": -1}, "2027": {"a": 0.55, "g": 99.0, "n": -1}},
          "B": {"2026": {"a": 0.58, "g": 0.5, "n": -1}, "2027": {"a": 0.55, "g": 0.6, "n": -1}}}


class Pin(unittest.TestCase):
    def test_default_pin_is_empty(self):
        self.assertEqual(RT.PIN, {})                                     # 사용자가 정하기 전에는 아무것도 못박지 않는다

    def test_empty_pin_changes_nothing(self):
        out, changed = RT.pinned(PICKED, {})
        self.assertEqual(out, PICKED)
        self.assertEqual(changed, {})

    def test_pin_overrides_only_that_year_and_field(self):
        out, changed = RT.pinned(PICKED, {"2027": {"a": 0.58}})
        self.assertEqual(out["B"]["2027"], {"a": 0.58, "g": 0.6, "n": -1})
        self.assertEqual(out["A"]["2027"]["a"], 0.58)
        self.assertEqual(out["B"]["2026"], PICKED["B"]["2026"])
        self.assertEqual(changed, {"2027": {"a": [0.55, 0.58]}})
        self.assertEqual(PICKED["B"]["2027"]["a"], 0.55)                 # 넘겨준 것은 건드리지 않는다

    def test_pin_equal_to_the_pick_is_not_a_change(self):
        self.assertEqual(RT.pinned(PICKED, {"2026": {"a": 0.58}})[1], {})

    def test_load_plan_applies_the_pin_to_an_old_file(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump({"made": "x", "params": PICKED, "rules": {}}, open(os.path.join(d, "rethink.json"), "w"))
            self.assertEqual(RT.load_plan(d)["2027"], {"a": 0.55, "g": 0.6})
            old, RT.PIN = RT.PIN, {"2027": {"a": 0.58}}
            try:
                self.assertEqual(RT.load_plan(d)["2027"], {"a": 0.58, "g": 0.6})
                self.assertEqual(RT.load_plan(d)["2026"], {"a": 0.58, "g": 0.5})
            finally:
                RT.PIN = old


if __name__ == "__main__":
    unittest.main()
