"""tools/marcador.py: the arithmetic the daily scoreboard rests on."""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("marcador", os.path.join(ROOT, "tools", "marcador.py"))
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

NOON_UTC_8DEC = 1796731200   # 2026-12-08 12:00 UTC = 07:00 ET, session of the 8th not closed yet


def row(date, sym, code, R, real_R, pnl, real_pnl, outcome, p, bid="x"):
    return {"date": date, "symbol": sym, "status": "settled", "R": R, "pnl": pnl, "outcome": outcome, "entry_at": date + "T14:40:00Z",
            "tm": {"p_target": p}, "run": {"code": code},
            "broker": {"id": bid, "status": "filled", "R": real_R, "pnl": real_pnl}}


class Marcador(unittest.TestCase):
    def test_sessions_count_closed_weekdays_only(self):
        self.assertEqual(M.sessions_done(NOON_UTC_8DEC), 4)           # 2, 3, 4 and 7 Dec; the 8th is still ahead
        self.assertEqual(M.sessions_done(NOON_UTC_8DEC + 10 * 3600), 5)  # after 16:05 ET the 8th counts

    def test_block_numbers(self):
        rs = [row("2026-12-02", "A", "c1", 2.0, 1.8, 20.0, 15.0, "target", 0.4),
              row("2026-12-03", "B", "c1", -1.0, -1.2, -10.0, -14.0, "stop", 0.2),
              row("2026-12-04", "C", "c1", 0.5, 0.5, 5.0, -30.0, "close", 0.3)]
        b = M.block(rs)
        self.assertEqual((b["trades"], b["real_n"]), (3, 3))
        self.assertAlmostEqual(b["real_pnl"], -29.0)
        self.assertAlmostEqual(b["real_dd"], -44.0)                   # peak +15 then -29: 44 below the peak
        self.assertAlmostEqual(b["err"], (0.2 + 0.2 + 0.0) / 3)
        self.assertAlmostEqual(b["p_pred"], 0.3)
        self.assertAlmostEqual(b["p_obs"], 1 / 3)
        self.assertEqual(b["refused"], [])

    def test_unmirrored_pass_is_reported(self):
        r = row("2026-12-02", "A", "c1", 1.0, None, 1.0, None, "target", 0.4)
        r["broker"] = {"skipped": "late trigger"}
        self.assertEqual(len(M.block([r])["refused"]), 1)

    def test_render_splits_by_code_and_stops_on_the_loss_limit(self):
        rs = [row("2026-12-02", "A", "c1", 1.0, 1.0, 5.0, -260.0, "target", 0.4),
              row("2026-12-07", "B", "c2", 1.0, 1.0, 5.0, 5.0, "target", 0.4)]
        state = {"server_time": NOON_UTC_8DEC, "files": {"journal": {"data": rs}, "watch": {"data": {}}}}
        txt = M.render(state)
        self.assertIn("Codigo c1", txt)
        self.assertIn("Codigo c2", txt)
        self.assertIn("PARAR", txt)                                   # -255 cumulative is past the -250 stop
        self.assertNotIn(chr(0x2014), txt)

    def test_attribute_drops_rows_before_the_test_and_gives_no_signal_rows_the_code_of_their_day(self):
        rs = [{"date": "2026-12-01", "symbol": "OLD", "status": "settled"},
              row("2026-12-02", "A", "c1", 1.0, 1.0, 5.0, 5.0, "target", 0.4),
              {"date": "2026-12-02", "symbol": "B", "status": "no_trade"},
              {"date": "2026-12-03", "symbol": "C", "status": "no_trade"}]          # a day with no entry has no code at all
        codes, excluded = M.attribute(rs)
        self.assertEqual(excluded, 1)
        self.assertEqual({k: len(v) for k, v in codes.items()}, {"c1": 2, "sin codigo": 1})

    def test_coverage_uses_the_notify_formula_for_closed_sessions_of_the_test_only(self):
        cov = {"2026-12-02": 365, "_expected_2026-12-02": 395, "2026-12-03": 100, "_expected_2026-12-03": 215,
               "2026-12-08": 50, "2026-12-01": 300}
        got = M.coverage(cov, M.last_closed(NOON_UTC_8DEC))                          # the 8th is still open, the 1st is before START
        self.assertEqual(got, {"2026-12-02": 92.4, "2026-12-03": 46.5})

    def test_summary_flags_the_coverage_stop_and_the_criterion_per_code(self):
        rs = [row("2026-12-02", "A", "c1", 1.0, 1.0, 5.0, 5.0, "target", 0.4)]
        files = {"journal": {"data": rs}, "coverage": {"data": {"2026-12-02": 300, "_expected_2026-12-02": 395}}}
        sm = M.summary({"server_time": NOON_UTC_8DEC, "files": files})
        self.assertTrue(sm["coverage_stop_hit"])                                      # 76 % is under the 90 % stop
        self.assertFalse(sm["blocks"][0]["cov_ok"])
        self.assertEqual(sm["coverage_missing"], ["2026-12-03", "2026-12-04", "2026-12-07"])
        self.assertIsNone(M.summary({"server_time": NOON_UTC_8DEC, "files": {"journal": {"data": rs}}})["coverage_missing"])   # no file: unknown, not zero


if __name__ == "__main__":
    unittest.main()
