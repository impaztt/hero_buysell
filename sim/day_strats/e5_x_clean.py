"""e5 탐색: 아침 분위기(br_*)를 뺀 깨끗한 재료만으로 — pup2에 국면 재료를 쌓는 작은 모델, 종목 묶음 모델. 2025-06-30까지만."""
import json, os, warnings, math
import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
F = json.load(open(os.path.join(ROOT, "collect", "data", "day_team", "e5", "feat_20250630.json")))
P = json.load(open(os.path.join(ROOT, "collect", "data", "day_team", "e5", "pred_20250630.json")))
days = [d for d in sorted(F) if "20170101" <= d <= "20250630" and F[d].get("pup2") is not None and F[d].get("oc60") is not None and F[d].get("kq_r60") is not None]
g = lambda k: np.array([F[d].get(k) if F[d].get(k) is not None else np.nan for d in days], float)
y, yr = g("n_B"), np.array([int(d[:4]) for d in days])
def t(x):
    x = np.asarray(x, float); return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else 0.0
base = (g("pup2") >= 0.58) | (g("gapz") >= 0.5)
def yrs(sel, yy=y):
    return " ".join("%d %+.0f(%d)" % (Y, np.nansum(yy[sel & (yr == Y)]), (sel & (yr == Y)).sum()) for Y in range(2021, 2026))
print("기본: " + yrs(base))
SETS = {"pup2+국면 LR": ["pup2", "pupk2", "oc60", "on20", "kq_r60", "turn1", "vix_chg", "gapz", "kq_rv20", "kb10_r20"],
        "pup2+국면 Ridge": ["pup2", "pupk2", "oc60", "on20", "kq_r60", "turn1", "vix_chg", "gapz", "kq_rv20", "kb10_r20"],
        "pup2만 LR": ["pup2"]}
for name, keys in SETS.items():
    X = np.clip(np.nan_to_num(np.array([[F[d].get(k) if F[d].get(k) is not None else 0.0 for k in keys] for d in days], float)), -60, 60)
    p = np.full(len(y), np.nan)
    for Y in range(2021, 2026):
        tr, te = (yr < Y) & (yr >= 2017), yr == Y
        if "LR" in name:
            m = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=1000)).fit(X[tr], (y[tr] > 0).astype(int)); p[te] = m.predict_proba(X[te])[:, 1]
        else:
            m = make_pipeline(StandardScaler(), Ridge(alpha=200.0)).fit(X[tr], np.clip(y[tr], -8, 8)); p[te] = m.predict(X[te])
    ok = ~np.isnan(p)
    print("%-18s AUC %s" % (name, " ".join("%.3f" % roc_auc_score(y[ok & (yr == Y)] > 0, p[ok & (yr == Y)]) for Y in range(2021, 2026))))
    for q in (0.15, 0.25):
        sel = np.zeros(len(y), bool)
        for Y in range(2021, 2026):
            m_ = ok & (yr == Y); sel |= m_ & (p >= np.quantile(p[m_], 1 - q))
        print("   위 %d%%: %s | 합 %+.0f" % (q * 100, yrs(sel), y[sel].sum()))
        print("   기본 or 위 %d%%: %s | 합 %+.0f" % (q * 100, yrs(sel | base), y[sel | base].sum()))
p2 = g("pup2"); print("pup2 AUC " + " ".join("%.3f" % roc_auc_score(y[yr == Y] > 0, p2[yr == Y]) for Y in range(2021, 2026)))
# 종목 묶음(깨끗한 판): 233740 쪽이 쉬는 날 다른 종목
for code in ("122630", "091160", "069500"):
    yy = g("n_" + code); pr = np.array([P["ridge_%s_nb" % code].get(d, np.nan) for d in days])
    for c in (0.3, 0.5, 0.7):
        s = ~np.isnan(pr) & (pr > c) & ~np.isnan(yy)
        s2 = s & ~base
        print("%s_nb > %.1f: %d일 평균 %+.3f t %.1f [%s] | 기본이 쉬는 날만 %d일 %+.3f t %.1f [%s]" % (code, c, s.sum(), np.nanmean(yy[s]), t(yy[s]), yrs(s, yy), s2.sum(), np.nanmean(yy[s2]), t(yy[s2]), yrs(s2, yy)))
pr = np.array([P["ridge_nb"].get(d, np.nan) for d in days])
for c in (0.4, 0.7, 1.0):
    s = ~np.isnan(pr) & (pr > c)
    print("ridge_nb > %.1f: %d일 %+.3f t %.1f [%s] | 기본이 쉬는 날만 %d일 %+.3f t %.1f [%s]" % (c, s.sum(), y[s].mean(), t(y[s]), yrs(s), (s & ~base).sum(), y[s & ~base].mean(), t(y[s & ~base]), yrs(s & ~base)))
