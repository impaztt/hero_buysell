"""e5 탐색: 재료 하나씩의 정보(전략 파일 아님). 2020-01 ~ 2025-06만.
  PYTHONPATH=. uv run --with numpy python sim/day_strats/e5_x_uni.py
"""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
F = json.load(open(os.path.join(ROOT, "collect", "data", "day_team", "e5", "feat_20250630.json")))
days = [d for d in sorted(F) if "20200101" <= d <= "20250630" and F[d].get("n_B") is not None]
keys = sorted({k for d in days for k in F[d] if not k.startswith(("f", "y_", "n_", "lo_", "hi_"))})
y = np.array([F[d]["n_B"] for d in days])
yr = np.array([d[:4] for d in days])
p2 = np.array([F[d].get("pup2") if F[d].get("pup2") is not None else np.nan for d in days])
gz = np.array([F[d]["gapz"] for d in days])
base = (p2 >= 0.58) | (gz >= 0.5)


def t(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else 0.0


print("전체 %d일, 평균 %+.3f, 기본(0.58/0.5) %d일 평균 %+.3f t %.1f" % (len(y), y.mean(), base.sum(), y[base].mean(), t(y[base])))
print("%-12s %5s | %s | 위 1/3 − 아래 1/3 평균(해마다) | 기본 아닌 날 위 1/5" % ("재료", "n", "순위상관(해마다)"))
for k in keys:
    x = np.array([F[d].get(k) if F[d].get(k) is not None else np.nan for d in days])
    ok = ~np.isnan(x)
    if ok.sum() < 300:
        continue
    cors, spreads = [], []
    for Y in sorted(set(yr)):
        m = ok & (yr == Y)
        if m.sum() < 60:
            cors.append(np.nan)
            spreads.append(np.nan)
            continue
        xr = np.argsort(np.argsort(x[m]))
        yrk = np.argsort(np.argsort(y[m]))
        cors.append(np.corrcoef(xr, yrk)[0, 1])
        q1, q2 = np.quantile(x[m], [1 / 3, 2 / 3])
        spreads.append(y[m][x[m] >= q2].mean() - y[m][x[m] <= q1].mean())
    nb = ok & ~base
    q = np.quantile(x[nb], 0.8)
    top = nb & (x >= q)
    q0 = np.quantile(x[nb], 0.2)
    bot = nb & (x <= q0)
    print("%-12s %5d | %s | %s | 위 %+.3f(t %.1f) 아래 %+.3f(t %.1f)" % (
        k, ok.sum(), " ".join("%+.2f" % c for c in cors), " ".join("%+.2f" % s for s in spreads), y[top].mean(), t(y[top]), y[bot].mean(), t(y[bot])))
