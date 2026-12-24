"""가상 계좌 장부(live/book.py, 주문 없음). 값은 손으로 셈한 것과 원 단위로 맞댄다."""
import os
import tempfile
import unittest

from live import book as BK

G, P = "233740", "229200"
M = 10_000_000


def S(hms):
    return int(hms[:2]) * 3600 + int(hms[2:4]) * 60 + int(hms[4:6])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "book.json")
        self.notes = []

    def book(self, day="20261223", w=1.0, night=None, prev=None, path=True):
        return BK.Book(self.path if path else None, day, M, prev_close=lambda c: (prev or {}).get(c), weight=lambda c: w, night=night,
                       note=lambda kind, t, **kw: self.notes.append((kind, kw)))

    def alerts(self):
        return [kw["msg"] for kind, kw in self.notes if kind == "book_alert"]

    def buy(self, b, t0="090010", gp=4000, pp=12000):
        """두 종목의 첫 체결 → 판정 '산다' → 다음 체결에 매도호가로 산다."""
        b.on_tick(G, S(t0), gp, gp + 5, gp)
        b.on_tick(P, S(t0), pp, pp + 5, pp)
        b.on_decision(True, "시험", S(t0) + 20, S("090005"))
        b.on_tick(G, S(t0) + 21, gp, gp + 5, gp)
        b.on_tick(P, S(t0) + 21, pp, pp + 5, pp)

    def close(self, b, gp=4100, pp=12100, clock=True):
        if clock:
            b.on_clock(S("152000"))
        b.on_close(G, S("153010"), gp)
        b.on_close(P, S("153012"), pp)
        return b.finish()["acc"]


