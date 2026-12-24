"""끊김 · 값 튐으로 걸린 가상 장부의 매수 금지는 시세가 멀쩡해지고 10분 뒤에 풀린다(밤 B를 막지 않게). 멈춤 파일(STOP) · 장부 오류는 그날 내내 남는다.
밤 수량을 정하는 ETF 값의 나이, 넘긴 몫의 손익. 꾸민 체결만 쓴다(키움 · 인터넷 없음, 주문 없음). 팀 8 book-parity의 초안에서 옮김.
값 튐도 풀리게 한 까닭: 지난 1년 서킷브레이커 13번은 모두 3% 아래로 다시 열렸지만(끊김으로만 걸림), 밤 B가 나오는 급락 날에는 1분 안에 3% 넘게 움직인 봉이 여럿 있다
(2026-03-04에 233740이 다섯 번). 그런 날의 틱 한 건으로 그날 밤을 통째로 막으면 백테스트가 산 밤을 장부만 놓친다."""
import unittest

from live import book as BK
from live import shadow as SH

G, K, P = "233740", "122630", "229200"
M = 10_000_000
S = SH.sec
NIGHT = {"kq5": 2.0, "kq_prev": 1000.0, "vix": 25.0}                # 지수가 −1.6%보다 더 빠지면 밤 B


class Base(unittest.TestCase):
    def book(self, day="20261223", night=NIGHT, prev=None):
        self.notes = []
        return BK.Book(None, day, M, prev_close=lambda c: (prev or {}).get(c), weight=lambda c: 1.0, night=dict(night), note=lambda kind, t, **kw: self.notes.append((kind, kw)))

    def alerts(self):
        return [kw["msg"] for kind, kw in self.notes if kind == "book_alert"]

    def eve(self, b, t="151900", gp=3500, pp=11000, idx=900.0):
        b.on_tick(G, S(t), gp, gp + 5, gp)
        b.on_tick(P, S(t), pp, pp + 5, pp)
        b.on_index("kq", S(t), idx)
        b.on_clock(S(t) + 5)

    def night_qty(self, b):
        return {k: (a["orders"].get(b.day + ":night:buy") or {}).get("qty") for k, a in b.s["acc"].items()}


