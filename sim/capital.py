#!/usr/bin/env python3
"""돈으로 돌려 보기(§4-26): 규칙의 날짜별 손익(%)을 시작 금액 · 한 번에 넣는 비율 · 복리 여부에 따라 돈으로 바꾼다.

  python -m sim.capital                                  코스닥150레버리지, 1,000만 원, 전부 넣기: 세 규칙 × 복리 · 단리
  python -m sim.capital --code 069500 --start 3000 --frac 50
  python -m sim.capital --from 20250101 --to 20251130    기간을 잘라서(조건을 정할 때 보지 않은 기간만)

규칙 셋(§4-25)
  now  지금 구조: 오를 확률 0.434 이상 + 밤사이 간격의 차이 −0.132%p 이상인 날에 시가 → 종가
  cap  지금 구조 + 하루 손실 한도: 시가에서 min(직전 5일 평균 하루 폭 × 0.75, 5%) 빠지면 판다(일봉 저가로 어림)
  v2   고도화안: 지금 조건이면 전부, 거기엔 안 맞아도 오를 확률 0.50 이상이면 절반, 손실 한도 같음

복리 = 그때 가진 돈 × 비율을 넣는다(번 돈을 다시 넣음). 단리 = 늘 처음 금액 × 비율을 넣는다.
시가에 다 사고 종가에 다 판다고 본다. 세금 · 호가 간격 · 주문이 다 체결되지 않는 경우는 넣지 않았다. web/build.py와 웹페이지의 '자금' 탭이 같은 계산을 쓴다.
"""
import json
import os
import sys

from sim import etf_scan as ES

RULES = {"now": "지금 구조", "cap": "지금 구조 + 손실 한도", "v2": "고도화안"}


def tier(p, gd):
    """고도화안에서 그날 넣는 돈의 비율: 지금 조건이면 1, 확률만 0.50 이상이면 0.5, 아니면 0."""
    if p is None or gd is None:
        return 0.0
    if p >= 0.434 and gd >= -0.132:
        return 1.0
    return 0.5 if p >= 0.5 else 0.0


def cap_line(vol5, k=0.75, cap=5.0):
    """하루 손실 한도(%): 직전 5일 평균 하루 폭 × k와 cap 가운데 작은 쪽. 하루 폭을 모르면 cap."""
    return min(k * vol5, cap) if vol5 else cap


def capped(oc, low, vol5, tick_pct, k=0.75, cap=5.0):
    """하루 손실 한도를 넣은 그날 낮의 등락(%). 시가에서 min(하루 폭 × k, cap)% 빠진 적이 있으면(low: 저가의 시가 대비 %) 그 값에서 한 칸 불리하게 판 것으로 본다."""
    if oc is None:
        return None
    line = cap_line(vol5, k, cap)
    return -line - tick_pct if low <= -line else oc


def vol5_at(daily, ds, j):
    """날짜순 목록 ds의 j번째 날 앞 5일의 평균 하루 폭(%). j = len(ds)이면 아직 일봉이 없는 오늘의 값이다."""
    prev = ds[max(0, j - 5):j]
    return sum((daily[q][1] - daily[q][2]) / daily[q][0] for q in prev) / len(prev) * 100 if prev else 0.0


def live_row(q, daily, k=0.75, cap=5.0):
    """아직 끝나지 않은 오늘의 값. q = (시가, 고가, 저가, 지금 값, …), daily = 어제까지의 일봉.
    → [시가, 지금 값, 시가 대비 %, 손실 한도를 넣은 값 %, 한도 %, 전날 종가 대비 %(모르면 None), 한도에 닿았으면 1]. 값이 없거나 건너뛴 값이면 None."""
    o, _, lo, now = q[:4]
    if not o or not now or o <= 0 or now <= 0:
        return None
    mv = (now / o - 1) * 100
    if abs(mv) > 35:
        return None
    ds = sorted(daily)
    vol5 = vol5_at(daily, ds, len(ds))
    line = cap_line(vol5, k, cap)
    low = ((lo if lo and lo > 0 else now) / o - 1) * 100
    kc = capped(mv, low, vol5, (5 if o >= 2000 else 1) / o * 100, k, cap)
    cc = (now / daily[ds[-1]][3] - 1) * 100 if ds and daily[ds[-1]][3] > 0 else None
    if cc is not None and abs(cc) > 35:
        cc = None
    return [o, now, round(mv, 2), round(kc, 2), round(line, 2), None if cc is None else round(cc, 2), int(low <= -line)]


