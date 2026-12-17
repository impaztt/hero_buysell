"""거래량·흐름 패턴이 그 뒤 움직임을 가리는가, 밤사이 보유는 얼마나 위험한가(1분봉 1년 + 틱 19일). docs/handoff.md §4-6.
  저장소 맨 위에서: PYTHONPATH=. uv run --with numpy python sim/study_flow.py [결과를 JSON으로 둘 폴더]
"""
import csv, json, sys
import numpy as np
from sim import ticks as T
np.seterr(all="ignore")
OUT = sys.argv[1] if len(sys.argv) > 1 else None
R = {}

def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else 0.0

B = {}
for r in csv.DictReader(open("collect/data/kiwoom_min_122630.csv")):
    if "0900" <= r["tm"][8:12] < "1520":
        B.setdefault(r["tm"][:8], []).append((int(r["o"]), int(r["h"]), int(r["l"]), int(r["c"]), int(r["v"])))
dates = sorted(B); B = {d: np.array(B[d], float) for d in dates}; half = len(dates) // 2

# ── A. 거래량과 흐름 (1분봉 1년) ──
rows = []      # (날 번호, vr, r5, r15, r30, 30분 고점 돌파, 30분 저점 이탈, vwap 대비, fwd5, fwd15, fwd30, fwd_close)
for di, d in enumerate(dates):
    a = B[d]; o, h, l, c, v = a.T; n = len(c); lc = np.log(c)
    cv = np.concatenate([[0], np.cumsum(v)]); cpv = np.concatenate([[0], np.cumsum(v * (h + l + c) / 3)])
    for i in range(65, n - 31, 5):
        v5 = cv[i + 1] - cv[i - 4]; base = (cv[i - 4] - cv[i - 64]) / 12.0       # 직전 60분의 5분 평균 거래량
        vr = v5 / base if base > 0 else np.nan
        vw = cpv[i + 1] / cv[i + 1] if cv[i + 1] > 0 else c[i]
        rows.append((di, vr, (lc[i] - lc[i - 5]) * 100, (lc[i] - lc[i - 15]) * 100, (lc[i] - lc[i - 30]) * 100,
                     c[i] > h[i - 30:i].max(), c[i] < l[i - 30:i].min(), (c[i] / vw - 1) * 100,
                     (lc[i + 5] - lc[i]) * 1e4, (lc[i + 15] - lc[i]) * 1e4, (lc[i + 30] - lc[i]) * 1e4, (lc[-1] - lc[i]) * 1e4))
A = np.array(rows, float); A = A[np.isfinite(A).all(axis=1)]
day, vr, r5, r15, r30, brk, bdn, vwd = A[:, 0], A[:, 1], A[:, 2], A[:, 3], A[:, 4], A[:, 5] > 0, A[:, 6] > 0, A[:, 7]
F = {"5분": A[:, 8], "15분": A[:, 9], "30분": A[:, 10]}
print("1분봉 1년, 5분마다 한 표본: %d개. 거래량 배수 = 직전 5분 거래량 ÷ 그 앞 60분의 5분 평균" % len(A))

def by_day(mask, y):
    """표본을 그대로 합쳐 평균을 내고(날마다 평균을 낸 뒤 다시 평균하면, 조건에 잠깐만 든 날 = 곧 뒤집힌 날이 과하게 반영된다),
    오차는 날 단위로 묶어 잰다(같은 날 안의 표본은 서로 닮았다)."""
    nd_all = int(day.max()) + 1
    S = np.bincount(day[mask].astype(int), weights=y[mask], minlength=nd_all); N = np.bincount(day[mask].astype(int), minlength=nd_all).astype(float)
    g = (N > 0).sum(); mu = S.sum() / max(1.0, N.sum())
    se = np.sqrt(((S - mu * N) ** 2).sum() * g / max(1, g - 1)) / max(1.0, N.sum())
    h1 = S[:half].sum() / max(1.0, N[:half].sum()); h2 = S[half:].sum() / max(1.0, N[half:].sum())
    return mu, (mu / se if se > 0 else 0.0), int(N.sum()), int(g), h1, h2

