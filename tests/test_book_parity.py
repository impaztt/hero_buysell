"""장부(live/book.py)의 돈 셈이 '비율로 짠 장부 방식'(sim/book_parity.model)과 같은지 — 꾸민 날들로(자료 파일 없이, 주문 없음).
sim/book_parity.py는 이 model의 스위치를 돌려 백테스트(t5_final.daily)와 끝자리까지 같음을 지난 날 전부로 확인한다.
그래서 이 시험이 깨지면 장부의 넣는 돈 · 겹친 날 · 수수료 · 30% 몫 가운데 무엇인가가 백테스트와 달라진 것이다."""
import random
import unittest

from live import book as BK
from sim import book_parity as BP

G, P = "233740", "229200"
NIGHT = {"kq5": 2.0, "kq_prev": 1000.0, "vix": 25.0}                # 지수가 −1.6%보다 더 빠지면 밤 B


def make_days(n=80, seed=11):
    """날마다 두 종목의 (시, 고, 저, 종) · 9시 1분 값 · 넣는 돈의 비율, 낮에 사는가 · 밤 B인가. 겹친 날 · 이어진 밤 · 밤 다음 날의 낮이 모두 나오게 섞는다."""
    rnd = random.Random(seed)
    days = ["2027%02d%02d" % (1 + i // 28, 1 + i % 28) for i in range(n)]
    last = {G: 5000.0, P: 12000.0}
    B, U = {G: {}, P: {}}, {"gen": {}, "pen": {}}
    for d in days:
        go, nb = rnd.random() < 0.45, rnd.random() < 0.35 and d != days[-1]      # 마지막 날에는 밤에 사지 않는다(끝에 들고 있는 것이 없게)
        for k, c in (("gen", G), ("pen", P)):
            o = last[c] * (1 + rnd.uniform(-0.03, 0.03))
            cl = o * (1 + rnd.uniform(-0.05, 0.05))
            lo = min(o, cl) * (1 - rnd.uniform(0, 0.01))
            B[c][d] = (o, max(o, cl), lo, cl)
            U[k][d] = {"go": go, "nb": nb, "vw": rnd.choice([1.0, 1.0, rnd.uniform(0.25, 0.95)]), "px": o * (1 + rnd.uniform(0, 0.003))}
            last[c] = cl
    return days, B, U


def run(days, B, U, cap):
    path = "mem:test%d" % cap
    BP.MemBook.STORE.pop(path, None)
    out, info, alerts = {"gen": [], "pen": []}, {"kept": 0, "nights": 0, "after_night_buy": 0}, []
    prev = {}
    for i, d in enumerate(days):
        w = {G: U["gen"][d]["vw"], P: U["pen"][d]["vw"]}
        bk = BP.MemBook(path, d, cap, prev_close=lambda c: prev.get(c), weight=lambda c: w[c], night=NIGHT, note=lambda kind, t, **kw: alerts.append(kw.get("msg")) if kind == "book_alert" else None)
        eq0 = {k: bk.s["acc"][k]["eq0"] for k in out}
        held = bool(bk.s["acc"]["gen"]["legs"])
        q = {c: (B[c][d][0], B[c][d][2], B[c][d][3], U[k][d]["px"]) for k, c in (("gen", G), ("pen", P))}
        BP.feed_day(bk, q, U["gen"][d]["go"], 980.0 if U["gen"][d]["nb"] else 995.0, low=False)
        bk.keep()
        for k in out:
            out[k].append((bk._eq(bk.s["acc"][k]) / eq0[k] - 1) * 100)
        sell = bk.s["acc"]["gen"]["orders"].get(d + ":day:sell") or {}
        info["kept"] += bool(sell.get("keep"))
        info["nights"] += "night" in bk.s["acc"]["gen"]["legs"]
        info["after_night_buy"] += held and U["gen"][d]["go"]
        prev = {c: B[c][d][3] for c in B}
    return out, info, alerts, bk


class Parity(unittest.TestCase):
    def test_book_is_the_fraction_model(self):
        days, B, U = make_days()
        out, info, alerts, bk = run(days, B, U, BP.HUGE)
        self.assertGreater(info["kept"], 3)                           # 겹친 날(낮 몫을 밤으로 넘김)
        self.assertGreater(info["nights"], 10)
        self.assertGreater(info["after_night_buy"], 3)                # 밤에 산 것을 시가에 판 날에 다시 낮 매수
        for k, c in (("gen", G), ("pen", P)):
            m = BP.model(k, days, U[k], B[c], {}, "")
            worst = max(abs(m[d] - x) for d, x in zip(days, out[k]))
            self.assertLess(worst, 1e-6, "%s: 장부가 비율 계산과 %.2e%%p 다름" % (k, worst))
        self.assertEqual(alerts, [])

    def test_whole_shares_only_leave_money_idle(self):
        """1,000만 원: 주 단위 때문에 날마다 어긋나는 크기는 한 주 값 ÷ 계좌를 넘지 않는다(넣지 못한 돈 × 그날 등락)."""
        days, B, U = make_days(seed=5)
        big, _, _, _ = run(days, B, U, BP.HUGE)
        small, _, alerts, bk = run(days, B, U, 10_000_000)
        for k in big:
            self.assertLess(max(abs(x - y) for x, y in zip(big[k], small[k])), 0.02)
        self.assertEqual(alerts, [])
        for k in big:                                                 # 거래 기록의 손익 합 = 계좌 변화(넘긴 몫의 수수료 몫만큼만 어긋난다)
            a = bk.s["acc"][k]
            open_pl = sum(g["qty"] * (g["mark"] - g["buy"]) for g in a["legs"].values())
            self.assertLess(abs(sum(t["won"] for t in a["trades"]) + open_pl - (bk._eq(a) - 10_000_000)), 10_000_000 * 0.0005)

    def test_switches_change_only_what_they_say(self):
        days, B, U = make_days(seed=3)
        cd = {d: (0.00005, 0.00005) for d in days}
        base = BP.model("pen", days, U["pen"], B[P], cd, "")
        self.assertEqual(BP.model("gen", days, U["gen"], B[G], cd, "C"), BP.model("gen", days, U["gen"], B[G], cd, ""))   # 일반 계좌에는 30% 몫이 없다
        self.assertGreater(BP.comp(BP.model("pen", days, U["pen"], B[P], cd, "C").values()), BP.comp(base.values()))     # CD 이자를 넣으면 늘어난다
        self.assertLess(BP.comp(BP.model("pen", days, U["pen"], B[P], cd, "S").values()), BP.comp(base.values()))        # 밤 매수 값에 비용을 물리면 줄어든다
        self.assertLess(BP.comp(BP.model("pen", days, U["pen"], B[P], cd, "R").values()), BP.comp(base.values()))        # 겹친 날 팔고 다시 사면 줄어든다
        t = BP.model("pen", days, U["pen"], B[P], cd, "T")                                                               # 때만 바꾸면 날마다는 달라도 합은 같다
        self.assertAlmostEqual(BP.comp(t.values()), BP.comp(base.values()), places=6)
        self.assertGreater(max(abs(t[d] - base[d]) for d in days), 1e-4)


if __name__ == "__main__":
    unittest.main()
