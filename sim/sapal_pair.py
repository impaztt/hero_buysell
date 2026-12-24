#!/usr/bin/env python3
"""사팔사팔 + 인버스 시험대(§4-53): 레버리지(L)와 같은 지수의 인버스(I)를 같은 1분봉 시각으로 함께 보고,
오를 쪽 · 내릴 쪽 · 둘 다 · 안 함을 고르는 전략을 잰다. 체결은 sim/sapal_min.py와 같다(보수적).

  python -m sim.sapal_pair <전략.py> [--params '{...}'] [--pair kq|ks|kq1] [--from 20251201] [--to 20261231] [--split]

짝(PAIRS): kq = 233740 KODEX 코스닥150레버리지(2배) + 251340 KODEX 코스닥150선물인버스(−1배)
           kq1 = 229200 KODEX 코스닥150(1배) + 251340
           ks = 122630 KODEX 레버리지(2배) + 114800 KODEX 인버스(−1배)
  · 산다: 그 분 종가 + 1칸, 지정가 매도: 다음 분부터 고가 ≥ 매도가 + 1칸이면 매도가에, 시장가 · 장 끝: 그 분 종가 − 1칸. 수수료 각 0.015%.
  · 묶음 1 = 계좌의 1%(그 종목 값으로). 두 종목을 합쳐 100묶음까지. 하루 손익 = 계좌 대비 %(복리 아님).
  · 두 종목 모두 그날 1분봉이 300개 넘게 있는 날만, 두 종목에 다 있는 분만 쓴다.
  · 인버스는 한 칸이 크다(251340 약 2,600원에 5원 = 0.19%, 1배). 같은 노출당 비용이 233740(0.11%, 2배)의 약 3.5배다.
전략 파일: PARAMS, make(params) → 객체: start(ctx) 하루 시작, on_bar(ctx) 1분봉이 끝날 때마다.
  ctx.d(날), ctx.L / ctx.I(종목 번호), ctx.m(분 번호), ctx.hm(지금 분 'HHMM'), ctx.bar(c), ctx.closes(c, n), ctx.bars_so_far(c),
  ctx.tick[c], ctx.lots(c=None), ctx.buy(c, size) → 묶음 id, ctx.limit_sell(lid, p), ctx.sell(lid), ctx.past(c, n), ctx.pup(키)
  ctx.pup(): 그날의 오를 가능성 값(kq · kq1은 pup_233740.json, ks는 pup_122630.json. 9시 시가 뒤에 정해지므로 m ≥ 1부터 쓴다).
"""
import argparse
import json
import os
import statistics as st

from sim import sapal_min as SM

PAIRS = {"kq": ("233740", "251340"), "kq1": ("229200", "251340"), "ks": ("122630", "114800")}
PUPF = {"kq": "pup_233740.json", "kq1": "pup_233740.json", "ks": "pup_122630.json"}
FEE = SM.FEE
MAX_LOTS = 100
_PUP = {}


def pup_file(pair):
    k = PUPF[pair]
    if k not in _PUP:
        p = os.path.join(SM.DATA, k)
        _PUP[k] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _PUP[k]


def aligned(pair, d):
    L, I = PAIRS[pair]
    A, B = SM.load_code(L).get(d), SM.load_code(I).get(d)
    if not A or not B:
        return None
    hb = {b[0]: b for b in B}
    a2 = [b for b in A if b[0] in hb]
    return {L: a2, I: [hb[b[0]] for b in a2]}


class Ctx:
    def __init__(self, pair, d, bars):
        self.pair, self.d, self.B = pair, d, bars
        self.L, self.I = PAIRS[pair]
        self.tick = {c: SM.tick(v[0][1]) for c, v in bars.items()}
        self.m, self.state = 0, {}
        self._lots, self._nid, self.pnl, self.trades, self._used = {}, 0, 0.0, [], 0.0

    @property
    def hm(self):
        return self.B[self.L][self.m][0]

    def bar(self, c):
        return self.B[c][self.m]

    def bars_so_far(self, c):
        return self.B[c][:self.m + 1]

    def closes(self, c, n):
        a = max(0, self.m + 1 - n)
        return [b[4] for b in self.B[c][a:self.m + 1]]

    def past(self, c, n):
        D = SM.load_code(c)
        ds = [x for x in sorted(D) if x < self.d]
        return [(x, D[x]) for x in ds[-n:]]

    def pup(self):
        return pup_file(self.pair).get(self.d) or {}

    def lots(self, c=None):
        return [{"id": k, "code": v[0], "buy": v[1], "m": v[2], "size": v[3], "limit": v[4]} for k, v in self._lots.items() if c is None or v[0] == c]

    def used(self):
        return self._used

    def buy(self, c, size=1.0):
        if size <= 0 or self._used + size > MAX_LOTS + 1e-9:
            return None
        b = self.B[c][self.m][4] + self.tick[c]
        self._nid += 1
        self._lots[self._nid] = [c, b, self.m, size, None]
        self._used += size
        return self._nid

    def limit_sell(self, lid, p):
        if lid in self._lots:
            self._lots[lid][4] = p

    def _close(self, lid, s, why):
        c, b, m0, size, _ = self._lots.pop(lid)
        self._used -= size
        r = (s - b - (b + s) * FEE) / b * size / MAX_LOTS * 100
        self.pnl += r
        self.trades.append((c, m0, b, self.m, s, size, why, r))

    def sell(self, lid):
        if lid in self._lots and self._lots[lid][2] < self.m:
            c = self._lots[lid][0]
            self._close(lid, self.B[c][self.m][4] - self.tick[c], "market")