pats = [
 ("전체(비교 기준)", np.ones(len(A), bool)),
 ("거래량 2배↑ + 5분에 0.3%↑ 상승", (vr >= 2) & (r5 >= 0.3)),
 ("거래량 2배↑ + 5분에 0.3%↑ 하락", (vr >= 2) & (r5 <= -0.3)),
 ("거래량 3배↑ + 5분에 0.8%↑ 급락(투매)", (vr >= 3) & (r5 <= -0.8)),
 ("거래량 3배↑ + 5분에 0.8%↑ 급등", (vr >= 3) & (r5 >= 0.8)),
 ("30분 고점 돌파 + 거래량 1.5배↑", brk & (vr >= 1.5)),
 ("30분 고점 돌파 + 거래량 평소 이하", brk & (vr < 1.0)),
 ("30분 저점 이탈 + 거래량 1.5배↑", bdn & (vr >= 1.5)),
 ("30분 저점 이탈 + 거래량 평소 이하", bdn & (vr < 1.0)),
 ("거래량 줄며(0.7배↓) 15분 눌림, 평균가 위", (vr <= 0.7) & (r15 <= -0.3) & (vwd > 0)),
 ("거래량 2배↑ 인데 값은 제자리(±0.1%)", (vr >= 2) & (np.abs(r5) <= 0.1)),
 ("30분 상승(0.5%↑) + 거래량 1.5배↑", (r30 >= 0.5) & (vr >= 1.5)),
 ("30분 하락(0.5%↑) + 거래량 1.5배↑", (r30 <= -0.5) & (vr >= 1.5)),
 ("그날 평균가(VWAP)보다 위", vwd > 0),
 ("그날 평균가(VWAP)보다 아래", vwd < 0),
]
print("패턴                                   | 다음 5분 bp(t) | 다음 15분 bp(t) | 다음 30분 bp(t) [앞 절반 / 뒤 절반] | 횟수(날)")
R["pat"] = []
for name, m in pats:
    cells = []; rec = {"name": name}
    for k, y in F.items():
        mu, t_, n_, nd, h1, h2 = by_day(m, y); cells.append("%+6.1f(%+4.1f)" % (mu, t_)); rec[k] = [round(mu, 1), round(t_, 2), round(float(h1), 1), round(float(h2), 1)]
    rec["n"] = [n_, nd]; R["pat"].append(rec)
    print("%-36s | %s | %s | %s [%+6.1f / %+6.1f] | %5d(%3d)" % (name, cells[0], cells[1], cells[2], rec["30분"][2], rec["30분"][3], n_, nd))
print("\n직전 5분 등락(5단계) × 거래량 배수(3단계) → 다음 15분 평균 bp (t)")
q = np.quantile(r5, [0.1, 0.3, 0.7, 0.9]); rb = np.digitize(r5, q); vb = np.digitize(vr, [0.8, 1.5])
labs = ["크게 내림", "내림", "보합", "오름", "크게 오름"]; R["grid"] = []
print("              거래량 적음(0.8배↓)   보통            많음(1.5배↑)")
for i in range(5):
    line = []
    for j in range(3):
        m = (rb == i) & (vb == j); mu, t_, n_, nd, _, _ = by_day(m, F["15분"]); line.append("%+6.1f(%+4.1f, %5d)" % (mu, t_, n_)); R["grid"].append([i, j, round(mu, 1), round(t_, 2), n_])
    print("  %-8s  %s" % (labs[i], "  ".join(line)))

