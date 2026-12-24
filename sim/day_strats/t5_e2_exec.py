"""e2 후보: 방향을 맞히지 않고 사고파는 값만 아끼는 '집행 묶음'. 산 날 · 크기 · 밤 층은 지금 추천 그대로 두고 두 가지만 바꾼다.

① 싼 쪽(sib)   산 날 9시 1분에 KODEX 코스닥150레버리지(233740)와 TIGER 코스닥150 레버리지(233160) 가운데 어제보다 상대적으로 싼 쪽을 산다.
               r = (233160 ÷ 233740)의 9:00 봉 종가 비율. 어제 마지막 30분(14:50 ~ 15:19) 1분봉 종가 비율의 가운데 값보다 낮으면 233160, 아니면 233740.
               사는 값은 그다음 봉의 시가 + 한 칸(판정한 값으로 사지 않아 호가 튐의 착시가 없다). 233160은 간격이 넓어 0.25칸을 더 낸다. 그 ETF의 종가 단일가에 판다.
② 이어 들기(carry)  밤 층 B를 든 채 맞은 아침: 시가 단일가에 팔지 않고 판정을 기다린다. 산 날이면 겹치는 몫은 그대로 든다(팔고 다시 사는 비용 = 0.027 × 하루 폭 + 반 칸 + 수수료 0.03%를 아낌).
               안 산 날이면 판정 직후(09:00:32쯤) 시장가에 판다(시가 단일가보다 반 칸 비쌈으로 잡음).
퇴직연금(acc="pen")은 같은 방법을 229200 · 232080(70%)에 쓴다. 퇴직연금 기준선 'pen'에는 밤 층이 없어 ②는 'pen_BU'의 밤 B에만 해당한다(여기서는 계산하지 않는다).

자료: ①은 1분봉이 있는 2025-12-01 뒤만 잴 수 있다(그 앞 날은 더하는 값 0). ②는 일봉으로 2022년부터. T5_ROLE=explore면 1분봉 2026-09-30까지, ②는 2025-06-30까지만 더한다.
처음 보는 기간의 확인: ②는 2025-07 뒤. ①은 1시간봉 2023-12 ~ 2025-05(python3 sim/day_strats/t5_e2_exec.py --hour, T5_ROLE=verify): 같은 판정을 10 ~ 14시에 했을 때도 싼 쪽이 이기는지.

  python3 sim/day_strats/t5_e2_exec.py                       지금 추천에 더한 결과, 부분마다, 비용 두 배, 이웃 값, 무작위로 고르기
  T5_ROLE=verify python3 sim/day_strats/t5_e2_exec.py        전 기간
  daily(acc="gen", parts=("sib", "carry"), costx=1) → {날: 계좌 손익 %}(지금 추천 + 아낀 값), extra(...) → {날: 아낀 % 만}
"""
import csv
import json
import math
import os
import random
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import newseat as NS, rethink as RT, t5lib as T  # noqa: E402

ALL = T.ROLE == "verify"
MIN_END, DAY_END = ("99999999", "99999999") if ALL else ("20260930", "20250630")
PAIR = {"gen": ("233740", "233160", 1.0), "pen": ("229200", "232080", 0.7)}
_C = {}


def cached(k, f):
    if k not in _C:
        _C[k] = f()
    return _C[k]


