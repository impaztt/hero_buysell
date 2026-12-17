"""여러 각도의 통계: 이 종목에 쓸 수 있는 단서가 있는가(밤/낮, 시간대, 직전 등락, 떨어진 뒤 반등, 하루 단위 단서, 체결 강도).
결과와 읽는 법은 docs/handoff.md §4-5. numpy가 필요하다.
  저장소 맨 위에서: PYTHONPATH=. uv run --with numpy python sim/study.py [결과를 JSON으로 둘 폴더]
"""
import csv
import json
import sys

import numpy as np

from sim import ticks as T

OUT = sys.argv[1] if len(sys.argv) > 1 else None
R = {}          # 그림·보고용 결과
np.seterr(all="ignore")


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else 0.0


# ── 자료 ──
B = {}
for r in csv.DictReader(open("collect/data/kiwoom_min_122630.csv")):
    if "0900" <= r["tm"][8:12] < "1520":
        B.setdefault(r["tm"][:8], []).append((int(r["tm"][8:10]) * 60 + int(r["tm"][10:12]), int(r["o"]), int(r["h"]), int(r["l"]), int(r["c"]), int(r["v"])))
dates = sorted(B)
B = {d: np.array(B[d], float) for d in dates}
print("1분봉 %d거래일 (%s ~ %s)" % (len(dates), dates[0], dates[-1]))
O = np.array([B[d][0, 1] for d in dates])
C = np.array([B[d][-1, 4] for d in dates])
half = len(dates) // 2

# ── S1. 밤과 낮 ──
night = np.log(O[1:] / C[:-1]) * 100
day = np.log(C / O) * 100
print("\n[S1] 밤(전날 15:20 → 오늘 9:00)과 낮(9:00 → 15:20). 로그 수익률 합(%)")
for nm, sl in (("1년 전체", slice(None)), ("앞 절반", slice(0, half)), ("뒤 절반", slice(half, None))):
    n_, d_ = night[sl], day[1:][sl]
    print("  %-7s 밤 합 %+7.1f (하루 평균 %+.2f, t=%+.1f, 오른 날 %.0f%%) | 낮 합 %+7.1f (하루 평균 %+.2f, t=%+.1f, 오른 날 %.0f%%)" % (
        nm, n_.sum(), n_.mean(), tstat(n_), (n_ > 0).mean() * 100, d_.sum(), d_.mean(), tstat(d_), (d_ > 0).mean() * 100))
R["s1"] = {"dates": dates[1:], "night": np.round(night, 3).tolist(), "day": np.round(day[1:], 3).tolist()}
last19 = slice(-19, None)
print("  최근 19일: 밤 합 %+.1f, 낮 합 %+.1f" % (night[last19].sum(), day[last19].sum()))