# ── A2. 큰 체결과 거래량 폭발 (틱 19일) ──
raw = T.load_days("collect/data", "122630"); tdays = [d for d, (_, rows_) in raw.items() if not T.broken(rows_)]
acc = {k: [] for k in ("big_buy", "big_sell", "burst_up", "burst_dn", "all")}
for d in tdays:
    rr = [r for r in raw[d][1] if r[1] % 5 == 0]
    t = np.array([r[0] // 10000 * 3600 + r[0] // 100 % 100 * 60 + r[0] % 100 for r in rr]); p = np.array([r[1] for r in rr], float); q_ = np.array([r[2] for r in rr], float)
    sign = np.sign(np.diff(p, prepend=p[0]))
    for i in range(1, len(sign)):
        if sign[i] == 0: sign[i] = sign[i - 1]
    s0 = t[0] + 60; n = t[-1] - s0 + 1; keep = t >= s0; ts, ps, qs, sg = t[keep] - s0, p[keep], q_[keep], sign[keep]
    vol = np.bincount(ts, weights=qs, minlength=n); pv = np.bincount(ts, weights=qs * ps, minlength=n); sv = np.bincount(ts, weights=qs * sg, minlength=n)
    vw = np.where(vol > 0, pv / np.maximum(vol, 1), np.nan); m_ = np.isnan(vw); idx = np.where(~m_, np.arange(n), 0); np.maximum.accumulate(idx, out=idx); vw = vw[idx]
    mx = np.full(n, -np.inf); mn = np.full(n, np.inf); np.maximum.at(mx, ts, ps); np.minimum.at(mn, ts, ps); mx = np.where(np.isfinite(mx), mx, vw); mn = np.where(np.isfinite(mn), mn, vw)
    big = np.quantile(qs, 0.999)
    bq = np.zeros(n); np.maximum.at(bq, ts, np.where(qs >= big, qs * sg, 0)); bqn = np.zeros(n); np.minimum.at(bqn, ts, np.where(qs >= big, qs * sg, 0))
    avg = vol.mean(); S = np.arange(60, n - 125)
    def fw(s_, M): return (vw[s_ + 1 + M] / vw[s_ + 1] - 1) * 1e4, (mn[s_ + 1 + M] / mx[s_ + 1] - 1) * 1e4
    for key, mask in (("big_buy", bq[S] > 0), ("big_sell", bqn[S] < 0), ("burst_up", (vol[S] >= 10 * avg) & (sv[S] > 0.5 * vol[S])), ("burst_dn", (vol[S] >= 10 * avg) & (sv[S] < -0.5 * vol[S])), ("all", np.ones(len(S), bool))):
        s_ = S[mask]
        acc[key].append(np.column_stack([np.concatenate(fw(s_, 30)).reshape(2, -1).T, np.concatenate(fw(s_, 120)).reshape(2, -1).T]))
print("\n틱 19일: 큰 체결(그날 상위 0.1%% 크기)과 거래량 폭발(1초 거래량이 평균의 10배↑) 뒤. 가운데 값 기준 bp / 실제로 사고팔면 bp(수수료 전)")
R["tick"] = []
for key, nm in (("big_buy", "큰 체결이 오르며 찍힘"), ("big_sell", "큰 체결이 내리며 찍힘"), ("burst_up", "거래량 폭발 + 오르는 체결 위주"), ("burst_dn", "거래량 폭발 + 내리는 체결 위주"), ("all", "아무 때나")):
    X = np.vstack(acc[key]); X = X[np.isfinite(X).all(axis=1)]
    print("  %-24s 다음 30초 %+5.2f / %+5.2f | 다음 2분 %+5.2f / %+5.2f | %d번" % (nm, X[:, 0].mean(), X[:, 1].mean(), X[:, 2].mean(), X[:, 3].mean(), len(X)))
    R["tick"].append([nm, round(float(X[:, 0].mean()), 2), round(float(X[:, 1].mean()), 2), round(float(X[:, 2].mean()), 2), round(float(X[:, 3].mean()), 2), int(len(X))])

# ── B. 밤사이 보유의 위험과 '상승장' 조건 ──
O = np.array([B[d][0, 0] for d in dates]); C = np.array([B[d][-1, 3] for d in dates])
night = (O[1:] / C[:-1] - 1) * 100; dayr = (C / O - 1) * 100
print("\n밤(15:20 → 다음 날 9:00)과 낮(9:00 → 15:20)의 하루 등락(%%), %d일" % len(night))
for nm, x in (("밤", night), ("낮", dayr[1:])):
    print("  %s: 평균 %+.2f, 표준편차 %.2f, 가장 나쁜 5번 %s, 가장 좋은 3번 %s, −5%% 이하 %d번, −10%% 이하 %d번" % (nm, x.mean(), x.std(ddof=1), np.round(np.sort(x)[:5], 1).tolist(), np.round(np.sort(x)[-3:], 1).tolist(), (x <= -5).sum(), (x <= -10).sum()))
R["night"] = {"mean": round(float(night.mean()), 3), "sd": round(float(night.std(ddof=1)), 2), "worst": np.round(np.sort(night)[:5], 1).tolist(), "le5": int((night <= -5).sum()), "le10": int((night <= -10).sum()),
              "day_sd": round(float(dayr.std(ddof=1)), 2), "day_worst": np.round(np.sort(dayr)[:5], 1).tolist(), "day_le5": int((dayr <= -5).sum())}
ma = lambda k: np.array([C[max(0, i - k + 1):i + 1].mean() for i in range(len(C))])
conds = [
 ("조건 없이 매일 밤 보유", np.ones(len(night), bool)),
 ("그날 낮이 오른 날만", dayr[:-1] > 0),
 ("그날 낮이 내린 날만", dayr[:-1] <= 0),
 ("종가가 5일 평균 위인 날만", C[:-1] > ma(5)[:-1]),
 ("종가가 20일 평균 위인 날만", C[:-1] > ma(20)[:-1]),
 ("5일 평균 위 + 그날 낮이 오른 날", (C[:-1] > ma(5)[:-1]) & (dayr[:-1] > 0)),
 ("20일 평균 위 + 5일 평균 위 + 그날 오름", (C[:-1] > ma(20)[:-1]) & (C[:-1] > ma(5)[:-1]) & (dayr[:-1] > 0)),
 ("마지막 30분이 오른 날만", np.array([B[d][-1, 3] > B[d][-31, 3] for d in dates[:-1]])),
 ("종가가 그날 고가에서 1% 안쪽인 날만", np.array([B[d][-1, 3] >= B[d][:, 1].max() * 0.99 for d in dates[:-1]])),
]
hn = len(night) // 2
print("밤 보유 조건                              | 밤 수 | 평균 %% (t) | 합 %% | 가장 나쁜 밤 | 최대 낙폭 | 앞 절반 합 / 뒤 절반 합")
R["cond"] = []
for name, m in conds:
    x = night[m]; cum = np.cumsum(np.where(m, np.log(1 + night / 100) * 100, 0)); dd = float((cum - np.maximum.accumulate(cum)).min())
    lg = np.log(1 + night / 100) * 100; s1, s2 = float(lg[:hn][m[:hn]].sum()), float(lg[hn:][m[hn:]].sum())
    print("%-36s | %4d | %+5.2f (%+4.1f) | %+7.1f | %+6.1f | %+7.1f | %+7.1f / %+7.1f" % (name, m.sum(), x.mean(), tstat(x), lg[m].sum(), x.min(), dd, s1, s2))
    R["cond"].append([name, int(m.sum()), round(float(x.mean()), 2), round(tstat(x), 2), round(float(lg[m].sum()), 1), round(float(x.min()), 1), round(dd, 1), round(s1, 1), round(s2, 1)])
if OUT: json.dump(R, open(OUT + "/study2.json", "w"), ensure_ascii=False)
