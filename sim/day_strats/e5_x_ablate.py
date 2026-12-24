"""e5 탐색: 재료 묶음을 하나씩 빼 보기 · 세기(alpha) 바꾸기(전략 파일 아님). 2025-06-30까지만.
  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/day_strats/e5_x_ablate.py
"""
import json
import os
import warnings

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
F = json.load(open(os.path.join(ROOT, "collect", "data", "day_team", "e5", "feat_20250630.json")))
days = [d for d in sorted(F) if "20191105" <= d <= "20250630" and F[d].get("n_B") is not None and F[d].get("br_up") is not None and F[d].get("pup2") is not None]
y = np.array([F[d]["n_B"] for d in days])
yK = np.array([F[d].get("n_K") if F[d].get("n_K") is not None else 0.0 for d in days])
yr = np.array([int(d[:4]) for d in days])
F43 = ["f%02d" % k for k in range(43)]
G = {"br": ["br_up", "br_med", "br_dn", "br_sd", "br_spread", "br_for"], "ocon": ["oc60", "oc20", "on20", "on60"],
     "reg": ["kq_r60", "kq_ma200", "kq_rv20", "kq_dd", "vix_rel60", "vix_chg5", "fx20"], "rate": ["kb10_r20", "ub10_r20"],
     "us": ["nq_ma50", "sox_ma50", "sox_r20"], "turn": ["turn1"]}
ALL = [k for v in G.values() for k in v]


def X_of(keys):
    return np.clip(np.nan_to_num(np.array([[F[d].get(k) if F[d].get(k) is not None else 0.0 for k in keys] for d in days], float)), -60, 60)


def run(keys, alpha=200.0, label=""):
    X = X_of(keys)
    p = np.full(len(y), np.nan)
    for Y in range(2021, 2026):
        tr, te = yr < Y, yr == Y
        m = make_pipeline(StandardScaler(), Ridge(alpha=alpha)).fit(X[tr], np.clip(y[tr], -8, 8))
        p[te] = m.predict(X[te])
    ok = ~np.isnan(p)
    out = "%-28s AUC %.3f" % (label, roc_auc_score(y[ok] > 0, p[ok]))
    for q in (0.15, 0.25):
        per, perK = [], []
        for Y in range(2021, 2026):
            m_ = ok & (yr == Y)
            sel = m_ & (p >= np.quantile(p[m_], 1 - q))
            per.append(y[sel].sum())
            perK.append(yK[sel].sum())
        out += " | 위%d%% B %+4.0f [%s] K %+4.0f" % (q * 100, sum(per), " ".join("%+3.0f" % v for v in per), sum(perK))
    # 학습 기간 예측이 c 넘는 날(실제 규칙에 가까움): c = 0, 0.2
    for c in (0.0, 0.2, 0.4):
        sel = ok & (p > c)
        out += " | >%.1f %d일 %+.0f" % (c, sel.sum(), y[sel].sum())
    print(out)
    return p


run(F43 + ALL, label="43+새 전부")
for g in G:
    run(F43 + [k for k in ALL if k not in G[g]], label="43+새 − " + g)
run(F43, label="43만")
run(F43 + ["pup2", "pupk2"], label="43 + pup2")
for g in G:
    run(F43 + G[g], label="43 + " + g)
for a in (20.0, 50.0, 500.0, 2000.0):
    run(F43 + ALL, alpha=a, label="43+새 alpha %g" % a)
run(ALL + ["pup2", "pupk2", "gapz", "kq_gap", "ks_gap"], label="새 + pup2(43 없음)")
