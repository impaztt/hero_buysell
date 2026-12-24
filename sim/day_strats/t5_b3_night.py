#!/usr/bin/env python3
"""팀 5 b3 — 밤 반등을 하나로: 밤 B · 밤 U를 두 조건짜리 규칙 하나로 바꾼다(주문 없음, 새 날로 지켜볼 것).

규칙(장 끝 15:19 무렵에 판정)
  ① 미국이 단기 과매도: 그날 아침에 끝난 미국 장까지로 계산한 S&P500 · 나스닥100의 RSI(2) 가운데 낮은 쪽 < 20
  ② 코스피가 약하게 끝남: 코스피 등락 ÷ 직전 5일 평균 하루 폭((고 − 저) ÷ 전날 종가) < −0.8, 또는 종가가 그날 범위의 아래쪽 20% 안
  둘 다면 장 끝에 사서 다음 거래일 시가 단일가에 판다. 일반 233740, 퇴직연금 229200, 돈의 절반 × 출렁임 비율(vw).
  VIX 조건은 없다. 숫자(20 · 0.8 · 0.2)는 모두 지금의 밤 B · 밤 U에 이미 있던 값이고 새로 고른 것이 아니다.
까닭: 밤 B의 이익은 미국도 과매도인 밤에서만 났고(VIX만 높은 밤은 0 근처), 밤 U는 같은 자리의 다른 얼굴이었다. 이익의 뿌리는 미국 정규장의 되돌림이다.
비용: 산 값 = 종가 + 반 칸 + 0.05%, 판 값 = 다음 날 시가, 수수료 0.03%. cost2는 불리함 · 수수료를 두 배로.

  python3 sim/day_strats/t5_b3_night.py                    탐색 기간(2019-11 ~ 2025-06)
  T5_ROLE=verify python3 sim/day_strats/t5_b3_night.py     처음 보는 기간까지(검증자만)
daily(account)는 {판 날: 계좌에 더해지는 %}. 밤 층이 없는 바탕에 더한다: L.add("gen_day", daily("gen")) · L.add("pen", daily("pen")).
지금 추천("gen")에는 밤 B가 이미 들어 있으므로 "gen"에 더하면 같은 돈을 두 번 쓴다. 지금 추천과의 차이는 L.add("gen", {})와 견준다.
"""
import bisect
import csv
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim import t5lib as L  # noqa: E402
from sim.rethink import vol_weights  # noqa: E402

RSI, Z, CLV, FRAC = 20.0, -0.8, 0.2, 0.5
CODE = {"gen": "233740", "pen": "229200"}
ALL = ("069500", "122630", "229200", "233740", "091160")
_C = {}


def idx(name):
    if name not in _C:
        with open(os.path.join(L.DATA, "long", name + ".csv"), encoding="utf-8") as f:
            _C[name] = {r["date"]: tuple(float(r[k] or 0) for k in "ohlc") for r in csv.DictReader(f)}
    return _C[name]


def rsi2(name):
    k = "r_" + name
    if k not in _C:
        D = idx(name)
        ks, v, u, d = sorted(D), [], 0.0, 0.0
        for i, q in enumerate(ks):
            if i:
                x = D[q][3] - D[ks[i - 1]][3]
                u, d = (u + max(x, 0)) / 2, (d + max(-x, 0)) / 2
            v.append(100 * u / (u + d) if u + d else 50.0)
        _C[k] = (ks, v)
    return _C[k]


def before(name, day):
    """day보다 앞선 미국 날의 RSI2(한국 날 day의 장 끝에 이미 아는 값)."""
    ks, v = rsi2(name)
    i = bisect.bisect_left(ks, day) - 1
    return v[i] if i >= 0 else 50.0


def state(day):
    """→ (미국 RSI2, 코스피 등락 ÷ 하루 폭, 종가 위치) 또는 None"""
    D = idx("KOSPI")
    if "kk" not in _C:
        _C["kk"] = sorted(D)
        _C["kp"] = {d: i for i, d in enumerate(_C["kk"])}
    ks, i = _C["kk"], _C["kp"].get(day)
    if i is None or i < 6:
        return None
    r5 = st.mean((D[ks[j]][1] - D[ks[j]][2]) / D[ks[j - 1]][3] for j in range(i - 5, i))
    o, h, lo, c = D[day]
    return min(before("SPX", day), before("NDX", day)), (c / D[ks[i - 1]][3] - 1) / r5 if r5 > 0 else 0.0, (c - lo) / (h - lo) if h > lo else 0.5


