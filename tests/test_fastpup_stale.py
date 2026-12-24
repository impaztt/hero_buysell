"""아침 준비의 옛 자료 검사(sim/fastpup.py stale). numpy가 없으면 건너뛴다(판정 프로그램은 uv 환경에서 돈다)."""
import unittest

try:
    import numpy  # noqa: F401
    from sim import fastpup as FP
except ImportError:                                       # pragma: no cover
    FP = None


def prep(day="20261223", us="20261222", vix="20261222", fx=("20040401", "20261221", "20261222"), kr="20261222", other=None):
    ext = {n: ({}, ["20261221", us]) for n in ("nq", "sox", "spx")}
    ext["vix"] = ({}, ["20261221", vix] if vix else [])
    base = {c: (kr, 1.0) for c in ("233740", "122630", "kq", "ks")}
    if other:
        base.update(other)
    return {"day": day, "base": base, "EXT": ext, "FXK": list(fx)}


@unittest.skipIf(FP is None, "numpy 없음")
class Stale(unittest.TestCase):
    def test_fresh_is_clean(self):
        self.assertEqual(FP.stale(prep()), [])

    def test_us_one_day_old(self):
        out = FP.stale(prep(us="20261221"))
        self.assertEqual(len(out), 3)
        self.assertTrue(all(x.startswith("미국") for x in out))

    def test_vix_one_day_old_or_missing(self):
        self.assertEqual(FP.stale(prep(vix="20261221")), ["VIX 20261221까지(간밤은 20261222)"])
        self.assertEqual(FP.stale(prep(vix=None)), ["VIX 없음까지(간밤은 20261222)"])

    def test_fx_one_day_old_empty_or_cut(self):
        self.assertEqual(FP.stale(prep(fx=("20040401", "20261218", "20261221"))), ["환율 20261221까지(국내 일봉은 20261222)"])
        self.assertEqual(FP.stale(prep(fx=())), ["환율 없음까지(국내 일봉은 20261222)"])
        self.assertEqual(len(FP.stale(prep(fx=("20260105", "20261221", "20261222")))), 1)      # 받다가 끊겨 올해 것만 온 경우

    def test_fx_ahead_of_stocks_is_fine(self):               # 12-31처럼 환율만 있는 날
        self.assertEqual(FP.stale(prep(day="20270104", us="20261231", vix="20261231", fx=("20040401", "20261230", "20261231"), kr="20261230")), [])

    def test_domestic_mismatch_still_reported(self):
        out = FP.stale(prep(other={"kq": ("20261221", 1.0)}))
        self.assertEqual(out, ["kq 20261221까지(다른 것은 20261222)"])

    def test_after_holiday_table_ends_it_says_so(self):      # 2028년: 표가 끝나면 미국 검사가 말없이 꺼지지 않고 준비를 막는다
        out = FP.stale(prep(day="20280103", us="20271201", vix="20271201"))
        self.assertEqual(len(out), 1)
        self.assertIn("NYSE_OFF", out[0])


if __name__ == "__main__":
    unittest.main()
