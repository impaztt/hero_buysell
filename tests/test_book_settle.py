"""가상 계좌 장부(live/book.py, 주문 없음): 종가 단일가의 체결을 받지 못한 날을 다음 날 아침 일봉 종가로 맞추기(팀 8 chaos C3)와
'판정 못 함'을 새 판정으로 바꾸기(chaos D6). 값은 손으로 셈한 것과 원 단위로 맞댄다."""
import json
import os
import tempfile
import unittest

from live import book as BK

G, P = "233740", "229200"
M = 10_000_000
D1, D2 = "20261215", "20261216"


def S(hms):
    return int(hms[:2]) * 3600 + int(hms[2:4]) * 60 + int(hms[4:6])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "book.json")
        self.notes = []

    def book(self, day=D1, prev=None, night=None):
        return BK.Book(self.path, day, M, prev_close=lambda c: (prev or {}).get(c), weight=lambda c: 1.0, night=night,
                       note=lambda kind, t, **kw: self.notes.append((kind, kw)))

    def alerts(self):
        return [kw["msg"] for kind, kw in self.notes if kind == "book_alert"]

    def buy(self, b, gp=4000, pp=12000):
        b.on_tick(G, S("090010"), gp, gp + 5, gp)
        b.on_tick(P, S("090010"), pp, pp + 5, pp)
        b.on_decision(True, "시험", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), gp, gp + 5, gp)
        b.on_tick(P, S("090031"), pp, pp + 5, pp)

    def lose_the_close(self, b, made="152000"):
        """종가 주문은 made에 만들어졌는데 15:39까지 종가 단일가 체결이 오지 않는다."""
        b.on_clock(S(made))
        b.on_clock(S("153905"))
        return b.finish()["acc"]


