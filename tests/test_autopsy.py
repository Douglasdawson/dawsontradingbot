"""tools/autopsy.py: the arithmetic the report rests on."""
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("autopsy", os.path.join(ROOT, "tools", "autopsy.py"))
A = importlib.util.module_from_spec(spec)
_path = sys.path[:]
spec.loader.exec_module(A)
sys.path[:] = _path          # forward/ has test files with the same names as tests/: keep it out of discovery


class Autopsy(unittest.TestCase):
    def test_ts_reads_alpaca_nanoseconds(self):
        self.assertAlmostEqual(A.ts("2026-12-03T14:51:08.394267319Z") - A.ts("2026-12-03T14:50:00Z"), 68.394267, places=5)
        self.assertEqual(A.et(A.ts("2026-12-03T14:50:00Z")), "09:50:00")

    def test_slippage_parts_add_up_to_the_slippage(self):
        row = {"entry": 422.95}
        marks = {"bar_close": {"bid": 422.84, "ask": 422.94}, "submitted": {"bid": 423.2, "ask": 423.3}}
        s = A.split_slippage(row, marks, 423.36)
        self.assertAlmostEqual(s["data"] + s["delay"] + s["half_spread"] + s["during_fill"], 423.36 - 422.95, places=3)
        self.assertAlmostEqual(s["half_spread"], 0.05, places=3)
        self.assertIsNone(A.split_slippage(row, {}, 423.36))

    def test_excursion_measures_from_the_fill_to_the_exit(self):
        bars = [{"t": 0, "h": 101.0, "l": 99.5}, {"t": 60, "h": 103.0, "l": 100.5}, {"t": 120, "h": 110.0, "l": 90.0}]
        x = A.excursion(bars, 10, 120, 100.0, 98.0, 104.0)        # the third bar starts at the exit: not counted
        self.assertEqual((x["best"], x["worst"]), (3.0, -0.5))
        self.assertEqual((x["to_target"], x["to_stop"]), (0.75, 0.25))
        self.assertIsNone(A.excursion(bars, 500, 600, 100.0, 98.0, 104.0))


if __name__ == "__main__":
    unittest.main()