def mins(c):
    def f():
        o = {}
        with open(os.path.join(T.DATA, "kiwoom_min_%s.csv" % c), encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["tm"][:8] <= MIN_END:
                    o.setdefault(r["tm"][:8], []).append((int(r["tm"][8:12]),) + tuple(float(r[k]) for k in "ohlc"))
        return o
    return cached(("m", c), f)


def raw(c, end):
    return cached(("d", c, end), lambda: {r["date"]: tuple(float(r[k]) for k in ("open", "high", "low", "close")) for r in T._rows(T.NEW, "etfday", c + ".csv") if r["date"] <= end and float(r["open"]) > 0})


PUP = json.load(open(os.path.join(T.DATA, "pup_233740.json"), encoding="utf-8"))
PLAN = RT.load_plan()
go = lambda d: d in PUP and RT.go_b(PUP[d], PLAN.get(d[:4]))


def weights(c, days, end):
    return dict(zip(days, RT.vol_weights(days, raw(c, end))))


def cont(B):
    """연속 매매 봉만(늦게 여는 날은 16:20 앞까지)."""
    return [b for b in B if b[0] < (1620 if B[0][0] == 1000 else 1520)]


def last(B):
    x = [b for b in B if b[0] in (1530, 1531, 1532, 1630)]
    if x:
        return x[0][4]
    p = cont(B)[-1][4]
    return p - T.tick(p)


def sib_table(a, b, k=0, nref=1, wide=0.25, costx=1):
    """날마다 (날, b를 산 수익 − a를 산 수익 %, 벌어짐 %). k: 판정하는 봉, nref: 기준 비율을 낼 앞 날 수, wide: b가 더 내는 칸."""
    A, B = mins(a), mins(b)
    ds, o = sorted(set(A) & set(B)), []
    R = {}
    for d in ds:
        x, y = {r[0]: r[4] for r in cont(A[d])[-30:]}, {r[0]: r[4] for r in cont(B[d])[-30:]}
        R[d] = [y[t] / x[t] for t in x if t in y]
    for i in range(1, len(ds)):
        d = ds[i]
        X, Y = {r[0]: r for r in cont(A[d])}, {r[0]: r for r in cont(B[d])}
        tm = sorted(set(X) & set(Y))
        q = [v for p in ds[max(0, i - nref):i] for v in R[p]]
        if len(tm) < 100 or not q:
            continue
        dev = (Y[tm[k]][4] / X[tm[k]][4] / st.median(q) - 1) * 100
        pa, pb = X[tm[k + 1]][1], Y[tm[k + 1]][1]
        ba, bb = pa + costx * T.tick(pa), pb + (costx + costx * wide) * T.tick(pb)
        o.append((d, (last(B[d]) / bb - last(A[d]) / ba) * 100, dev))
    return o


def nights_b(end):
    """밤 층 B의 밤 [(날, 다음 날)] — sim/newseat.py와 같은 판정(코스닥 하락 < −0.8 × 5일 폭, 앞선 VIX ≥ 20)."""
    kq = {d: v for d, v in NS.daily("KOSDAQ").items() if d <= end}
    vix = NS.daily("VIX")
    vk, kd, o = sorted(vix), sorted(kq), []
    for j in range(7, len(kd) - 1):
        d = kd[j]
        rng = st.mean((kq[kd[i]][1] - kq[kd[i]][2]) / kq[kd[i - 1]][3] for i in range(j - 5, j))
        if d >= "20200101" and kq[d][3] / kq[kd[j - 1]][3] - 1 < -0.8 * rng and vix[NS.before(vk, d)][3] >= 20:
            o.append((d, kd[j + 1]))
    return o


def carry(costx=1, frac=0.5):
    E = raw("233740", DAY_END)
    N = [(d, n) for d, n in nights_b(DAY_END) if d in E and n in E and n in PUP]
    w = weights("233740", sorted({x for p in N for x in p}), DAY_END)
    o = {}
    for d, n in N:
        op = E[n][0]
        half = T.tick(op) / 2 / op * 100
        if go(n):
            o[n] = costx * min(frac * w[d], w[n]) * ((T.buy_open(op, PUP[n]["vol5"] / 100) / op - 1) * 100 + 0.03)
        else:
            o[n] = -costx * frac * w[d] * half
    return o


def extra(acc="gen", parts=("sib", "carry"), costx=1, k=0, nref=1, th=0.0):
    a, b, frac = PAIR[acc]
    o = {}
    if "sib" in parts:
        L = [(d, x) for d, x, dev in sib_table(a, b, k, nref, costx=costx) if go(d) and dev < -th]
        w = weights(a, [d for d, _ in L], MIN_END)
        for d, x in L:
            o[d] = o.get(d, 0.0) + frac * (w[d] or 0.0) * x
    if "carry" in parts and acc == "gen":
        for d, x in carry(costx).items():
            o[d] = o.get(d, 0.0) + x
    return o


def daily(acc="gen", parts=("sib", "carry"), costx=1, **kw):
    X = extra(acc, parts, costx, **kw)
    return {d: r + X.get(d, 0.0) for d, r in T.base(acc).items()}


def hour_check(a, b):
    """1시간봉: 앞 봉 종가로 판정 → 다음 봉 시가 + 1칸 → 종가. 날마다 다섯 시각의 평균."""
    H = {c: T.hour(c) for c in (a, b)}
    D = {c: {d: (d,) + v for d, v in raw(c, "99999999" if ALL else "20260930").items()} for c in (a, b)}
    ds = sorted(set(H[a]) & set(H[b]))
    HH, o = ("0900", "1000", "1100", "1200", "1300", "1400"), {}
    for i in range(1, len(ds)):
        d, p = ds[i], ds[i - 1]
        q = [H[b][p][h][3] / H[a][p][h][3] for h in HH if h in H[a][p] and h in H[b][p]]
        ca, cb = T.close_raw(H[a], D[a], d), T.close_raw(H[b], D[b], d)
        if len(q) < 3 or not ca or not cb:
            continue
        for h0, h1 in zip(HH, HH[1:]):
            if all(h in H[c][d] for h in (h0, h1) for c in (a, b)):
                dev = H[b][d][h0][3] / H[a][d][h0][3] / st.median(q) - 1
                pa, pb = H[a][d][h1][0], H[b][d][h1][0]
                o.setdefault(d, []).append((cb / (pb + 1.25 * T.tick(pb)) - ca / (pa + T.tick(pa))) * 100 if dev < 0 else 0.0)
    return [(d, st.mean(v)) for d, v in sorted(o.items())]


def line(L, name):
    v = [x for _, x in L]
    if len(v) < 3:
        return print("%-34s %d번" % (name, len(v)))
    s = sorted(v)
    print("%-34s %4d번 한 번 %+.3f%% t %+.1f 합 %+.2f 좋은 3일 빼면 %+.2f 최악 %+.2f" % (name, len(v), st.mean(v), st.mean(v) / st.stdev(v) * math.sqrt(len(v)), sum(v), sum(s[:-3]), s[0]))


def main():
    if "--hour" in sys.argv:
        for a, b, _ in PAIR.values():
            L = hour_check(a, b)
            for y in ["전체"] + sorted({d[:4] for d, _ in L}):
                line([x for x in L if y == "전체" or x[0][:4] == y], "%s · %s 1시간봉 %s" % (a, b, y))
        return
    print("더하는 값(계좌 %). 역할", T.ROLE)
    for acc in ("gen", "pen"):
        a, b, _ = PAIR[acc]
        P = sib_table(a, b)
        print("\n[%s] %s · %s, 1분봉 %s ~ %s" % (acc, a, b, P[0][0], P[-1][0]))
        line([(d, x if v < 0 else 0.0) for d, x, v in P], "싼 쪽 · 모든 날(종목 %)")
        line([(d, x if v < 0 else 0.0) for d, x, v in P if go(d)], "싼 쪽 · 산 날(종목 %)")
        line([(d, x) for d, x, v in P if v < 0], "  b가 싸다고 본 날의 b − a")
        line([(d, x) for d, x, v in P if v >= 0], "  a가 싸다고 본 날의 b − a")
        for nm, kw in (("비용 두 배", {"costx": 2}), ("판정 9:01 봉", {"k": 1}), ("기준 5일", {"nref": 5})):
            line([(d, x if v < 0 else 0.0) for d, x, v in sib_table(a, b, **kw) if go(d)], "  산 날, " + nm)
        rnd, V = random.Random(1), [(x, v < 0) for d, x, v in P]
        s0, n = sum(x for x, c in V if c), sum(c for _, c in V)
        print("  무작위로 같은 수의 날에 b를 골라 이만큼 나올 비율(모든 날) %.4f" % (sum(sum(rnd.sample([x for x, _ in V], n)) >= s0 for _ in range(5000)) / 5000))
    C = carry()
    print("\n[이어 들기] %s ~ %s 밤 B 다음 아침 %d번, 이어 든 날 %d번" % (min(C), max(C), len(C), sum(x > 0 for x in C.values())))
    for y in sorted({d[:4] for d in C}):
        print("  %s 순 %+.2f%%p" % (y, sum(x for d, x in C.items() if d[:4] == y)), end="")
    print()
    for nm, acc, parts, a, b in (("싼 쪽만", "gen", ("sib",), "20251201", MIN_END), ("이어 들기만", "gen", ("carry",), "20220101", DAY_END), ("둘 다", "gen", ("sib", "carry"), "20220101", "99999999"), ("퇴직연금 싼 쪽", "pen", ("sib",), "20251201", MIN_END)):
        for cx in (1, 2):
            T.add(acc, extra(acc, parts, cx), a, b, name="%s 비용×%d" % (nm, cx))


if __name__ == "__main__":
    main()
