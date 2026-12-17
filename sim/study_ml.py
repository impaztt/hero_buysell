"""단서를 한꺼번에 학습시켜도 방향이 예측되는가. 앞쪽 날로 배우고 뒤쪽 날로 시험한다(docs/handoff.md §4-5).
  저장소 맨 위에서: PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/study_ml.py [결과를 JSON으로 둘 폴더]
"""
import csv, json, sys
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
from sim import ticks as T
np.seterr(all="ignore")
OUT = sys.argv[1] if len(sys.argv) > 1 else None
R = {}

# ── 틱 19일: 10초마다 한 표본 ──
raw = T.load_days("collect/data", "122630")
tdays = [d for d, (_, rows) in raw.items() if not T.broken(rows)]
X, Y, E, DAY = [], {}, {}, []
HOR = (60, 300, 900)
for di, d in enumerate(tdays):
    rows = [r for r in raw[d][1] if r[1] % 5 == 0]
    t = np.array([r[0] // 10000 * 3600 + r[0] // 100 % 100 * 60 + r[0] % 100 for r in rows]); p = np.array([r[1] for r in rows], float); q = np.array([r[2] for r in rows], float)
    sign = np.sign(np.diff(p, prepend=p[0]))
    for i in range(1, len(sign)):
        if sign[i] == 0: sign[i] = sign[i - 1]
    s0 = t[0] + 60; n = t[-1] - s0 + 1; keep = t >= s0; ts, ps, qs, sg = t[keep] - s0, p[keep], q[keep], sign[keep]
    buy = np.bincount(ts, weights=qs * (sg > 0), minlength=n); sell = np.bincount(ts, weights=qs * (sg < 0), minlength=n)
    vol = np.bincount(ts, weights=qs, minlength=n); cnt = np.bincount(ts, minlength=n).astype(float); pv = np.bincount(ts, weights=qs * ps, minlength=n)
    vw = np.where(vol > 0, pv / np.maximum(vol, 1), np.nan); last = np.full(n, np.nan); last[ts] = ps
    mx = np.full(n, -np.inf); mn = np.full(n, np.inf); np.maximum.at(mx, ts, ps); np.minimum.at(mn, ts, ps)
    for arr in (vw, last):
        m = np.isnan(arr); idx = np.where(~m, np.arange(n), 0); np.maximum.accumulate(idx, out=idx); arr[:] = arr[idx]
    mx = np.where(np.isfinite(mx), mx, last); mn = np.where(np.isfinite(mn), mn, last)
    lp = np.log(vw); cs = lambda a: np.concatenate([[0.0], np.cumsum(a)])
    cb, cs_, cc, cv = cs(buy), cs(sell), cs(cnt), cs(vol)
    r1 = np.diff(lp, prepend=lp[0]); c2 = cs(r1 * r1)
    runmax = np.maximum.accumulate(mx); runmin = np.minimum.accumulate(mn)
    S = np.arange(900, n - 902, 10)
    def win(c, N): return c[S + 1] - c[S + 1 - N]
    f = [lp[S] - lp[S - 5], lp[S] - lp[S - 30], lp[S] - lp[S - 120], lp[S] - lp[S - 600]]
    for N in (5, 30, 120):
        b_, s_ = win(cb, N), win(cs_, N); f.append((b_ - s_) / np.maximum(b_ + s_, 1))
    f.append(np.sqrt(win(c2, 60) / 60)); f.append(np.sqrt(win(c2, 600) / 600))
    f.append(win(cc, 30) / (cc[-1] / n * 30)); f.append(win(cv, 30) / (cv[-1] / n * 30))
    h60 = np.array([mx[max(0, s - 3600):s + 1].max() for s in S]); l60 = np.array([mn[max(0, s - 3600):s + 1].min() for s in S])
    f.append(np.log(vw[S] / h60)); f.append(np.log(vw[S] / l60))
    f.append((vw[S] - runmin[S]) / np.maximum(runmax[S] - runmin[S], 5)); f.append(np.log(vw[S] / vw[0])); f.append((S + s0) / 3600.0)
    X.append(np.column_stack(f)); DAY.append(np.full(len(S), di))
    for M in HOR:
        Y.setdefault(M, []).append((lp[S + 1 + M] - lp[S + 1]) * 1e4)
        E.setdefault(M, []).append((mn[S + 1 + M] / mx[S + 1] - 1) * 1e4)
X = np.vstack(X); DAY = np.concatenate(DAY); names = ["직전 5초 등락", "직전 30초 등락", "직전 2분 등락", "직전 10분 등락", "체결 강도 5초", "체결 강도 30초", "체결 강도 2분", "1분 출렁임", "10분 출렁임", "체결 횟수(평소 대비)", "체결량(평소 대비)", "60분 고점 대비", "60분 저점 대비", "그날 범위 안 위치", "시가 대비", "시각"]
ok = np.isfinite(X).all(axis=1); ntr = 12
print("틱 19일 표본 %d개(10초 간격), 단서 %d가지. 앞 %d일로 배우고 뒤 %d일로 시험" % (ok.sum(), X.shape[1], ntr, len(tdays) - ntr))
R["tick"] = []
for M in HOR:
    y = np.concatenate(Y[M]); e = np.concatenate(E[M]); m = ok & np.isfinite(y) & np.isfinite(e)
    tr, te = m & (DAY < ntr), m & (DAY >= ntr)
    lab_tr, lab_te = (y[tr] > 0).astype(int), (y[te] > 0).astype(int)
    sc = StandardScaler().fit(X[tr]); lr = LogisticRegression(max_iter=500).fit(sc.transform(X[tr]), lab_tr)
    gb = HistGradientBoostingClassifier(max_depth=4, max_iter=200, learning_rate=0.05, random_state=0).fit(X[tr], lab_tr)
    out = {"M": M}
    for nm, pr_tr, pr in (("logit", lr.predict_proba(sc.transform(X[tr]))[:, 1], lr.predict_proba(sc.transform(X[te]))[:, 1]), ("gbm", gb.predict_proba(X[tr])[:, 1], gb.predict_proba(X[te])[:, 1])):
        auc_tr, auc = roc_auc_score(lab_tr, pr_tr), roc_auc_score(lab_te, pr)
        top = pr >= np.quantile(pr, 0.9); bot = pr <= np.quantile(pr, 0.1)
        out[nm] = [round(auc_tr, 3), round(auc, 3), round(float(y[te][top].mean()), 2), round(float(e[te][top].mean()), 2), round(float(y[te][bot].mean()), 2), round(float(e[te].mean()), 2), round(float((lab_te[top]).mean() * 100), 1)]
        print("  다음 %3d초, %-5s: 맞히는 힘(AUC) 배운 날 %.3f → 시험한 날 %.3f (0.5 = 동전 던지기) | 가장 자신 있게 '오른다'고 한 10%%: 맞은 비율 %.1f%%, 가운데 값 기준 %+.2fbp, 실제로 사고팔면 %+.2fbp (아무 때나 %+.2fbp, 수수료 3bp 별도)" % (M, nm, auc_tr, auc, lab_te[top].mean() * 100, y[te][top].mean(), e[te][top].mean(), e[te].mean()))
    R["tick"].append(out)
imp = gb.feature_importances_ if hasattr(gb, "feature_importances_") else None

# ── 1분봉 1년: 다음 30분·그날 남은 시간의 방향 ──
B = {}
for r in csv.DictReader(open("collect/data/kiwoom_min_122630.csv")):
    if "0900" <= r["tm"][8:12] < "1520":
        B.setdefault(r["tm"][:8], []).append((int(r["o"]), int(r["h"]), int(r["l"]), int(r["c"]), int(r["v"])))
dates = sorted(B); B = {d: np.array(B[d], float) for d in dates}
rng = np.array([(B[d][:, 1].max() - B[d][:, 2].min()) / B[d][0, 0] for d in dates])
Xb, Yb, Db = [], {30: [], 120: []}, []
for di, d in enumerate(dates):
    if di < 5: continue
    a = B[d]; c = np.log(a[:, 3]); h, l, v = a[:, 1], a[:, 2], a[:, 4]; n = len(c)
    gap = np.log(a[0, 0] / B[dates[di - 1]][-1, 3]); prev = np.log(B[dates[di - 1]][-1, 3] / B[dates[di - 1]][0, 0]); v5 = rng[di - 5:di].mean()
    for i in range(60, n - 121, 10):
        f = [c[i] - c[i - 5], c[i] - c[i - 15], c[i] - c[i - 30], c[i] - c[i - 60], c[i] - np.log(a[0, 0]), np.log(a[i, 3] / h[:i + 1].max()), np.log(a[i, 3] / l[:i + 1].min()),
             np.std(np.diff(c[i - 30:i + 1])), v[i - 5:i + 1].sum() / max(1.0, v[:i + 1].mean() * 6), gap, prev, v5, i / 60.0]
        Xb.append(f); Db.append(di)
        for M in (30, 120): Yb[M].append((c[i + M] - c[i]) * 1e4)
Xb = np.array(Xb); Db = np.array(Db); cut = dates.index(dates[len(dates) // 2])
print("\n1분봉 1년 표본 %d개(10분 간격). 앞 절반으로 배우고 뒤 절반으로 시험" % len(Xb))
R["bars"] = []
for M in (30, 120):
    y = np.array(Yb[M]); tr, te = Db < cut, Db >= cut
    gb = HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05, random_state=0).fit(Xb[tr], (y[tr] > 0).astype(int))
    pr_tr, pr = gb.predict_proba(Xb[tr])[:, 1], gb.predict_proba(Xb[te])[:, 1]
    auc_tr, auc = roc_auc_score((y[tr] > 0).astype(int), pr_tr), roc_auc_score((y[te] > 0).astype(int), pr)
    top = pr >= np.quantile(pr, 0.9); bot = pr <= np.quantile(pr, 0.1)
    print("  다음 %3d분: AUC 배운 기간 %.3f → 시험한 기간 %.3f | 가장 자신 있게 '오른다'고 한 10%%: 평균 %+.1fbp (전체 평균 %+.1fbp) | '내린다'고 한 10%%: %+.1fbp" % (M, auc_tr, auc, y[te][top].mean(), y[te].mean(), y[te][bot].mean()))
    R["bars"].append([M, round(auc_tr, 3), round(auc, 3), round(float(y[te][top].mean()), 1), round(float(y[te].mean()), 1), round(float(y[te][bot].mean()), 1)])
if OUT:
    json.dump(R, open(OUT + "/ml.json", "w"), ensure_ascii=False)