def go(day, rsi=RSI, z=Z, clv=CLV):
    s = state(day)
    return bool(s and s[0] < rsi and (s[1] < z or s[2] < clv))


def nights(code, cost2=False, **kw):
    """→ (신호 밤 [(산 날, 판 날, 손익 %, vw)], 모든 밤 [(산 날, 손익 %)])"""
    D = L.etfday(code)
    ds = [r[0] for r in D]
    vw = vol_weights(ds, {r[0]: r[1:5] for r in D})
    S, A = [], []
    for i in range(6, len(D) - 1):
        d, c, o = ds[i], D[i][4], D[i + 1][1]
        b = L.buy_close(c)
        r = L.net2(c, b, o, o) if cost2 else L.net(b, o)
        A.append((d, r))
        if go(d, **kw):
            S.append((d, ds[i + 1], r, vw[i] or 1.0))
    return S, A


def daily(account="gen", cost2=False, frac=FRAC, code=None, vt=True, **kw):
    return {n: r * frac * (w if vt else 1.0) for _, n, r, w in nights(code or CODE[account], cost2, **kw)[0]}


def main():
    end = "20250630" if L.ROLE != "verify" else "99999999"
    spans = [("20191101", "20250630")] + ([("20020101", "20081231"), ("20090101", "20151231"), ("20160101", "20191031"), ("20250701", end)] if L.ROLE == "verify" else [])
    for c in ALL:
        S, A = nights(c)
        S2 = nights(c, True)[0]
        for a, b in spans:
            x, y = [(d, r) for d, _, r, _ in S if a <= d <= b], [p for p in A if a <= p[0] <= b]
            if L.score(x, "%s %s ~" % (c, a)):
                print("      아무 밤 %+.3f · 무작위가 더 좋을 비율 %.3f · 비용 두 배 한 번 %+.3f" % (st.mean(r for _, r in y), L.placebo(y, x, 2000), st.mean(r for d, _, r, _ in S2 if a <= d <= b)))
        ys = sorted({d[:4] for d, *_ in S})
        print("      해마다 " + " · ".join("%s %d번 %+.2f" % (y, len(v), st.mean(v)) for y in ys for v in [[r for d, _, r, _ in S if d[:4] == y]]))
    for acc, bases in (("gen", ("gen", "gen_day", "gen_U") if L.ROLE == "verify" else ("gen", "gen_day")), ("pen", ("pen", "pen_BU") if L.ROLE == "verify" else ("pen",))):
        under = "gen_day" if acc == "gen" else "pen"
        for a, b in (("20220101", "20250630"),) + ((("20250701", end), ("20220101", end)) if L.ROLE == "verify" else ()):
            print("%s %s ~ %s  견줄 것: %s" % (acc, a, min(b, "20261231"), " · ".join("%s %+.1f%%(폭 %.1f)" % (k, o["base"], o["base_mdd"]) for k in bases for o in [L.add(k, {}, a, b, show=False)])))
            for nm, kw in (("기본", {}), ("비용 두 배", {"cost2": True}), ("RSI 15", {"rsi": 15}), ("RSI 25", {"rsi": 25}), ("z −0.6", {"z": -0.6}), ("z −1.0", {"z": -1.0}), ("위치 0.1", {"clv": 0.1}), ("위치 0.3", {"clv": 0.3})):
                x = {d: r for d, r in daily(acc, **kw).items() if a <= d <= b}
                o = L.add(under, x, a, b, show=False)
                t3 = sorted(x, key=x.get)[-3:]
                o3 = L.add(under, {d: r for d, r in x.items() if d not in t3}, a, b, show=False)
                print("   %-10s %3d밤 → %+.1f%%(폭 %.1f, 최악일 %.1f) 좋은 3밤 빼면 %+.1f%%" % (nm, len(x), o["new"], o["mdd"], o["worst"], o3["new"]))


if __name__ == "__main__":
    main()