class Pause(Base):
    def test_gap_pause_is_over_before_the_night(self):
        b = self.book()
        b.on_decision(False, "쉰다", S("090036"), S("090005"))
        b.stop_buys("체결 1980초 끊김 233740", S("115900"))            # 11:49에 다시 이어졌고 10분 뒤 풀린다
        self.eve(b)
        self.assertEqual(self.night_qty(b), {"gen": int(M * 0.5 // (3500 * 1.00015)), "pen": int(M * 0.5 // (11000 * 1.00015))})
        self.assertEqual(self.alerts(), [])
        self.assertIsNone(b.nobuy)

    def test_gap_pause_still_blocks_the_day_buy_inside_it(self):
        b = self.book()
        b.on_tick(G, S("090005"), 4000, 4005, 4000)
        b.on_tick(P, S("090005"), 12000, 12005, 12000)
        b.stop_buys("체결 200초 끊김 122630", S("091500"))
        b.on_decision(True, "산다", S("090600"), S("090005"))
        b.on_tick(G, S("090601"), 4000, 4005, 4000)
        self.assertEqual(b.s["acc"]["gen"]["legs"], {})
        self.assertTrue(any("체결 200초 끊김" in m for m in self.alerts()))

    def test_gap_pause_that_reaches_1519_blocks_the_night(self):
        b = self.book()
        b.on_decision(False, "쉰다", S("090036"), S("090005"))
        b.stop_buys("체결 600초 끊김 233740", S("152500"))
        self.eve(b)
        self.assertEqual(self.night_qty(b), {"gen": None, "pen": None})
        self.assertEqual(len([m for m in self.alerts() if "밤에 산다였지만 사지 않음" in m]), 2)

    def test_later_pause_wins_and_sticky_stop_stays(self):
        b = self.book()
        b.stop_buys("체결 200초 끊김", S("100000"))
        b.stop_buys("체결 300초 끊김", S("093000"))                     # 더 이른 시각은 줄이지 못한다
        self.assertEqual(b.pause[0], S("100000"))
        b.stop_buys("멈춤 파일(STOP)")                                 # 풀리는 때를 주지 않으면(STOP · 장부 오류) 그날 내내
        b.on_decision(False, "쉰다", S("100010"), S("090005"))
        self.eve(b)
        self.assertEqual(self.night_qty(b), {"gen": None, "pen": None})
        self.assertEqual(b.finish()["nobuy"], "멈춤 파일(STOP)")

    def test_a_cancelled_day_buy_names_the_pause(self):
        b = self.book()
        b.on_tick(G, S("090005"), 4000, 4005, 4000)
        b.on_tick(P, S("090005"), 12000, 12005, 12000)
        b.on_decision(True, "산다", S("090030"), S("090005"))          # 주문은 만들어졌고 다음 체결에 산다
        b.stop_buys("체결 200초 끊김 233740", S("100000"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        o = b.s["acc"]["gen"]["orders"]["20261223:day:buy"]
        self.assertEqual((o["st"], o["why"]), ("cancel", "체결 200초 끊김 233740"))


class FreshPrice(Base):
    def test_night_does_not_size_on_an_old_etf_price(self):
        b = self.book()
        b.on_decision(False, "쉰다", S("090036"), S("090005"))
        b.on_tick(G, S("100000"), 4000, 4005, 4000)                    # 일반 계좌의 종목만 10:00에서 멈췄다
        b.on_tick(P, S("151850"), 11000, 11005, 11000)
        b.on_index("kq", S("151900"), 900.0)
        b.on_clock(S("151905"))
        self.assertEqual(self.night_qty(b), {"gen": None, "pen": int(M * 0.5 // (11000 * 1.00015))})
        self.assertEqual([m for m in self.alerts() if "초 전 것" in m], ["일반: 밤에 산다였지만 사지 않음(233740 값이 19145초 전 것)"])

    def test_price_three_minutes_old_is_fine(self):
        b = self.book()
        b.on_decision(False, "쉰다", S("090036"), S("090005"))
        b.on_tick(G, S("151610"), 3500, 3505, 3500)
        b.on_tick(P, S("151610"), 11000, 11005, 11000)
        b.on_index("kq", S("151900"), 900.0)
        b.on_clock(S("151905"))
        self.assertTrue(all(self.night_qty(b).values()))


class KeptWon(Base):
    def test_trade_profits_add_up_to_the_account_change(self):
        """낮에 산 것의 일부를 밤으로 넘긴 날 + 다음 날 시가에 팖: 거래 기록의 손익 합 = 계좌의 변화(반올림 1원씩만)."""
        b = self.book()
        b.on_tick(G, S("090005"), 4000, 4005, 4000)
        b.on_tick(P, S("090005"), 12000, 12005, 12000)
        b.on_decision(True, "산다", S("090030"), S("090005"))
        b.on_tick(G, S("090031"), 4000, 4005, 4000)
        b.on_tick(P, S("090031"), 12000, 12005, 12000)
        self.eve(b)                                                    # 15:19에 3,500 · 11,000원, 지수 −10% → 밤 B, 낮 몫에서 넘긴다
        b.on_clock(S("152000"))
        b.on_close(G, S("153010"), 3500)
        b.on_close(P, S("153010"), 11000)
        self.assertTrue(b.s["acc"]["gen"]["trades"][-1].get("kept"))
        st = b.s
        b2 = BK.Book(None, "20261224", M, prev_close=lambda c: {G: 3500, P: 11000}[c], weight=lambda c: 1.0, night=dict(NIGHT))
        b2.s = st                                                      # 파일 없이 상태를 넘긴다
        b2.day = "20261224"
        b2._roll(lambda c: {G: 3500, P: 11000}[c])
        b2.on_clock(S("085000"))
        b2.on_open(G, S("090005"), 3700, True)
        b2.on_open(P, S("090005"), 11300, True)
        for k, a in b2.s["acc"].items():
            self.assertEqual(a["legs"], {})
            self.assertLessEqual(abs(sum(t["won"] for t in a["trades"]) - (b2._eq(a) - M)), len(a["trades"]), k)


class _Log:
    def __init__(self):
        self.rows = []

    def w(self, t, kind, **k):
        self.rows.append((t, kind, k))


class _Dec:
    latency, mode, ready = 2, "stored", {}

    def decide(self, day, opens, idx=None):
        return {"day": day, "go": False, "reason": "시험(쉰다)", "source": "test"}


class Wiring(unittest.TestCase):
    """그림자 매매(ShadowDay)가 장부에 넘기는 것: 끊김 · 값 튐은 풀리는 금지로(그림자 매매 자신의 가상 매수 금지는 그날 내내 그대로)."""

    def run_day(self, halt=("111600", "114900"), spike=None):
        log = _Log()
        d = SH.ShadowDay("20261215", [(G, 1.0), (P, 0.7)], [], _Dec(), SH.Guard({}), log)      # live=False: 체결 시각이 시계다
        d.book = BK.Book(None, "20261215", M, weight=lambda c: 1.0, night=dict(NIGHT), note=lambda kind, t, **kw: log.w(t, kind, **kw))
        px = {G: 4000.0, K: 50000.0, P: 12000.0}
        t = S("090005")
        while t <= S("151930"):
            if not (halt and S(halt[0]) < t < S(halt[1])):
                for c in (K, G, P):
                    p = px[c] * (1.05 if spike and c == G and t == S(spike) else 1.0)
                    d.feed(SH.Tick(c, t, p, 10, p + 5, p - 5))
            if t >= S("151830"):
                d.feed(("index", "kq", t + 1, 900.0, 990.0, 1000.0))
            t += 30
        return d

    def test_half_hour_halt_does_not_cost_the_night(self):
        d = self.run_day()
        b = d.book
        self.assertTrue(d.g.halted)                                    # 그림자 매매의 새 가상 매수 금지는 그대로
        self.assertIsNone(b.nobuy)
        self.assertEqual(b.pause[0], S("114905") + SH.GUARD_DEFAULT["data_cool_sec"])     # 다시 이어진 첫 체결(11:49:05)에서 10분
        self.assertTrue(b.s["night"]["go"])
        self.assertEqual({k: a["orders"]["20261215:night:buy"]["qty"] for k, a in b.s["acc"].items()}, {"gen": int(M * 0.5 // (4000 * 1.00015)), "pen": int(M * 0.5 // (12000 * 1.00015))})

    def test_price_jump_pauses_ten_minutes_and_does_not_cost_the_night(self):
        d = self.run_day(halt=None, spike="100005")
        b = d.book
        self.assertTrue(d.g.halted)                                    # 그림자 매매의 새 가상 매수 금지는 그날 내내
        self.assertIsNone(b.nobuy)
        self.assertEqual(b.pause, (S("100005") + SH.GUARD_DEFAULT["data_cool_sec"], "값 튐 233740 10:00:05"))
        self.assertEqual({k: a["orders"]["20261215:night:buy"]["qty"] for k, a in b.s["acc"].items()}, {"gen": int(M * 0.5 // (4000 * 1.00015)), "pen": int(M * 0.5 // (12000 * 1.00015))})

    def test_price_jump_just_before_the_night_blocks_it(self):
        b = self.run_day(halt=None, spike="151305").book               # 15:13:05에 튐 → 15:23:05까지 금지 → 15:19의 밤 매수는 하지 않는다
        self.assertEqual([a["orders"].get("20261215:night:buy") for a in b.s["acc"].values()], [None, None])


if __name__ == "__main__":
    unittest.main()
