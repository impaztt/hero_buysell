"""RSI가 내려간 자리가 타점인가(1분봉 1년). docs/handoff.md §4-8.
  저장소 맨 위에서: PYTHONPATH=. uv run --with numpy python sim/study_rsi.py [결과를 JSON으로 둘 폴더]
"""
import csv, json, sys
import numpy as np
np.seterr(all="ignore")
OUT = sys.argv[1] if len(sys.argv) > 1 else None
B = {}
for r in csv.DictReader(open("collect/data/kiwoom_min_122630.csv")):
    if "0900" <= r["tm"][8:12] < "1520":
        B.setdefault(r["tm"][:8], []).append((int(r["h"]), int(r["l"]), int(r["c"])))
dates = sorted(B); B = {d: np.array(B[d], float) for d in dates}; half = len(dates) // 2

def rsi(c, n=14):
    d = np.diff(c); up = np.where(d > 0, d, 0.0); dn = np.where(d < 0, -d, 0.0); out = np.full(len(c), np.nan)
    if len(d) < n: return out
    au, ad = up[:n].mean(), dn[:n].mean(); out[n] = 100 - 100 / (1 + au / ad) if ad > 0 else 100.0
    for i in range(n, len(d)):
        au, ad = (au * (n - 1) + up[i]) / n, (ad * (n - 1) + dn[i]) / n
        out[i + 1] = 100 - 100 / (1 + au / ad) if ad > 0 else 100.0
    return out

def pooled(vals_by_day):
    """날마다 (합, 개수) → 합친 평균과 날 단위로 묶은 t"""
    S = np.array([v.sum() for v in vals_by_day]); N = np.array([len(v) for v in vals_by_day], float); g = (N > 0).sum()
    if N.sum() == 0: return np.nan, 0.0, 0
    mu = S.sum() / N.sum(); se = np.sqrt(((S - mu * N) ** 2).sum() * g / max(1, g - 1)) / N.sum()
    return mu, (mu / se if se > 0 else 0.0), int(N.sum())

R = []
print("RSI(14)가 기준 아래로 내려간 순간 / 기준 위로 되돌아온 순간에 샀을 때. 다음 5·15·30·60분 평균 bp (t), 위로 0.5%% 먼저 갈 확률")
print("봉   기준  시점          | 횟수(날) | 다음 5분      | 15분          | 30분          | 60분          | +0.5%% 먼저 | 앞 절반 / 뒤 절반(30분)")
for tf in (1, 3, 5):
    for th in (30, 25, 20, 15):
        for mode in ("내려감", "되돌아옴"):
            fw = {5: [], 15: [], 30: [], 60: []}; ups = dns = 0; h1 = []; h2 = []
            for di, d in enumerate(dates):
                a = B[d]; h, l, c = a[:, 0], a[:, 1], a[:, 2]; n = len(c)
                idx = np.arange(tf - 1, n, tf); r_ = rsi(c[idx])
                ev = []
                for k in range(1, len(idx)):
                    if np.isnan(r_[k - 1]) or np.isnan(r_[k]): continue
                    if mode == "내려감" and r_[k - 1] > th >= r_[k]: ev.append(idx[k])
                    if mode == "되돌아옴" and r_[k - 1] <= th < r_[k]: ev.append(idx[k])
                per = {M: [] for M in fw}
                for i in ev:
                    for M in fw:
                        if i + M < n: per[M].append((np.log(c[i + M]) - np.log(c[i])) * 1e4)
                    up = np.nonzero(h[i + 1:] >= c[i] * 1.005)[0]; dn = np.nonzero(l[i + 1:] <= c[i] * 0.995)[0]
                    u = up[0] if len(up) else 10 ** 9; dd = dn[0] if len(dn) else 10 ** 9
                    if u < dd: ups += 1
                    elif dd < u: dns += 1
                for M in fw: fw[M].append(np.array(per[M]))
                (h1 if di < half else h2).append(np.array(per[30]))
            cells = []
            rec = {"tf": tf, "th": th, "mode": mode}
            for M in (5, 15, 30, 60):
                mu, t_, n_ = pooled(fw[M]); cells.append("%+6.1f(%+4.1f)" % (mu, t_)); rec[str(M)] = [round(float(mu), 1), round(float(t_), 2), n_]
            m1 = pooled(h1)[0]; m2 = pooled(h2)[0]; pu = ups / max(1, ups + dns) * 100
            rec.update(n=pooled(fw[5])[2], days=int(sum(1 for v in fw[5] if len(v))), pup=round(pu, 1), nb=ups + dns, h1=round(float(m1), 1), h2=round(float(m2), 1)); R.append(rec)
            print("%d분  %2d   %-6s | %5d(%3d) | %s | %s | %s | %s | %5.1f%% (%d) | %+6.1f / %+6.1f" % (tf, th, mode, rec["n"], rec["days"], cells[0], cells[1], cells[2], cells[3], pu, ups + dns, m1, m2))
if OUT: json.dump(R, open(OUT + "/rsi.json", "w"), ensure_ascii=False)
