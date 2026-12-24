#!/usr/bin/env python3
"""과거의 비슷한 순간에 빗대어 매 분 '레버리지를 살까 · 인버스를 살까 · 둘 다 · 안 살까'의 기댓값을 낸다(§4-53).

  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.sapal_analog [--pair kq] [--g 0.5] [--K 30] [--k 200]

매 분(9:05 ~ 15:00) 그 분까지의 값만으로 상태 14가지를 만든다(레버리지 L 기준: 1 · 5 · 15 · 30분 등락, 평균가와의 거리, RSI14, 직전 10분 출렁임,
30분 고점에서 내려온 깊이 · 30분 저점에서 오른 높이(직전 5일 하루 폭으로 나눔), 시각, 시가 대비, 밤사이 간격, 오를 가능성 pup2, 직전 5일 하루 폭).
'그 분에 샀다면'의 결과(정답): 종가 + 1칸에 사서 +g%(칸 올림) 지정가, K분 안에 안 팔리면 K분 뒤 종가 − 1칸(장 끝이면 마지막 종가 − 1칸), 수수료 각 0.015%.
L과 인버스 I 각각에 대해 같은 규칙으로 센다.
걸어가며 배우기: 날 d의 예측은 d보다 앞선 날들의 순간만으로 만든 이웃 찾기(20거래일마다 다시 만듦)로 한다. 같은 날 · 뒤의 날은 쓰지 않는다.
→ collect/data/sapal_analog_<pair>.json: {날: {HHMM: [L 기댓값, L 이김 비율, I 기댓값, I 이김 비율]}} (%, 이웃 k개의 평균)
"""
import argparse
import json
import math
import os

import numpy as np
from sklearn.neighbors import NearestNeighbors

from sim import sapal_min as SM
from sim import sapal_pair as SP

FEE = SM.FEE


def rsi_series(c):
    out, ag, al = [50.0], None, None
    for i in range(1, len(c)):
        ch = c[i] - c[i - 1]
        if ag is None:
            ag, al = max(ch, 0), max(-ch, 0)
        else:
            ag, al = (ag * 13 + max(ch, 0)) / 14, (al * 13 + max(-ch, 0)) / 14
        out.append(100.0 if al == 0 else 100 - 100 / (1 + ag / al))
    return out


def label(bars, t, tick, g, K):
    b = bars[t][4] + tick
    tp = math.ceil(b * (1 + g / 100) / tick) * tick
    n = len(bars)
    for j in range(t + 1, min(n, t + K + 1)):
        if bars[j][2] >= tp + tick:
            s = tp
            return (s - b - (b + s) * FEE) / b * 100
    j = min(n - 1, t + K)
    s = bars[j][4] - tick
    return (s - b - (b + s) * FEE) / b * 100


