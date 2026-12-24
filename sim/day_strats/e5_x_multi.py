"""e5 탐색: 여러 재료를 묶은 모델을 해마다 그 앞의 해들로만 배워 맞혀 본다(전략 파일 아님). 2025-06-30까지만.
  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/day_strats/e5_x_multi.py
"""
import json
import os
import warnings

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
F = json.load(open(os.path.join(ROOT, "collect", "data", "day_team", "e5", "feat_20250630.json")))
days = [d for d in sorted(F) if "20191105" <= d <= "20250630" and F[d].get("n_B") is not None and F[d].get("br_up") is not None and F[d].get("pup2") is not None]
y = np.array([F[d]["n_B"] for d in days])
yr = np.array([int(d[:4]) for d in days])


def X_of(keys):
    return np.array([[F[d].get(k) if F[d].get(k) is not None else 0.0 for k in keys] for d in days], float)


def t(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else 0.0


F43 = ["f%02d" % k for k in range(43)]
NEW = ["br_up", "br_med", "br_dn", "br_sd", "br_spread", "br_for", "oc60", "oc20", "on20", "on60", "kq_r60", "kq_ma200", "kq_rv20", "kq_dd",
       "turn1", "vix_rel60", "vix_chg5", "fx20", "kb10_r20", "ub10_r20", "nq_ma50", "sox_ma50", "sox_r20"]
SETS = {
    "pup2만": None,
    "LR 작은 묶음": ["pup2", "pupk2", "br_up", "br_med", "oc60", "on20", "kq_r60", "turn1", "vix_chg", "gapz"],
    "LR 43+새": F43 + NEW,
    "LR 새+pup2": ["pup2", "pupk2"] + NEW + ["gapz", "kq_gap", "ks_gap", "nq_ret", "spx_ret", "vix_chg"],
    "GB 43+새": F43 + NEW,
    "Ridge 작은 묶음(수익)": ["pup2", "pupk2", "br_up", "br_med", "oc60", "on20", "kq_r60", "turn1", "vix_chg", "gapz"],
    "Ridge 43+새(수익)": F43 + NEW,
    "GBR 작은 묶음(수익)": ["pup2", "pupk2", "br_up", "br_med", "oc60", "on20", "kq_r60", "turn1", "vix_chg", "gapz"],
}


def model(name):
    if name.startswith("LR"):
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=1000)), "cls"
    if name.startswith("GB "):
        return GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.03, subsample=0.8, random_state=0), "cls"
    if name.startswith("Ridge"):
        return make_pipeline(StandardScaler(), Ridge(alpha=200.0)), "reg"
    if name.startswith("GBR"):
        return GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.03, subsample=0.8, random_state=0, loss="huber"), "reg"


P = {}
for name, keys in SETS.items():
    p = np.full(len(y), np.nan)
    if keys is None:
        p = np.array([F[d]["pup2"] for d in days])
        p[yr < 2021] = np.nan
    else:
        X = np.clip(np.nan_to_num(X_of(keys)), -60, 60)
        for Y in range(2021, 2026):
            tr, te = yr < Y, yr == Y
            m, kind = model(name)
            m.fit(X[tr], (y[tr] > 0).astype(int) if kind == "cls" else np.clip(y[tr], -8, 8))
            p[te] = m.predict_proba(X[te])[:, 1] if kind == "cls" else m.predict(X[te])
    P[name] = p
    ok = ~np.isnan(p)
    line = "%-22s AUC " % name
    aucs = []
    for Y in range(2021, 2026):
        m_ = ok & (yr == Y)
        aucs.append(roc_auc_score(y[m_] > 0, p[m_]))
    line += " ".join("%.3f" % a for a in aucs)
    for q in (0.15, 0.25, 0.35):
        tot, n, per = 0.0, 0, []
        for Y in range(2021, 2026):
            m_ = ok & (yr == Y)
            th = np.quantile(p[m_], 1 - q)          # 그해 안의 순위(채점용 어림: 그해 분포를 쓰므로 실제 규칙이 아니다)
            sel = m_ & (p >= th)
            tot += y[sel].sum()
            n += sel.sum()
            per.append(y[sel].sum())
        line += " | 위 %d%%: 합 %+.0f(%d일) 해마다 %s" % (q * 100, tot, n, " ".join("%+.0f" % v for v in per))
    print(line)

# 기본 규칙(0.58/0.5)의 같은 기간
gz = np.array([F[d]["gapz"] for d in days])
p2 = np.array([F[d]["pup2"] for d in days])
base = (p2 >= 0.58) | (gz >= 0.5)
print("기본 0.58/0.5: " + " ".join("%d %+.0f(%d일)" % (Y, y[base & (yr == Y)].sum(), (base & (yr == Y)).sum()) for Y in range(2021, 2026)))
json.dump({k: {d: (None if np.isnan(v[i]) else float(v[i])) for i, d in enumerate(days)} for k, v in P.items()},
          open(os.path.join(ROOT, "collect", "data", "day_team", "e5", "x_multi_pred.json"), "w"), ensure_ascii=False)
