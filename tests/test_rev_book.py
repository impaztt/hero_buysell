"""점검(팀 8 rev-new): 가상 장부를 그림자 매매에 붙인 자리(live/shadow.py live() · live/book.py). 고치기 전의 코드에서는 실패했다.

  cd <복제본> && PYTHONPATH=. python3 -m unittest discover -s <이 폴더> -p 'test_rev_book.py' -v
"""
import os
import tempfile
import unittest
from unittest import mock

from live import book as BK
from live import shadow as SH
from sim import rethink as RT

G, P = "233740", "229200"


def S(hms):
    return int(hms[:2]) * 3600 + int(hms[2:4]) * 60 + int(hms[4:6])


class _Log:
    def __init__(self):
        self.rows = []

    def w(self, t, kind, **k):
        self.rows.append((t, kind, k))


def bare_decider(local, tail):
    """파일 · 판정 서버 없이 Decider의 일봉 합치기(_merge)만 쓴다."""
    dec = object.__new__(SH.Decider)
    dec.mode, dec.latency, dec.plan, dec.proc, dec.behind = "fast", 0, {}, None, None
    dec.D = {c: dict(local) for c in SH.DECIDE}
    dec.ready = {"ready": True, "tail": tail}
    dec._merge()
    return dec


class StaleLocalDaily(unittest.TestCase):
    """어제 ./daily.sh를 안 돌린 날: 판정은 아침 준비가 받은 어제 일봉으로 채우는데(Decider._merge),
    넣는 돈(그림자 매매 _buy · 장부 weight)과 장부의 전날 종가(last_close)는 ShadowDay.D(옛 로컬 일봉)를 그대로 쓴다."""
    DAY, YDAY = "20261223", "20261222"

    def setUp(self):
        self.local = {"202612%02d" % i: (4700.0, 4800.0, 4600.0, 4700.0) for i in (14, 15, 16, 17, 18, 21)}      # 어제(12-22) 줄이 없다
        self.tail = {c: {self.YDAY: [4730.0, 4760.0, 4450.0, 4470.0]} for c in SH.DECIDE}                        # 아침 준비가 방금 받은 어제 줄

    def shadow_day(self):
        with mock.patch.object(SH, "daily_of", lambda c: dict(self.local)):
            dec = bare_decider(self.local, self.tail)
            sd = SH.ShadowDay(self.DAY, [(G, 1.0), (P, 0.7)], [], dec, SH.Guard({}), _Log(), live=True)
        return dec, sd

    def test_decider_fills_yesterday_but_sizing_dailies_do_not(self):
        dec, sd = self.shadow_day()
        self.assertIn(self.YDAY, dec.D[G])                                 # 판정 쪽: 채워짐
        self.assertIn("daily.sh", dec.behind)                              # 알림도 '받은 값으로 채워서 판정한다'고 한다
        self.assertEqual(max(q for q in sd._daily(G) if q < self.DAY), self.YDAY)   # 넣는 돈 쪽: 고치기 전에는 20261221(그제). 넣는 돈을 잴 때(_daily) 아침에 받은 줄로 채운다

    def test_book_prev_close_is_yesterdays(self):
        dec, sd = self.shadow_day()
        D = sd._daily(G)                                                   # live()의 last_close와 같은 식
        got = D[max(q for q in D if q < self.DAY)][3]
        self.assertEqual(got, 4470.0)                                      # 고치기 전: 4700.0(그제 종가) → 밤에 든 몫의 아침 평가 · 하루 손실 한도의 기준(eq0)이 어긋난다


class RollMark(unittest.TestCase):
    """밤에 든 몫은 장부가 종가 단일가를 직접 받아 값을 안다. 다음 날 아침 옛 일봉의 '전날 종가'로 덮으면 아침 돈(eq0)이 어제 끝 돈과 달라진다."""
    NIGHT = {"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0}

    def test_morning_money_equals_last_nights_money(self):
        with tempfile.TemporaryDirectory() as t:
            path, notes = os.path.join(t, "book.json"), []
            b = BK.Book(path, "20261223", 10_000_000, weight=lambda c: 1.0, night=self.NIGHT, note=lambda k, tt, **kw: notes.append((k, kw)))
            b.on_tick(G, S("151900"), 4000, 4005, 4000)
            b.on_tick(P, S("151900"), 12000, 12005, 12000)
            b.on_index("kq", S("151910"), 745.0)
            b.on_clock(S("151915"))                                        # 밤 판정: 산다
            b.on_clock(S("152000"))
            b.on_close(G, S("153010"), 3990)                               # 종가 단일가 3,990원에 삼
            b.on_close(P, S("153012"), 11990)
            end = b.finish()["acc"]["gen"]["equity"]
            stale = {G: 4400, P: 12500}                                    # 로컬 일봉에 어제 줄이 없어 그제 종가가 '전날 종가'로 들어온다
            b2 = BK.Book(path, "20261224", 10_000_000, prev_close=lambda c: stale[c], weight=lambda c: 1.0, note=lambda k, tt, **kw: notes.append((k, kw)))
            self.assertEqual(round(b2.s["acc"]["gen"]["eq0"]), end)        # 지금: 어제 끝 돈보다 약 51만 원(5.1%) 많다 → 시가에 팔자마자 '오늘 −5%'로 잡힌다


class NightSizing(unittest.TestCase):
    """밤 몫의 크기는 장부 · 시험대가 같은 식이어야 한다(참고로 남기는 통과 시험): min(밤 비율 × 출렁임 비율, 한도) × 지금 가진 돈."""

    def test_night_quantity_formula(self):
        b = BK.Book(None, "20261223", 10_000_000, weight=lambda c: 0.6, night={"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0})
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151910"), 745.0)
        b.on_clock(S("151915"))
        want = {k: sum(o["qty"] for o in b.s["acc"][k]["orders"].values() if o["side"] == "buy") for k in BK.SETUPS}
        self.assertEqual(want["gen"], int(0.5 * 0.6 * 10_000_000 // (4000 * (1 + BK.FEE))))
        self.assertEqual(want["pen"], int(0.5 * 0.6 * 10_000_000 // (12000 * (1 + BK.FEE))))       # 퇴직연금도 계좌 전체(따로 둔 30% 포함)의 50% × 출렁임


class Unused(unittest.TestCase):
    def test_vol_weights_window_shifts_when_yesterday_is_missing(self):
        """출렁임 비율은 직전 5일로 잰다 → 어제 줄이 빠지면 창이 하루 밀린다(값이 달라진다는 것만 보인다. 통과하는 시험)."""
        D = {}
        for y in (2024, 2025):
            for m in range(1, 13):
                for d in range(1, 21):
                    D["%d%02d%02d" % (y, m, d)] = (100.0, 102.0, 98.0, 100.0)                 # 평소 폭 4%
        for i, rng in zip((14, 15, 16, 17, 18, 21, 22), (4, 4, 4, 4, 4, 4, 16)):
            D["202612%02d" % i] = (100.0, 100.0 + rng / 2, 100.0 - rng / 2, 100.0)             # 어제(12-22)만 크게 출렁임
        fresh = RT.vol_weights(["20261223"], D, live_open=1.0)[0]
        stale = RT.vol_weights(["20261223"], {k: v for k, v in D.items() if k != "20261222"}, live_open=1.0)[0]
        self.assertAlmostEqual(fresh, 4 / 6.4, places=6)                   # 직전 5일 평균 6.4% → 62.5%만 넣는다
        self.assertEqual(stale, 1.0)                                       # 어제 줄이 없으면 100%를 넣는다


if __name__ == "__main__":
    unittest.main()