class DayLeg(Base):
    def test_day_in_won(self):
        b = self.book(night={"kq5": 2.0, "kq_prev": 760.0, "vix": 15.0})   # 밤은 안 사는 날(VIX 15)
        self.buy(b)
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151910"), 761.0)
        b.on_clock(S("151915"))
        a = b.s["acc"]
        self.assertEqual((a["gen"]["legs"]["day"]["qty"], a["pen"]["legs"]["day"]["qty"]), (2496, 583))   # 1,000만 ÷ (4,005 × 1.00015), 700만 ÷ (12,005 × 1.00015)
        out = self.close(b)
        self.assertEqual((out["gen"]["equity"], out["pen"]["equity"]), (10_234_085, 10_053_277))
        self.assertEqual((out["gen"]["legs"], out["pen"]["legs"]), ({}, {}))
        self.assertEqual(self.alerts(), [])                           # 제때 판 날에는 알림이 없다

    def test_weight_scales_money(self):
        b = self.book(w=0.5)
        self.buy(b)
        a = b.s["acc"]
        self.assertEqual((a["gen"]["legs"]["day"]["qty"], a["pen"]["legs"]["day"]["qty"]), (1248, 291))     # 절반의 돈
        self.assertLessEqual(291 * 12005 * (1 + BK.FEE), 0.7 * 0.5 * M)

    def test_restart_does_not_buy_twice(self):
        b = self.book()
        self.buy(b)
        b2 = self.book()                                               # 껐다 켬: 같은 파일
        self.assertTrue(b2.restored)
        b2.on_decision(True, "다시", S("090100"), S("090005"))
        b2.on_tick(G, S("090101"), 4000, 4005, 4000)
        self.assertEqual(b2.s["acc"]["gen"]["legs"]["day"]["qty"], 2496)
        out = self.close(b2)
        self.assertEqual((out["gen"]["equity"], out["pen"]["equity"]), (10_234_085, 10_053_277))

    def test_rest_day_does_nothing(self):
        b = self.book()
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_decision(False, "쉰다", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        out = self.close(b)
        self.assertEqual((out["gen"]["equity"], out["gen"]["orders"]), (M, {}))

    def test_late_decision_does_not_buy(self):
        b = self.book()
        b.on_tick(G, S("091500"), 4000, 4005, 4000)
        b.on_tick(P, S("091500"), 12000, 12005, 12000)
        b.on_decision(True, "늦음", S("091501"), S("090005"))          # 시가 뒤 10분이 지남
        b.on_tick(G, S("091502"), 4000, 4005, 4000)
        self.assertEqual(b.s["acc"]["gen"]["legs"], {})
        self.assertTrue(any("지나 사지 않음" in m for m in self.alerts()))

    def test_decision_before_first_tick_buys_on_next_tick(self):
        b = self.book()
        b.on_tick(G, S("090005"), 4000, 4005, 4000)
        b.on_decision(True, "간격", S("090006"), S("090005"))          # 229200은 아직 체결이 없다
        self.assertIn("wait_buy", b.s["acc"]["pen"])
        b.on_tick(P, S("090059"), 12000, 12005, 12000)                # 그 종목의 첫 체결(대개 시가 단일가): 크기를 정해 주문만 만든다
        a = b.s["acc"]["pen"]
        self.assertEqual(a["legs"], {})                               # 이 체결의 값에 산 것으로 셈하지 않는다(좋게 적히지 않게)
        self.assertEqual(a["orders"]["20261223:day:buy"]["st"], "new")
        b.on_tick(P, S("090100"), 12010, 12015, 12010)                # 다음 체결의 매도호가에 산다
        self.assertEqual((a["legs"]["day"]["qty"], a["legs"]["day"]["buy"]), (582, 12015.0))   # 수량은 첫 체결 때 정한 583, 값이 올라 넣기로 한 돈(700만) 안에서 582주
        self.assertNotIn("wait_buy", a)

    def test_no_tick_in_window_gives_up(self):
        b = self.book()
        b.on_tick(G, S("090005"), 4000, 4005, 4000)
        b.on_decision(True, "간격", S("090006"), S("090005"))
        b.on_clock(S("091007"))
        self.assertNotIn("wait_buy", b.s["acc"]["pen"])
        b.on_tick(P, S("091008"), 12000, 12005, 12000)
        self.assertEqual(b.s["acc"]["pen"]["legs"], {})

    def test_close_before_clock_still_sells(self):
        b = self.book()
        self.buy(b)
        out = self.close(b, clock=False)                               # 15:20 뒤의 시계가 한 번도 안 불린 채 종가가 옴
        self.assertEqual((out["gen"]["legs"], out["pen"]["legs"]), ({}, {}))
        self.assertEqual(out["gen"]["equity"], 10_234_085)

    def test_stop_blocks_buy_but_not_sell(self):
        b = self.book()
        self.buy(b)
        b.stop_buys("체결 200초 끊김")
        out = self.close(b)
        self.assertEqual(out["gen"]["legs"], {})                       # 파는 일은 막지 않는다
        b2 = self.book(day="20261224", prev={G: 4100, P: 12100})
        b2.stop_buys("멈춤 파일(STOP)")
        self.buy(b2)
        self.assertEqual(b2.s["acc"]["gen"]["legs"], {})


class Carry(Base):
    def test_unsold_day_leg_and_todays_buy_both_sell(self):
        b = self.book()
        self.buy(b)
        b.on_clock(S("152000"))
        b.on_clock(S("153900"))                                        # 종가 단일가를 받지 못함
        out = b.finish()["acc"]
        self.assertEqual(out["gen"]["legs"]["day"]["qty"], 2496)
        self.assertTrue(any("체결을 받지 못함" in m for m in self.alerts()))
        b2 = self.book(day="20261224", prev={G: 4100, P: 12100})
        b2.on_clock(S("085900"))
        b2.on_open(G, S("090003"), 4110, True)
        b2.on_open(P, S("090003"), 12110, True)
        self.assertEqual(b2.s["acc"]["gen"]["legs"], {})               # 어제 것은 시가에 팜
        self.buy(b2, gp=4110, pp=12110)
        self.assertIn("day", b2.s["acc"]["gen"]["legs"])
        out = self.close(b2, 4150, 12150)
        self.assertEqual((out["gen"]["legs"], out["pen"]["legs"]), ({}, {}))   # 오늘 산 것도 종가에 팔림(주문 이름이 겹치지 않음)
        self.assertEqual({o["st"] for o in out["gen"]["orders"].values()}, {"done"})

    def test_keep_q_does_not_leak_to_next_day(self):
        night = {"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0}
        b = self.book(night=night)
        self.buy(b)
        b.on_index("kq", S("151910"), 745.0)
        b.on_tick(G, S("151912"), 3990, 3995, 3990)
        b.on_tick(P, S("151912"), 11990, 11995, 11990)
        b.on_clock(S("151915"))
        self.assertGreater(b.s["acc"]["gen"].get("keep_q", 0), 0)
        b.finish()                                                     # 종가를 못 받은 날
        b2 = self.book(day="20261224", prev={G: 3990, P: 11990})
        self.assertNotIn("keep_q", b2.s["acc"]["gen"])


class Night(Base):
    NIGHT = {"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0}

    def eve(self, b, kq=745.0):
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_tick(P, S("151900"), 12000, 12005, 12000)
        b.on_index("kq", S("151910"), kq)
        b.on_clock(S("151915"))

    def test_night_in_won(self):
        b = self.book(night=self.NIGHT)
        self.eve(b)                                                    # 코스닥 −1.97% < −1.6%, VIX 25
        self.assertTrue(b.s["night"]["go"])
        out = self.close(b, 3990, 11990)
        self.assertEqual(out["gen"]["legs"]["night"]["qty"], 1249)     # 500만 ÷ (4,000 × 1.00015)
        self.assertEqual(out["gen"]["equity"], 9_999_252)
        b2 = self.book(day="20261224", prev={G: 3990, P: 11990})
        b2.on_clock(S("085900"))
        b2.on_open(G, S("090004"), 4100, True)
        b2.on_open(P, S("090004"), 12100, True)
        out = b2.finish()["acc"]
        self.assertEqual((out["gen"]["legs"], out["gen"]["equity"]), ({}, 10_135_874))
        self.assertEqual((out["gen"]["total"], out["gen"]["days"]), (1.359, 2))   # 처음 1,000만 원 대비(이틀)

    def test_small_fall_or_low_vix_does_not_buy(self):
        b = self.book(night=self.NIGHT)
        self.eve(b, kq=750.0)                                          # −1.32%: 기준(−1.6%)에 못 미침
        self.assertFalse(b.s["night"]["go"])
        b = self.book(night=dict(self.NIGHT, vix=19.9), path=False)
        self.eve(b)
        self.assertFalse(b.s["night"]["go"])

    def test_unknown_values_do_not_buy(self):
        b = self.book(night=dict(self.NIGHT, why="VIX가 20261221까지(간밤은 20261222)"))
        self.eve(b)
        b.on_clock(S("151950"))
        self.assertIsNone(b.s["night"]["go"])
        out = self.close(b)
        self.assertEqual(out["gen"]["legs"], {})
        b = self.book(night=self.NIGHT, path=False)                    # 지수 값이 60초보다 옛것
        b.on_tick(G, S("151900"), 4000, 4005, 4000)
        b.on_index("kq", S("151700"), 745.0)
        b.on_clock(S("151950"))
        self.assertIsNone(b.s["night"]["go"])

    def test_late_open_sells_at_next_tick(self):
        b = self.book(night=self.NIGHT)
        self.eve(b)
        self.close(b, 3990, 11990)
        b2 = self.book(day="20261224", prev={G: 3990, P: 11990})
        b2.on_clock(S("092700"))                                       # 09:27에야 켜짐
        b2.on_tick(G, S("092701"), 4100, 4105, 4095)
        self.assertEqual(b2.s["acc"]["gen"]["legs"], {})
        self.assertEqual(b2.s["acc"]["gen"]["trades"][-1]["sell"], 4095)   # 매수호가에 팜


class Overlap(Base):
    """낮에 산 날 밤 B가 겹친다: 밤 몫만큼은 종가에 팔지 않고 든다. 주문할 일 · 체결 기록의 수량도 실제 수량이어야 한다(팀 7 감사 A4)."""
    NIGHT = {"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0}

    def run_day(self, w=1.0):
        b = self.book(night=self.NIGHT, w=w)
        self.buy(b)                                                    # 일반 2,496주 · 퇴직연금 583주
        b.on_tick(G, S("151900"), 3900, 3905, 3900)
        b.on_tick(P, S("151900"), 11900, 11905, 11900)
        b.on_index("kq", S("151910"), 745.0)
        b.on_clock(S("151915"))                                        # 밤 판정: 산다
        b.on_clock(S("152000"))
        return b

    def orders(self, b, k, side):
        return [(kw["qty"], kw.get("keep")) for kind, kw in self.notes if kind == "book_order" and kw["acc"] == BK.SETUPS[k]["name"] and kw["side"] == side and kw["how"] == "종가 단일가"]

    def test_sell_order_leaves_the_night_part(self):
        b = self.run_day()
        gen = b.s["acc"]["gen"]
        keep = gen["keep_q"]
        self.assertEqual(keep, 1248)                                   # 계좌 9,735,387원의 50% ÷ (3,900 × 1.00015)
        self.assertEqual(self.orders(b, "gen", "매도"), [(2496 - keep, keep)])   # 전부가 아니라 밤 몫을 뺀 수량
        self.assertEqual(self.orders(b, "gen", "매수"), [])              # 낮에 산 것이 더 많아 밤에 더 살 것은 없음
        out = self.close(b, 3890, 11890, clock=False)
        fills = [kw["qty"] for kind, kw in self.notes if kind == "book_fill" and kw["acc"] == "일반" and kw["side"] == "매도"]
        self.assertEqual(fills, [2496 - keep])                         # 체결 기록도 실제 판 수량
        self.assertEqual(out["gen"]["legs"]["night"]["qty"], keep)
        self.assertEqual(out["gen"]["trades"][-1]["kept"], keep)
        self.assertEqual(out["gen"]["legs"]["night"]["buy"], 3890)      # 넘긴 몫은 종가로 다시 잡는다

    def test_whole_day_leg_kept_writes_a_zero_sell_and_buys_the_rest(self):
        b = self.book(night=self.NIGHT)
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_tick(P, S("090010"), 12000, 12005, 12000)
        b.weight = lambda c: 0.2                                       # 낮에는 20%만
        b.on_decision(True, "시험", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        b.on_tick(P, S("090031"), 12000, 12005, 12000)
        have = b.s["acc"]["gen"]["legs"]["day"]["qty"]
        b.weight = lambda c: 1.0                                       # 밤에는 50%
        b.on_tick(G, S("151900"), 3900, 3905, 3900)
        b.on_tick(P, S("151900"), 11900, 11905, 11900)
        b.on_index("kq", S("151910"), 745.0)
        b.on_clock(S("151915"))
        b.on_clock(S("152000"))
        want = b.s["acc"]["gen"]["keep_q"] + self.orders(b, "gen", "매수")[0][0]
        self.assertEqual(b.s["acc"]["gen"]["keep_q"], have)             # 낮 몫 전부를 든다
        self.assertEqual(self.orders(b, "gen", "매도"), [(0, have)])      # 팔 것 0주라고 적는다
        out = self.close(b, 3890, 11890, clock=False)
        self.assertEqual(out["gen"]["legs"]["night"]["qty"], want)
        self.assertNotIn("day", out["gen"]["legs"])

    def test_missed_night_minute_is_recorded(self):
        b = self.book(night=self.NIGHT)
        b.on_index("kq", S("151800"), 745.0)
        b.on_clock(S("151859"))
        b.on_clock(S("152001"))                                        # 15:19대에 한 번도 불리지 않음
        self.assertIsNone(b.s["night"]["go"])
        self.assertTrue(any("놓침" in m for m in self.alerts()))
        self.assertEqual([kw["go"] for kind, kw in self.notes if kind == "book_night"], [None])


class Limit(Base):
    def test_daily_limit_sells_all_and_halts(self):
        b = self.book()
        self.buy(b)
        b.on_tick(G, S("100000"), 3590, 3595, 3590)                    # −10.3%: 알림만
        self.assertIsNone(b.s["acc"]["gen"]["halted"])
        self.assertTrue(any("한도는" in m for m in self.alerts()))
        b.on_tick(G, S("110000"), 3190, 3195, 3190)                    # −20.3%: 닿음
        self.assertIn("한도", b.s["acc"]["gen"]["halted"])
        b.on_tick(G, S("110001"), 3185, 3190, 3185)                    # 다음 체결의 매수호가에 전량 매도
        self.assertEqual(b.s["acc"]["gen"]["legs"], {})
        out = self.close(b, 3300, 12100)
        self.assertEqual(out["gen"]["equity"], round(2020.528 + 2496 * 3185 * (1 - BK.FEE)))
        self.assertIsNone(out["pen"]["halted"])                        # 다른 계좌는 그대로

    def test_broken_file_is_not_overwritten(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{깨짐")
        with self.assertRaises(RuntimeError):
            self.book()
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{깨짐")


class NightInputs(unittest.TestCase):
    def test_inputs(self):
        kq = {"202612%02d" % d: (760.0, 770.0, 750.0, 765.0) for d in (15, 16, 17, 18, 21, 22)}
        vix = {"20261221": (20, 21, 19, 20.5), "20261222": (20, 22, 19, 21.5)}
        r = BK.night_inputs(kq, vix, "20261223", "20261222")
        self.assertAlmostEqual(r["kq5"], 20 / 760 * 100)
        self.assertEqual((r["kq_prev"], r["vix"], r.get("why")), (765.0, 21.5, None))
        self.assertIn("VIX가 20261221까지", BK.night_inputs(kq, {"20261221": (20, 21, 19, 20.5)}, "20261223", "20261222")["why"])


if __name__ == "__main__":
    unittest.main()