class Settle(Base):
    def test_missed_close_is_settled_at_the_daily_close_next_morning(self):
        b = self.book()
        self.buy(b)
        q = b.s["acc"]["gen"]["legs"]["day"]["qty"]                      # 2,496주 @ 4,005
        cash0 = b.s["acc"]["gen"]["cash"]
        out = self.lose_the_close(b)
        self.assertEqual(out["gen"]["legs"]["day"]["qty"], q)            # 그날 끝에는 들고 있는 것으로 남는다
        self.assertTrue(any("내일 아침 일봉 종가로 맞춘다" in m for m in self.alerts()))
        self.notes.clear()
        b2 = self.book(D2, prev={G: (4100.0, D1), P: (12100.0, D1)})    # 다음 날 아침: 어제의 일봉 종가가 있다
        a = b2.s["acc"]["gen"]
        self.assertEqual(a["legs"], {})
        self.assertAlmostEqual(a["cash"], cash0 + q * 4100 * (1 - BK.FEE), places=6)
        t = a["trades"][-1]
        self.assertEqual((t["leg"], t["in"], t["out"], t["sell"], t["qty"]), ("day", D1, D1, 4100.0, q))   # 낮 거래로 적힌다(밤새 든 것이 아니다)
        self.assertEqual(t["won"], round(q * (4100 * (1 - BK.FEE) - 4005 * (1 + BK.FEE))))
        self.assertEqual(a["eq"][-1][:2], [D1, round(a["cash"])])        # 어제의 끝 돈도 종가로 다시 적는다
        self.assertEqual(a["eq0"], a["cash"])                            # 오늘 아침 돈 = 다 판 뒤의 현금
        self.assertTrue(any("일봉 종가 4100원으로 맞춤" in m for m in self.alerts()))
        b2.on_clock(S("085500"))
        self.assertEqual([o for o in a["orders"].values()], [])          # 오늘 아침에 팔 것이 없다
        self.assertEqual(b2.s["acc"]["pen"]["legs"], {})

    def test_without_yesterdays_daily_it_sells_at_the_open_as_before(self):
        b = self.book()
        self.buy(b)
        q = b.s["acc"]["gen"]["legs"]["day"]["qty"]
        self.lose_the_close(b)
        self.notes.clear()
        b2 = self.book(D2, prev={G: (3990.0, "20261214"), P: (11990.0, "20261214")})   # 로컬 일봉이 하루 옛것
        a = b2.s["acc"]["gen"]
        self.assertEqual(a["legs"]["day"]["qty"], q)
        self.assertTrue(any("어제의 일봉이 없어 맞추지 못함" in m for m in self.alerts()))
        b2.on_clock(S("085500"))
        b2.on_open(G, S("090003"), 4150)
        self.assertEqual(a["legs"], {})
        self.assertEqual((a["trades"][-1]["in"], a["trades"][-1]["out"], a["trades"][-1]["sell"]), (D1, D2, 4150))

    def test_order_made_after_the_auction_is_not_settled(self):
        b = self.book()
        self.buy(b)
        q = b.s["acc"]["gen"]["legs"]["day"]["qty"]
        self.lose_the_close(b, made="153500")                            # 잠들었다가 15:35에 깨어 만든 종가 주문: 실제였어도 나가지 못했다
        o = b.s["acc"]["gen"]["orders"]["%s:day:sell" % D1]
        self.assertEqual((o["st"], o.get("insess")), ("fail", None))
        b2 = self.book(D2, prev={G: (4100.0, D1), P: (12100.0, D1)})
        self.assertEqual(b2.s["acc"]["gen"]["legs"]["day"]["qty"], q)    # 그대로 들고 넘어와 오늘 시가에 판다
        b2.on_clock(S("085500"))
        self.assertEqual(b2.s["acc"]["gen"]["orders"]["%s:carry:sell" % D2]["how"], "open")

    def test_night_overlap_keeps_the_night_share_and_buys_the_rest_at_the_close(self):
        night = {"kq5": 2.0, "kq_prev": 760.0, "vix": 25.0}
        b = self.book(night=night)
        self.buy(b, gp=4000, pp=12000)
        b.on_tick(G, S("151900"), 3800, 3805, 3800)
        b.on_tick(P, S("151900"), 11700, 11705, 11700)
        b.on_index("kq", S("151905"), 740.0)                             # −2.6% < −1.6% · VIX 25 → 밤 B
        b.on_clock(S("151910"))
        self.assertTrue(b.s["night"]["go"])
        keep = {k: b.s["acc"][k].get("keep_q") for k in ("gen", "pen")}
        self.assertTrue(keep["gen"] > 0 and keep["pen"] > 0)
        have = {k: b.s["acc"][k]["legs"]["day"]["qty"] for k in ("gen", "pen")}
        self.lose_the_close(b)
        b2 = self.book(D2, prev={G: (3790.0, D1), P: (11690.0, D1)})
        for k, px in (("gen", 3790.0), ("pen", 11690.0)):
            a = b2.s["acc"][k]
            self.assertEqual(set(a["legs"]), {"night"})                  # 낮 몫은 팔리고 밤 몫만 남는다
            n = a["legs"]["night"]
            self.assertEqual((n["buy"], n["day"]), (px, D1))
            self.assertGreaterEqual(n["qty"], keep[k])
            self.assertLess(n["qty"], have[k] + 1 if k == "gen" else 10 ** 9)
            t = [x for x in a["trades"] if x["out"] == D1][-1]
            self.assertEqual((t["leg"], t["sell"], t.get("kept")), ("day", px, keep[k]))
        b2.on_clock(S("085500"))                                         # 오늘 아침: 밤 몫을 시가 단일가에 판다
        b2.on_open(G, S("090003"), 3900)
        self.assertEqual(b2.s["acc"]["gen"]["legs"], {})
        self.assertEqual(b2.s["acc"]["gen"]["trades"][-1]["leg"], "night")

    def test_settling_twice_gives_the_same_book(self):
        b = self.book()
        self.buy(b)
        self.lose_the_close(b)
        prev = {G: (4100.0, D1), P: (12100.0, D1)}
        s1 = json.dumps(self.book(D2, prev=prev).s, sort_keys=True)
        s2 = json.dumps(self.book(D2, prev=prev).s, sort_keys=True)      # 같은 날 다시 켬: 이미 넘긴 장부
        self.assertEqual(s1, s2)

    def test_crash_in_the_middle_of_settling_is_finished_on_the_next_start(self):
        b = self.book()
        self.buy(b)
        self.lose_the_close(b)
        prev = {G: (4100.0, D1), P: (12100.0, D1)}
        want = json.dumps(self.book(D2, prev=prev).s["acc"], sort_keys=True)
        os.remove(self.path)
        b = self.book()                                                  # 같은 하루를 다시 만든다
        self.buy(b)
        self.lose_the_close(b)
        real, n = BK.Book.save, [0]

        def dying(me):
            real(me)
            n[0] += 1
            if n[0] == 1:
                raise KeyboardInterrupt                                  # 일반 계좌를 맞추고 저장한 직후에 죽는다
        BK.Book.save = dying
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.book(D2, prev=prev)
        finally:
            BK.Book.save = real
        got = json.dumps(self.book(D2, prev=prev).s["acc"], sort_keys=True)
        self.assertEqual(got, want)

    def test_old_book_file_without_the_mark_is_left_alone(self):
        b = self.book()
        self.buy(b)
        q = b.s["acc"]["gen"]["legs"]["day"]["qty"]
        self.lose_the_close(b)
        for a in b.s["acc"].values():                                    # 이 고침 앞의 프로그램이 쓴 파일: 표시가 없다
            for o in a["orders"].values():
                o.pop("insess", None)
        b.save()
        b2 = self.book(D2, prev={G: (4100.0, D1), P: (12100.0, D1)})
        self.assertEqual(b2.s["acc"]["gen"]["legs"]["day"]["qty"], q)