def cap_series(days, oc, daily, k=0.75, cap=5.0):
    """날짜별 낮 등락(oc, 없는 날은 None)에 하루 손실 한도를 넣은 값. daily: {날짜: (시, 고, 저, 종, 량)}."""
    ds = sorted(daily)
    pos = {d: i for i, d in enumerate(ds)}
    out = []
    for d, v in zip(days, oc):
        if v is None:
            out.append(None)
            continue
        o, _, lo, _, _ = daily[d]
        out.append(capped(v, (lo / o - 1) * 100, vol5_at(daily, ds, pos[d]), (5 if o >= 2000 else 1) / o * 100, k, cap))
    return out


def weights(days, P, rule):
    """날짜별로 넣는 돈의 비율(0 · 0.5 · 1)."""
    w = [tier(P[d].get("pup2"), P[d].get("gap_diff")) for d in days]
    return w if rule == "v2" else [1.0 if x == 1.0 else 0.0 for x in w]


def day_pcts(code, rule, data="collect/data", start="20250101", end="99999999"):
    """→ (날짜들, 그날의 손익 %(가진 돈을 전부 넣었을 때 기준. 절반만 넣는 날은 절반으로. 쉬는 날은 None))"""
    P = json.load(open(os.path.join(data, "pup_233740.json"), encoding="utf-8"))
    daily = ES.load_daily(os.path.join(data, "etf", code + ".csv"))
    days = [d for d in sorted(P) if start <= d <= end and P[d].get("pup2") is not None]
    oc, _, _ = ES.day_moves(daily, days)
    base = oc if rule == "now" else cap_series(days, oc, daily)
    return days, [wi * (b - ES.FEE2) if (wi and b is not None) else None for wi, b in zip(weights(days, P, rule), base)]


def run(pcts, start=10_000_000.0, frac=1.0, compound=True):
    """날짜별 손익 %(쉬는 날 None)를 돈으로. → 끝 금액, 수익률 %, 가장 크게 줄었던 폭 %(고점 대비)와 그 자리, 날짜별 가진 돈 · 손익."""
    e = float(start)
    peak, mdd, at, eq, pl = e, 0.0, 0, [], []
    for i, v in enumerate(pcts):
        g = 0.0
        if v is not None:
            g = min(e, (e if compound else start) * frac) * v / 100
            e += g
        eq.append(e)
        pl.append(g)
        peak = max(peak, e)
        dd = (e / peak - 1) * 100
        if dd < mdd:
            mdd, at = dd, i
    return {"end": e, "ret": (e / start - 1) * 100, "mdd": mdd, "mdd_at": at, "eq": eq, "pl": pl}


def main():
    a = sys.argv[1:]

    def opt(name, default):
        return a[a.index(name) + 1] if name in a else default

    code, start, frac = opt("--code", "233740"), float(opt("--start", "1000")) * 1e4, float(opt("--frac", "100")) / 100
    d0, d1 = opt("--from", "20250101"), opt("--to", "99999999")
    print("%s, 시작 %s만 원, 한 번에 %d%%" % (code, format(round(start / 1e4), ","), round(frac * 100)))
    for rule, name in RULES.items():
        days, pc = day_pcts(code, rule, start=d0, end=d1)
        tr = [v for v in pc if v is not None]
        if not tr:
            print("  %s: 거래 없음" % name)
            continue
        print("  %-18s %s ~ %s, %d일 중 %d일 들어감(이익 %d · 손실 %d), 단순 합 %+.1f%%, 가장 나쁜 날 %+.1f%%" % (
            name, days[0], days[-1], len(days), len(tr), sum(v > 0 for v in tr), sum(v < 0 for v in tr), sum(tr), min(tr)))
        for comp in (True, False):
            r = run(pc, start, frac, comp)
            w = min(range(len(pc)), key=lambda i: r["pl"][i])
            print("      %s  끝 %s만 원 (%+.1f%%) | 가장 크게 줄었던 폭 %+.1f%% (%s) | 가장 나쁜 하루 %s만 원 (%s)" % (
                "복리" if comp else "단리", format(round(r["end"] / 1e4), ","), r["ret"], r["mdd"], days[r["mdd_at"]], format(round(r["pl"][w] / 1e4), ","), days[w]))


if __name__ == "__main__":
    main()