# ── S5. 시간대 ──
full = [d for d in dates if len(B[d]) >= 370 and B[d][0, 0] == 540]
paths = np.array([np.log(B[d][:370, 4] / B[d][0, 1]) * 100 for d in full])       # 시가 대비 누적(%)
mean_path = paths.mean(axis=0)
ret1 = np.diff(np.concatenate([np.zeros((len(full), 1)), paths], axis=1), axis=1)   # 1분 수익률(%)
print("\n[S5] 시간대별 평균 등락(%%, %d일). 30분 구간" % len(full))
R["s5"] = {"path": np.round(mean_path, 4).tolist(), "buckets": []}
for a in range(0, 370, 30):
    seg = ret1[:, a:a + 30].sum(axis=1)
    lab = "%02d:%02d" % ((540 + a) // 60, (540 + a) % 60)
    absv = np.abs(ret1[:, a:a + 30]).mean() * 100
    print("  %s~  평균 %+.3f%% (t=%+.1f), 오른 날 %.0f%%, 1분 평균 움직임 %.1fbp" % (lab, seg.mean(), tstat(seg), (seg > 0).mean() * 100, absv))
    R["s5"]["buckets"].append([lab, round(float(seg.mean()), 4), round(tstat(seg), 2), round(float(absv), 2)])

# ── S2. 직전 움직임 → 다음 움직임 (1분봉) ──
print("\n[S2] 직전 h분 등락과 다음 h분 등락의 관계(겹치지 않는 구간). bp = 0.01%")
R["s2"] = []
for h in (1, 2, 5, 10, 15, 30, 60):
    past, fut = [], []
    for d in dates:
        c = np.log(B[d][:, 4])
        idx = np.arange(h, len(c) - h, h)
        past.append(c[idx] - c[idx - h])
        fut.append(c[idx + h] - c[idx])
    past, fut = np.concatenate(past) * 1e4, np.concatenate(fut) * 1e4
    corr = float(np.corrcoef(past, fut)[0, 1])
    lo, hi = np.quantile(past, [0.1, 0.9])
    fl, fh = fut[past <= lo], fut[past >= hi]
    print("  h=%2d분  상관 %+.3f (n=%d) | 직전에 가장 많이 내린 10%% (평균 %+.0fbp) 뒤 %+.1fbp (t=%+.1f) | 가장 많이 오른 10%% (평균 %+.0fbp) 뒤 %+.1fbp (t=%+.1f)" % (
        h, corr, len(past), past[past <= lo].mean(), fl.mean(), tstat(fl), past[past >= hi].mean(), fh.mean(), tstat(fh)))
    R["s2"].append([h, round(corr, 4), round(float(fl.mean()), 2), round(tstat(fl), 2), round(float(fh.mean()), 2), round(tstat(fh), 2), int(len(past))])

# ── S3. 떨어진 뒤 반등하는가 (물타기의 전제) ──
print("\n[S3] 최근 60분 고점에서 D%% 내려온 순간 사면: 위로 b%% 먼저 / 아래로 b%% 먼저 (b = D/2). 비교: 아무 때나 샀을 때")
vol_rng = np.array([(B[d][:, 2].max() - B[d][:, 3].min()) / B[d][0, 1] * 100 for d in dates])
vol5 = np.array([vol_rng[max(0, i - 5):i].mean() if i else np.nan for i in range(len(dates))])
vmed = np.nanmedian(vol5)


def barrier(h, l, c, i, b):
    """i번째 봉 종가에 산 뒤: +b 먼저면 1, −b 먼저면 −1, 같은 봉에서 둘 다면 0, 장 끝까지 안 닿으면 None(그때의 수익률을 같이 돌려준다)"""
    p0 = c[i]
    up = np.nonzero(h[i + 1:] >= p0 * (1 + b))[0]
    dn = np.nonzero(l[i + 1:] <= p0 * (1 - b))[0]
    u = up[0] if len(up) else 10 ** 9
    dd = dn[0] if len(dn) else 10 ** 9
    if u == dd == 10 ** 9:
        return None, c[-1] / p0 - 1
    return (1 if u < dd else -1 if dd < u else 0), None


R["s3"] = []
for D in (0.5, 1.0, 2.0, 3.0, 5.0):
    b = D / 200.0
    ev = {"all": [], "fast": [], "slow": [], "am": [], "pm": [], "calm": [], "wild": []}
    base = []
    fwd30 = []
    for di, d in enumerate(dates):
        a = B[d]
        h, l, c = a[:, 2], a[:, 3], a[:, 4]
        n = len(c)
        armed = True
        for i in range(5, n - 5):
            j0 = max(0, i - 60)
            k = j0 + int(np.argmax(h[j0:i + 1]))
            dd = (h[k] - c[i]) / h[k] * 100
            if i % 15 == 0:
                base.append(barrier(h, l, c, i, b)[0])
            if armed and dd >= D:
                res, _ = barrier(h, l, c, i, b)
                tags = ["all", "fast" if i - k <= 10 else "slow", "am" if a[i, 0] < 12 * 60 else "pm"]
                if not np.isnan(vol5[di]):
                    tags.append("wild" if vol5[di] > vmed else "calm")
                for tg in tags:
                    ev[tg].append(res)
                fwd30.append((c[min(n - 1, i + 30)] / c[i] - 1) * 1e4)
                armed = False
            elif not armed and dd < D / 2:
                armed = True

    def rate(v):
        u, dn_ = sum(1 for x in v if x == 1), sum(1 for x in v if x == -1)
        return (u / (u + dn_) * 100 if u + dn_ else float("nan")), u + dn_, len(v)
    pa, na, ta = rate(ev["all"])
    pb, nb, tb = rate(base)
    se = np.sqrt(pa * (100 - pa) / max(1, na))
    row = {"D": D, "all": [round(pa, 1), na], "base": [round(pb, 1), nb], "se": round(float(se), 1), "fwd30": round(float(np.mean(fwd30)), 1) if fwd30 else None, "fwd30_t": round(tstat(fwd30), 2)}
    parts = []
    for tg, nm in (("fast", "빠르게(10분 안)"), ("slow", "천천히"), ("am", "오전"), ("pm", "오후"), ("calm", "잔잔한 장"), ("wild", "출렁이는 장")):
        p_, n_, _ = rate(ev[tg])
        row[tg] = [round(p_, 1), n_]
        parts.append("%s %.0f%%(%d)" % (nm, p_, n_))
    print("  D=%.1f%% (b=%.2f%%): 위로 먼저 %.1f%% ±%.1f (%d건) | 아무 때나 %.1f%% | 30분 뒤 평균 %+.1fbp (t=%+.1f) | %s" % (D, b * 100, pa, se, na, pb, row["fwd30"] or 0, row["fwd30_t"], ", ".join(parts)))
    R["s3"].append(row)

# ── S6~S8. 하루 단위 단서 ──
print("\n[S6~8] 하루 단위: 미리 아는 값과 그날 낮(9:00→15:20) 등락의 관계")
gap = night
first30 = np.array([np.log(B[d][29, 4] / B[d][0, 1]) * 100 for d in dates])
rest = np.array([np.log(B[d][-1, 4] / B[d][29, 4]) * 100 for d in dates])
last30 = np.array([np.log(B[d][-1, 4] / B[d][-31, 4]) * 100 for d in dates])
mid = np.array([np.log(B[d][-31, 4] / B[d][29, 4]) * 100 for d in dates])
prev_day = day[:-1]
prev_cc = np.log(C[1:] / C[:-1]) * 100
R["s6"] = []


def rel(name, x, y, split_name=("내림", "오름")):
    c_all = float(np.corrcoef(x, y)[0, 1])
    h_ = len(x) // 2
    c1, c2 = float(np.corrcoef(x[:h_], y[:h_])[0, 1]), float(np.corrcoef(x[h_:], y[h_:])[0, 1])
    neg, pos = y[x < 0], y[x > 0]
    print("  %-34s 상관 %+.2f (앞 %+.2f / 뒤 %+.2f) | %s일 때 평균 %+.2f%% (t=%+.1f, %d일) | %s일 때 %+.2f%% (t=%+.1f, %d일)" % (
        name, c_all, c1, c2, split_name[0], neg.mean(), tstat(neg), len(neg), split_name[1], pos.mean(), tstat(pos), len(pos)))
    R["s6"].append([name, round(c_all, 3), round(c1, 3), round(c2, 3), round(float(neg.mean()), 3), round(tstat(neg), 2), int(len(neg)), round(float(pos.mean()), 3), round(tstat(pos), 2), int(len(pos))])


rel("밤사이 간격 → 그날 낮", gap, day[1:])
rel("밤사이 간격 → 첫 30분", gap, first30[1:])
rel("전날 낮 → 오늘 낮", prev_day, day[1:])
rel("전날 낮 → 밤사이", prev_day, night)
rel("첫 30분 → 나머지(9:30→15:20)", first30, rest)
rel("첫 30분 → 마지막 30분", first30, last30)
rel("9:30~14:50 → 마지막 30분", mid, last30)
rel("직전 3일 종가 등락 합 → 오늘 낮", np.array([prev_cc[max(0, i - 3):i].sum() for i in range(1, len(prev_cc))]), day[2:])
big = np.abs(gap) >= 2
print("  밤사이 2%% 넘게 벌어진 %d일: 내려 시작한 날 낮 평균 %+.2f%% (%d일, t=%+.1f), 올라 시작한 날 %+.2f%% (%d일, t=%+.1f)" % (
    big.sum(), day[1:][gap <= -2].mean(), (gap <= -2).sum(), tstat(day[1:][gap <= -2]), day[1:][gap >= 2].mean(), (gap >= 2).sum(), tstat(day[1:][gap >= 2])))

# ── S4. 체결 강도 (틱, 19일) ──
print("\n[S4] 체결 강도(틱, 19일): 직전 N초 동안 오르며 체결된 양과 내리며 체결된 양의 차이 → 다음 M초")
raw = T.load_days("collect/data", "122630")
tdays = [d for d, (_, rows) in raw.items() if not T.broken(rows)]
S4 = {}
acc = {}
for d in tdays:
    rows = [r for r in raw[d][1] if r[1] % 5 == 0]
    t = np.array([r[0] // 10000 * 3600 + r[0] // 100 % 100 * 60 + r[0] % 100 for r in rows])
    p = np.array([r[1] for r in rows], float)
    q = np.array([r[2] for r in rows], float)
    dp = np.diff(p, prepend=p[0])
    sign = np.sign(dp)
    for i in range(1, len(sign)):          # 값이 같으면 직전 방향을 잇는다
        if sign[i] == 0:
            sign[i] = sign[i - 1]
    s0, s1 = t[0] + 60, t[-1]              # 시가 단일가 직후 1분은 뺀다
    n = s1 - s0 + 1
    keep = t >= s0
    ts, ps, qs, sg = t[keep] - s0, p[keep], q[keep], sign[keep]
    buy = np.bincount(ts, weights=qs * (sg > 0), minlength=n)
    sell = np.bincount(ts, weights=qs * (sg < 0), minlength=n)
    vol = np.bincount(ts, weights=qs, minlength=n)
    pv = np.bincount(ts, weights=qs * ps, minlength=n)
    vwap = np.where(vol > 0, pv / np.maximum(vol, 1), np.nan)
    mx = np.full(n, -np.inf)
    mn = np.full(n, np.inf)
    np.maximum.at(mx, ts, ps)
    np.minimum.at(mn, ts, ps)
    last = np.full(n, np.nan)
    last[ts] = ps
    for arr in (vwap, last):               # 체결 없는 초는 직전 값
        m = np.isnan(arr)
        idx = np.where(~m, np.arange(n), 0)
        np.maximum.accumulate(idx, out=idx)
        arr[:] = arr[idx]
    mx = np.where(np.isfinite(mx), mx, last)
    mn = np.where(np.isfinite(mn), mn, last)
    cb, cs = np.cumsum(buy), np.cumsum(sell)
    for N in (5, 30, 120):
        bN = cb - np.concatenate([np.zeros(N), cb[:-N]])
        sN = cs - np.concatenate([np.zeros(N), cs[:-N]])
        ofi = (bN - sN) / np.maximum(bN + sN, 1)
        for M in (5, 30, 120):
            s = np.arange(N, n - M - 2)
            f_mid = (vwap[s + 1 + M] / vwap[s + 1] - 1) * 1e4               # 다음 초의 평균 체결가 → M초 뒤
            f_exe = (mn[s + 1 + M] / mx[s + 1] - 1) * 1e4                   # 다음 초 최고가에 사서 M초 뒤 최저가에 팜
            a = acc.setdefault((N, M), [[], [], []])
            a[0].append(ofi[s][::3])
            a[1].append(f_mid[::3])
            a[2].append(f_exe[::3])
R["s4"] = []
for (N, M), (a, b_, c_) in sorted(acc.items()):
    x, y, z = np.concatenate(a), np.concatenate(b_), np.concatenate(c_)
    ok = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
    x, y, z = x[ok], y[ok], z[ok]
    q1, q9 = np.quantile(x, [0.1, 0.9])
    top, bot = x >= q9, x <= q1
    corr = float(np.corrcoef(x, y)[0, 1])
    print("  직전 %3d초 → 다음 %3d초: 상관 %+.3f | 사는 쪽이 가장 셌던 10%%: 가운데 값 기준 %+.2fbp, 실제로 사고팔면 %+.2fbp | 파는 쪽이 가장 셌던 10%%: %+.2fbp | 아무 때나 사고팔면 %+.2fbp" % (
        N, M, corr, y[top].mean(), z[top].mean(), y[bot].mean(), z.mean()))
    R["s4"].append([N, M, round(corr, 4), round(float(y[top].mean()), 3), round(float(z[top].mean()), 3), round(float(y[bot].mean()), 3), round(float(z.mean()), 3)])
print("  (비용: 수수료 왕복 3bp. '실제로 사고팔면'에는 호가 차이가 이미 들어 있고 수수료는 안 들어 있다)")

if OUT:
    json.dump(R, open(OUT + "/study.json", "w"), ensure_ascii=False)