def day_rows(pair, d, bars, vol5, P, g, K):
    L, I = SP.PAIRS[pair]
    A, B = bars[L], bars[I]
    tL, tI = SM.tick(A[0][1]), SM.tick(B[0][1])
    c = [x[4] for x in A]
    r = rsi_series(c)
    o = A[0][1]
    pv = vv = 0.0
    rows = []
    pup = P.get("pup2")
    gap = P.get("gap", 0.0) or 0.0
    rg = [(x[2] - x[3]) / x[4] * 100 for x in A]
    for t, x in enumerate(A):
        pv += (x[2] + x[3] + x[4]) / 3 * x[5]
        vv += x[5]
        hm = x[0]
        if hm < "0905" or hm > "1500" or t < 30:
            continue
        vw = pv / vv if vv else x[4]
        hi30 = max(y[2] for y in A[t - 29:t + 1])
        lo30 = min(y[3] for y in A[t - 29:t + 1])
        f = [(c[t] / c[t - 1] - 1) * 100, (c[t] / c[t - 5] - 1) * 100, (c[t] / c[t - 15] - 1) * 100, (c[t] / c[t - 30] - 1) * 100,
             (c[t] / vw - 1) * 100, r[t], sum(rg[t - 10:t]) / 10, (hi30 - c[t]) / hi30 * 100 / vol5, (c[t] - lo30) / lo30 * 100 / vol5,
             t / 390.0, (c[t] / o - 1) * 100, gap / vol5 if vol5 else 0.0, pup if pup is not None else 0.5, vol5]
        rows.append((hm, f, label(A, t, tL, g, K), label(B, t, tI, g, K)))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pair", default="kq")
    ap.add_argument("--g", type=float, default=0.5)
    ap.add_argument("--K", type=int, default=30)
    ap.add_argument("--k", type=int, default=200)
    ap.add_argument("--every", type=int, default=20)
    ap.add_argument("--min_days", type=int, default=40)
    a = ap.parse_args()
    L, I = SP.PAIRS[a.pair]
    P = SP.pup_file(a.pair)
    ds = SP.days(a.pair)
    DL = SM.load_code(L)
    data = {}
    for i, d in enumerate(ds):
        bars = SP.aligned(a.pair, d)
        if not bars or len(bars[L]) <= 300:
            continue
        prev = [x for x in sorted(DL) if x < d][-5:]
        if len(prev) < 5:
            continue
        vol5 = sum((max(b[2] for b in DL[x]) - min(b[3] for b in DL[x])) / DL[x][0][1] * 100 for x in prev) / 5
        data[d] = day_rows(a.pair, d, bars, vol5, P.get(d) or {}, a.g, a.K)
    dd = sorted(data)
    out = {}
    nn = None
    for i, d in enumerate(dd):
        if i < a.min_days:
            continue
        if nn is None or (i - a.min_days) % a.every == 0:
            tr = [row for x in dd[:i] for row in data[x]]
            X = np.array([row[1] for row in tr], float)
            mu, sd = X.mean(0), X.std(0) + 1e-9
            yL = np.array([row[2] for row in tr])
            yI = np.array([row[3] for row in tr])
            nn = NearestNeighbors(n_neighbors=a.k).fit((X - mu) / sd)
        Q = np.array([row[1] for row in data[d]], float)
        if not len(Q):
            continue
        _, idx = nn.kneighbors((Q - mu) / sd)
        o = {}
        for j, row in enumerate(data[d]):
            nb = idx[j]
            o[row[0]] = [round(float(yL[nb].mean()), 4), round(float((yL[nb] > 0).mean()), 3), round(float(yI[nb].mean()), 4), round(float((yI[nb] > 0).mean()), 3),
                         round(row[2], 4), round(row[3], 4)]
        out[d] = o
    p = os.path.join(SM.DATA, "sapal_analog_%s.json" % a.pair)
    json.dump({"g": a.g, "K": a.K, "k": a.k, "days": out}, open(p, "w"))
    # 예측이 맞는지(실제 결과와의 순위 상관, 상위 10%의 실제 평균) 기간별로
    for name, x, y in SP.SPLITS:
        for side, pi, yi in (("L", 0, 4), ("I", 2, 5)):
            pr = np.array([v[pi] for dd2, o2 in out.items() if x <= dd2 <= y for v in o2.values()])
            ac = np.array([v[yi] for dd2, o2 in out.items() if x <= dd2 <= y for v in o2.values()])
            if len(pr) < 100:
                continue
            q = np.quantile(pr, 0.9)
            rk = np.corrcoef(np.argsort(np.argsort(pr)), np.argsort(np.argsort(ac)))[0, 1]
            print("%-20s %s 순간 %6d · 실제 평균 %+.3f%% · 예측 상위 10%%의 실제 %+.3f%% · 예측 > 0인 순간 %5d개 실제 %+.3f%% · 순위 상관 %+.3f" % (
                name, side, len(pr), ac.mean(), ac[pr >= q].mean(), int((pr > 0).sum()), ac[pr > 0].mean() if (pr > 0).any() else float("nan"), rk))
    print("→", p)


if __name__ == "__main__":
    main()
