#!/usr/bin/env python3
"""실전 점검(§4-36): 보정 규칙이 실전에서도 쓸모가 있는지, 일부러 좋게 만들지 않고 깎아 본다.

  python -m sim.audit           (먼저 python -m sim.recal 로 collect/data/recal.json과 collect/data/long/을 만든다)

점검하는 것
  ① 사는 시각: 판정은 9시 시가가 찍힌 뒤에 나온다. 1분봉(관심 종목, 2025-12 ~)에서 사는 날의 시가 → 09:01 · 09:02 · 09:05를 잰다.
     늦게 사는 비용이 그날의 출렁임(직전 5일 평균 하루 폭)에 견줘 얼마인지(sim.recal.SLIP_K의 근거)도 같이.
  ② 기준의 안정성: 기준을 0.48 ~ 0.62로 고정했을 때 해마다의 결과. 고른 기준 근처가 고원인지, 한 값에서만 튀는지.
  ③ 우연인지: 같은 해에서 같은 수의 날을 아무렇게나 1만 번 골랐을 때 이 규칙보다 좋았던 비율.
  ④ 며칠에 기대나: 가장 좋았던 5 · 10일을 뺀 합.
  ⑤ 기간을 고르게: 아무 12개월이나 잘랐을 때 플러스였던 비율과 가장 나빴던 12개월.
  ⑥ 넣을 수 있는 돈: 09:00 ~ 09:05 거래대금에 견준 주문 크기.
②~⑤는 늦게 사는 비용을 뺀 값(recal.json의 th, 해마다 앞의 해들로 고른 기준)이다.
"""
import json
import math
import os
import random
import statistics as stt

from sim import lab as L
from sim import recal as RC

ROOT = RC.ROOT
DATA = RC.DATA


def t(a):
    return stt.mean(a) / (stt.stdev(a) / math.sqrt(len(a))) if len(a) > 2 and stt.stdev(a) > 0 else 0.0


