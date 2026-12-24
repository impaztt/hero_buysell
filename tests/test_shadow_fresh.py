"""넣는 돈의 비율을 재는 일봉(live/shadow.py ShadowDay._daily): 로컬 파일에 어제 줄이 없으면 아침 준비가 받은 줄로 채운다. 가짜 자료로만 본다(키움 · 인터넷 없음)."""
import unittest
from unittest import mock

from live import shadow as SH
from sim import rethink as RT
from tests.test_shadow_live import Day, _Dec

DAY, PREV = "20261215", "20261214"


def bars():
    """2024 · 2025년 70일씩 + 2026-12-01 ~ 12-14. 하루 폭은 늘 2%, 어제(12-14)만 10%."""
    D = {"%d%02d%02d" % (y, m, d): (100.0, 101.0, 99.0, 100.0) for y in (2024, 2025) for m in (1, 2, 3) for d in range(1, 25)}
    D.update({"202612%02d" % d: (100.0, 101.0, 99.0, 100.0) for d in range(1, 14)})
    D[PREV] = (100.0, 105.0, 95.0, 100.0)
    return D


class Fresh(unittest.TestCase):
    def day(self, dec, local):
        with mock.patch.object(SH, "daily_of", lambda c: dict(local) if c == "233740" else {}):
            return Day(dec, day=DAY)

    def test_fresh_tail_fills_stale_local(self):
        full = bars()
        dec = _Dec(go=True)
        dec.fresh = {"233740": {d: full[d] for d in sorted(full)[-8:]}}
        day = self.day(dec, {d: v for d, v in full.items() if d < PREV})          # 로컬에는 어제 줄이 없다
        try:
            w = RT.vol_weights([DAY], day.d._daily("233740"), live_open=1.0)[0]
            self.assertAlmostEqual(w, 2 / 3.6, places=6)                          # 어제까지의 5일: (2 × 4 + 10) ÷ 5 = 3.6
            self.assertEqual(len([r for r in day.log.kinds("alert") if "넣는 돈" in r[2]["msg"]]), 1)
            day.d._daily("233740")
            self.assertEqual(len([r for r in day.log.kinds("alert") if "넣는 돈" in r[2]["msg"]]), 1)   # 한 번만 알린다
        finally:
            day.close()

    def test_without_fresh_rows_nothing_changes(self):
        full = bars()
        stale = {d: v for d, v in full.items() if d < PREV}
        day = self.day(_Dec(go=True), stale)                                       # 판정 서버 흉내에는 fresh가 없다(저장된 값으로 다시 돌릴 때도 같다)
        try:
            self.assertEqual(day.d._daily("233740"), stale)
            self.assertAlmostEqual(RT.vol_weights([DAY], day.d._daily("233740"), live_open=1.0)[0], 1.0)
        finally:
            day.close()

    def test_local_up_to_date_is_untouched(self):
        full = bars()
        dec = _Dec(go=True)
        dec.fresh = {"233740": {d: (1.0, 2.0, 0.5, 1.0) for d in sorted(full)[-8:]}}   # 값이 달라도 로컬이 같은 날까지 있으면 로컬을 쓴다
        day = self.day(dec, full)
        try:
            self.assertEqual(day.d._daily("233740"), full)
            self.assertEqual(day.log.kinds("alert"), [])
        finally:
            day.close()

    def test_merge_keeps_other_codes_out_of_the_decision_data(self):
        full = bars()
        d = SH.Decider.__new__(SH.Decider)
        d.D, d.behind, d.fresh = {"233740": dict(full), "122630": dict(full)}, None, {}
        d.ready = {"ready": True, "tail": {"233740": {PREV: list(full[PREV])}, "229200": {PREV: [50.0, 51.0, 49.0, 50.0]}}}
        d._merge()
        self.assertNotIn("229200", d.D)                                           # 판정 자료에는 안 들어가고
        self.assertEqual(d.fresh["229200"][PREV], (50.0, 51.0, 49.0, 50.0))        # 넣는 돈의 비율 쪽에만 간다
        self.assertIsNone(d.behind)                                               # '어제 daily.sh를 안 돌림' 알림을 잘못 내지 않는다


if __name__ == "__main__":
    unittest.main()
