"""e5 탐색: 국면별로 pup2 기준이 달라야 하는가, 크게 잃을 날을 미리 알 수 있는가, 시장 분위기(br_up)만으로 날을 더할 수 있는가.
2025-06-30까지만(전략 파일 아님).  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/day_strats/e5_x_regime.py
"""
import json
import os
import warnings

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
F = json.load(open(os.path.join(ROOT, "collect", "data", "day_team", "e5", "feat_20250630.json")))
days = [d for d in sorted(F) if "20200101" <= d <= "20250630" and F[d].get("n_B") is not None and F[d].get("pup2") is not None]
g = lambda k: np.array([F[d].get(k) if F[d].get(k) is not None else np.nan for d in days], float)
y, yr, p2, gz = g("n_B"), np.array([int(d[:4]) for d in days]), g("pup2"), g("gapz")
base = (p2 >= 0.58) | (gz >= 0.5)


def t(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else 0.0


def yrs(sel):
    return " ".join("%d %+.0f(%d)" % (Y, y[sel & (yr == Y)].sum(), (sel & (yr == Y)).sum()) for Y in range(2020, 2026))


print("== 국면별 pup2 칸 평균(n일, 해마다 합) ==")
for rk, lab, cut in (("kq_ma60", "코스닥 60일 평균", 0.0), ("kq_rv20", "코스닥 20일 출렁임", None), ("vix", "VIX", 20.0), ("fx20", "환율 20일", 0.0),
                     ("kb10_r20", "국고채10년 20일(+ 금리 하락)", 0.0), ("oc60", "233740 장중 60일 평균", None), ("br_up", "아침 분위기", None)):
    x = g(rk)
    c = np.nanmedian(x) if cut is None else cut
    for side, m in (("≥", x >= c), ("<", x < c)):
        parts = []
        for lo_, hi_ in ((0, 0.5), (0.5, 0.55), (0.55, 0.58), (0.58, 1.1)):
            s = m & (p2 >= lo_) & (p2 < hi_)
            parts.append("%.2f~%.2f %+.2f(%d,t%.1f)" % (lo_, hi_, y[s].mean() if s.sum() else 0, s.sum(), t(y[s])))
        print("  %-26s %s %.2f | %s | 기본 날 %s" % (lab, side, c, " ".join(parts), yrs(m & base)))

print("\n== 아침 분위기 br_up 칸(기본 아닌 날 / 기본 날) ==")
bu = g("br_up")
for lo_, hi_ in ((0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)):
    s = (bu >= lo_) & (bu < hi_)
    print("  %.1f~%.1f  아닌 날 %4d일 %+.3f(t %.1f) [%s] | 기본 날 %3d일 %+.3f(t %.1f)" % (lo_, hi_, (s & ~base).sum(), y[s & ~base].mean(), t(y[s & ~base]), yrs(s & ~base),
                                                                           (s & base).sum(), y[s & base].mean() if (s & base).sum() else 0, t(y[s & base])))
print("\n== pup2 × br_up (기본 아닌 날) ==")
for a_ in (0.50, 0.52, 0.55):
    for b_ in (0.5, 0.6, 0.7):
        s = ~base & (p2 >= a_) & (bu >= b_)
        print("  pup2≥%.2f · br_up≥%.1f: %3d일 평균 %+.3f(t %.1f) [%s]" % (a_, b_, s.sum(), y[s].mean() if s.sum() else 0, t(y[s]), yrs(s)))

print("\n== 크게 잃을 날(−2% 밑) 가려내기: 해마다 앞의 해로 배움 ==")
K = ["f%02d" % k for k in range(43)] + ["br_up", "br_med", "br_dn", "br_sd", "br_spread", "oc60", "on20", "kq_r60", "kq_rv20", "vix_rel60", "turn1"]
X = np.clip(np.nan_to_num(np.array([[F[d].get(k) if F[d].get(k) is not None else 0.0 for k in K] for d in days], float)), -60, 60)
pr = np.full(len(y), np.nan)
for Y in range(2021, 2026):
    tr, te = (yr < Y), yr == Y
    m = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=1000)).fit(X[tr], (y[tr] < -2).astype(int))
    pr[te] = m.predict_proba(X[te])[:, 1]
ok = ~np.isnan(pr)
print("  AUC(−2%% 밑) %.3f, 기본 날 안에서 %.3f" % (roc_auc_score(y[ok] < -2, pr[ok]), roc_auc_score(y[ok & base] < -2, pr[ok & base])))
for q in (0.1, 0.2, 0.3):
    th = np.nanquantile(pr[ok & base], 1 - q)
    drop = ok & base & (pr >= th)
    keep = ok & base & (pr < th)
    print("  기본 날 중 위험 위 %d%% 빼면: 뺀 %d일 합 %+.0f(평균 %+.2f) · 남은 %d일 합 %+.0f" % (q * 100, drop.sum(), y[drop].sum(), y[drop].mean(), keep.sum(), y[keep].sum()))
for q in (0.3, 0.5, 0.7):
    th = np.nanquantile(pr[ok], q)
    s = ok & ~base & (pr <= th)
    print("  기본 아닌 날 중 위험 아래 %d%%만 사면: %d일 평균 %+.3f(t %.1f)" % (q * 100, s.sum(), y[s].mean(), t(y[s])))