def main():
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    TH = {k: float(v) for k, v in json.load(open(os.path.join(DATA, "recal.json"), encoding="utf-8"))["th"].items()}
    go = lambda d: d[:4] in TH and (P.get(d) or {}).get("pup2") is not None and P[d]["pup2"] >= TH[d[:4]]          # noqa: E731
    W = json.load(open(os.path.join(ROOT, "web", "watchlist.json"), encoding="utf-8"))["codes"]
    names = {x["code"]: x["name"] for x in W}
    print("① 사는 시각(1분봉, 사는 날의 하루 평균 낮 등락 %, 수수료 뺌)")
    print("   %-26s %4s | %7s %7s %7s %7s | 09:01에 사면" % ("종목", "날", "시가", "09:01", "09:02", "09:05"))
    pool, gaps = [], []
    for x in W:
        c = x["code"]
        p = os.path.join(DATA, "kiwoom_min_%s.csv" % c)
        if not os.path.exists(p):
            continue
        tv = L.load_bars_tv(p)
        ds = [d for d in sorted(tv) if len(tv[d]) >= 300 and go(d)]
        if len(ds) < 20:
            continue
        D = {}
        try:
            import csv
            with open(os.path.join(DATA, "etf", c + ".csv"), encoding="utf-8") as f:
                D = {q["date"]: (float(q["o"]), float(q["h"]), float(q["l"]), float(q["c"])) for q in csv.DictReader(f)}
        except OSError:
            pass
        # 1분봉은 15:19에 끝난다(종가 동시호가가 없다). 하루 끝 값은 일봉 종가를 1분봉 가격대로 맞춰 쓴다(분배금 보정 차이).
        end = lambda d: D[d][3] * tv[d][0][1] / D[d][0] if d in D and D[d][0] > 0 else tv[d][-1][4]                 # noqa: E731
        r = lambda d, k: (end(d) / (tv[d][0][1] if k == 0 else tv[d][k - 1][4]) - 1) * 100 - RC.FEE2              # noqa: E731
        v = {k: stt.mean(r(d, k) for d in ds) for k in (0, 1, 2, 5)}
        gaps.append(v[1] - v[0])
        print("   %-26s %4d | %+7.3f %+7.3f %+7.3f %+7.3f | %+.3f%%p" % (names[c][:13], len(ds), v[0], v[1], v[2], v[5], v[1] - v[0]))
        dl = sorted(D)
        for d in ds:
            if d in D and not c.startswith(("360", "379", "133")):
                j = dl.index(d)
                prev = dl[max(0, j - 5):j]
                if len(prev) == 5:
                    vol5 = stt.mean((D[q][1] - D[q][2]) / D[q][0] * 100 for q in prev)
                    pool.append((tv[d][0][4] / tv[d][0][1] - 1) * 100 / vol5)
    if gaps:
        print("   평균: 09:01에 사면 하루 %+.3f%%p. 시가 → 09:01을 직전 5일 하루 폭에 견주면 평균 %.3f · 가운데 %.3f (sim.recal.SLIP_K = %.3f)" % (stt.mean(gaps), stt.mean(pool), stt.median(pool), RC.SLIP_K))
    R = RC.day_returns(RC.SHOW, real=True)
    days = [d for d in sorted(P) if P[d].get("pup2") is not None and all(d in R[c] for c in ("233740", "229200")) and d[:4] in TH]
    B = RC.BASKET
    mean = {d: stt.mean([R[c][d] for c in B if d in R[c]]) for d in days}
    on = [d for d in days if go(d)]
    print("\n② 기준을 고정하면(%s ~ %s, 코스닥 · 반도체 다섯 평균, 늦게 사는 비용 뺌)" % (days[0], days[-1]))
    for a in (0.48, 0.50, 0.52, 0.55, 0.57, 0.58, 0.60, 0.62):
        sel = [d for d in days if P[d]["pup2"] >= a]
        ys = {}
        for d in sel:
            ys.setdefault(d[:4], []).append(mean[d])
        print("   %.2f 이상: %3d일 하루 평균 %+.3f%% (t=%+.1f) | 플러스인 해 %d/%d | %s" % (a, len(sel), stt.mean([mean[d] for d in sel]), t([mean[d] for d in sel]),
              sum(sum(v) > 0 for v in ys.values()), len(ys), " ".join("%s %+5.1f" % (y[2:], sum(v)) for y, v in sorted(ys.items()))))
    print("   해마다 고른 기준: %3d일 하루 평균 %+.3f%% (t=%+.1f) · 기준 %s" % (len(on), stt.mean([mean[d] for d in on]), t([mean[d] for d in on]), " ".join("%s:%.2f" % (y, v) for y, v in TH.items())))
    random.seed(0)
    byy, real, better = {}, stt.mean([mean[d] for d in on]), 0
    for d in days:
        byy.setdefault(d[:4], []).append(d)
    k_by = {y: sum(1 for d in on if d[:4] == y) for y in byy}
    for _ in range(10000):
        better += stt.mean([mean[d] for y, ds in byy.items() for d in random.sample(ds, k_by[y])]) >= real
    print("\n③ 같은 해 같은 수의 날을 아무렇게나 1만 번 골랐을 때 이 규칙보다 좋았던 비율: %.2f%%" % (better / 100))
    print("\n④ 며칠에 기대나(늦게 사는 비용 뺀 하는 날의 합)  ⑤ 아무 12개월(달 시작, 넣는 비율 70%)")
    months = sorted({d[:6] for d in days})
    for c in RC.SHOW:
        v = sorted([R[c][d] for d in on if d in R[c]], reverse=True)
        res = []
        for k in range(len(months) - 11):
            win, E = set(months[k:k + 12]), 1.0
            for d in on:
                if d[:6] in win and d in R[c]:
                    E *= 1 + 0.7 * R[c][d] / 100
            res.append(((E - 1) * 100, months[k]))
        pos = sum(1 for x, _ in res if x > 0)
        print("   %-24s %3d일 합 %+7.1f · 좋은 5일 빼면 %+7.1f · 10일 빼면 %+7.1f | 12개월 %d개 중 플러스 %3.0f%% · 가장 나빴던 %+6.1f%%(%s~)" % (
            RC.NAMES[c], len(v), sum(v), sum(v[5:]), sum(v[10:]), len(res), pos / len(res) * 100, min(res)[0], min(res)[1]))
    print("\n⑥ 넣을 수 있는 돈(1분봉 하는 날, 09:00 ~ 09:05 거래대금 가운데 값)")
    for x in W:
        c = x["code"]
        p = os.path.join(DATA, "kiwoom_min_%s.csv" % c)
        if not os.path.exists(p):
            continue
        tv = L.load_bars_tv(p)
        ds = [d for d in sorted(tv) if len(tv[d]) >= 300 and go(d)]
        if len(ds) < 20:
            continue
        amt = stt.median(sum(b[4] * b[5] for b in tv[d][:5]) for d in ds)
        print("   %-26s %9s만 원 → 1,000만 원은 %.2f%%, 1억 원은 %.1f%%%s" % (names[c][:13], format(round(amt / 1e4), ","), 1e7 / amt * 100, 1e8 / amt * 100, " ← 줄여서" if 1e8 / amt > 0.02 else ""))


if __name__ == "__main__":
    main()