def run_day(strat, pair, d, bars):
    C = Ctx(pair, d, bars)
    strat.start(C)
    n = len(bars[C.L])
    for m in range(n):
        C.m = m
        for lid, v in list(C._lots.items()):
            c = v[0]
            if v[4] is not None and v[2] < m and bars[c][m][2] >= v[4] + C.tick[c]:
                C._close(lid, v[4], "limit")
        strat.on_bar(C)
    C.m = n - 1
    for lid in list(C._lots):
        c = C._lots[lid][0]
        C._close(lid, bars[c][-1][4] - C.tick[c], "eod")
    return C.pnl, C.trades


def days(pair, a="20251201", b="99999999"):
    L, I = PAIRS[pair]
    lock = os.environ.get("SAPAL_MIN_LOCK")
    if lock:
        b = min(b, lock)
    return [d for d in sorted(set(SM.load_code(L)) & set(SM.load_code(I))) if a <= d <= b]


def evaluate(make, pair="kq", a="20251201", b="99999999"):
    out = []
    for d in days(pair, a, b):
        bars = aligned(pair, d)
        if bars and len(bars[PAIRS[pair][0]]) > 300:
            pnl, tr = run_day(make(), pair, d, bars)
            out.append((d, pnl, tr))
    return out


SPLITS = (("찾는 기간 25-12 ~ 26-06", "20251201", "20260630"), ("검증 26-07 ~ 09", "20260701", "20260930"), ("마지막 26-10 ~", "20261001", "99999999"))


def profile(rows):
    v = [r[1] for r in rows]
    tr = [t for r in rows for t in r[2]]
    s = {"days": len(v), "sum": sum(v), "worst": min(v) if v else 0, "best": max(v) if v else 0,
         "neg": sum(x < -1e-9 for x in v), "pos": sum(x > 1e-9 for x in v), "zero": sum(1 for r in rows if not r[2]), "trades": len(tr),
         "win": sum(t[7] > 0 for t in tr) / len(tr) * 100 if tr else 0,
         "t": (st.mean(v) / (st.pstdev(v) / len(v) ** 0.5)) if len(v) > 2 and st.pstdev(v) > 0 else 0}
    for side in ("L", "I"):
        s[side] = 0.0
    return s


def by_side(rows, pair):
    L, I = PAIRS[pair]
    o = {L: [0.0, 0], I: [0.0, 0]}
    for r in rows:
        for t in r[2]:
            o[t[0]][0] += t[7]
            o[t[0]][1] += 1
    return o


def fmt(p):
    return "%3d일 합 %+7.2f%% · 이익 %d · 손실 %d · 안 함 %d · 최악 %+.2f · 최고 %+.2f · t %+.1f · 매매 %d 이김 %.0f%%" % (
        p["days"], p["sum"], p["pos"], p["neg"], p["zero"], p["worst"], p["best"], p["t"], p["trades"], p["win"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("strategy")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--pair", default="kq")
    ap.add_argument("--from", dest="a", default="20251201")
    ap.add_argument("--to", dest="b", default="99999999")
    ap.add_argument("--split", action="store_true", help="찾는 기간 · 검증 · 마지막으로 나눠 보인다")
    a = ap.parse_args()
    m = SM.load_strategy(a.strategy)
    prm = dict(getattr(m, "PARAMS", {}), **json.loads(a.params))
    rows = evaluate(lambda: m.make(prm), a.pair, a.a, a.b)
    print("%s · %s · %s %s" % (a.strategy, json.dumps(prm, ensure_ascii=False), a.pair, "+".join(PAIRS[a.pair])))
    print("  전체   " + fmt(profile(rows)))
    if a.split:
        for name, x, y in SPLITS:
            print("  %-18s %s" % (name, fmt(profile([r for r in rows if x <= r[0] <= y]))))
    bs = by_side(rows, a.pair)
    print("  종목별 손익: " + " · ".join("%s %+.2f%% (%d번)" % (c, v[0], v[1]) for c, v in bs.items()))


if __name__ == "__main__":
    main()