class Redecide(Base):
    def test_failed_decision_is_replaced_by_a_real_one(self):
        b = self.book()
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_tick(P, S("090010"), 12000, 12005, 12000)
        b.on_decision(False, "판정 못 함 → 쉰다(판정 서버: None)", S("090210"), S("090005"), True)
        self.assertTrue(b.s["decision"]["failed"])
        b2 = self.book()                                                 # 사람이 고쳐서 9:04에 다시 켬
        b2.on_tick(G, S("090400"), 4010, 4015, 4010)
        b2.on_tick(P, S("090400"), 12010, 12015, 12010)
        b2.on_decision(True, "오를 가능성 0.61 ≥ 0.58", S("090401"), S("090005"))
        b2.on_tick(G, S("090402"), 4010, 4015, 4010)
        self.assertEqual((b2.s["decision"]["go"], b2.s["decision"].get("failed")), (True, None))
        self.assertEqual(b2.s["acc"]["gen"]["legs"]["day"]["buy"], 4015)
        self.assertTrue(any("새 판정(산다)으로 바꿈" in m for m in self.alerts()))

    def test_too_late_replacement_does_not_buy(self):
        b = self.book()
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_decision(False, "판정 못 함 → 쉰다", S("090210"), S("090005"), True)
        b.on_decision(True, "늦은 판정", S("091500"), S("090005"))         # 시가 뒤 10분이 지났다
        self.assertEqual(b.s["acc"]["gen"]["legs"], {})
        self.assertTrue(any("사지 않음" in m for m in self.alerts()))

    def test_a_real_decision_is_never_replaced(self):
        b = self.book()
        b.on_tick(G, S("090010"), 4000, 4005, 4000)
        b.on_decision(False, "오를 가능성 0.40 < 0.58", S("090020"), S("090005"))
        b.on_decision(True, "다시 물었더니 산다", S("090100"), S("090005"))
        b.on_decision(True, "판정 못 함", S("090110"), S("090005"), True)
        self.assertEqual((b.s["decision"]["go"], b.s["decision"]["reason"]), (False, "오를 가능성 0.40 < 0.58"))
        self.assertEqual(b.s["acc"]["gen"]["legs"], {})

    def test_failed_is_not_replaced_by_another_failed(self):
        b = self.book()
        b.on_decision(False, "판정 못 함 → 쉰다(지수 시가를 받지 못함)", S("090210"), S("090005"), True)
        b.on_decision(False, "판정 못 함 → 쉰다(판정 서버: None)", S("090400"), S("090005"), True)
        self.assertIn("지수 시가", b.s["decision"]["reason"])
        self.assertEqual(self.alerts(), [])


if __name__ == "__main__":
    unittest.main()
