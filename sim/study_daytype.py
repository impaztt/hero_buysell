"""장중에 사서 들고 있기 좋은 때가 따로 있는가: 시간대별 등락, 그날의 종류(시작 전에 아는 것)별 낮 등락, 장 초반 방향과 그 뒤.
  PYTHONPATH=. uv run --with numpy python sim/study_daytype.py [결과 JSON 폴더]
1분봉 1년(키움, collect/data/kiwoom_min_<종목>.csv)과 일봉 전체(네이버)를 쓴다. 등락은 로그 %, t는 날짜 단위.
"""
import json, sys, urllib.request
import numpy as np
from sim import lab as L

OUT = sys.argv[1] if len(sys.argv) > 1 else None
def t(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else 0.0
def row(name, x, half=None):
    x = np.asarray(x, float)
    s = "%-34s | %4d일 | 평균 %+.3f%% (t=%+.1f) | 오른 날 %4.1f%% | 합 %+7.1f%%" % (name, len(x), x.mean() if len(x) else 0, t(x), (x > 0).mean() * 100 if len(x) else 0, x.sum())
    if half is not None and len(x):
        a, b = x[half[: len(half)]], x[~half]
        s += " | 앞 절반 %+.3f / 뒤 절반 %+.3f" % (a.mean() if len(a) else 0, b.mean() if len(b) else 0)
    print(s)
    return [name, int(len(x)), round(float(x.mean()), 4) if len(x) else 0, round(t(x), 2), round(float((x > 0).mean() * 100), 1) if len(x) else 0, round(float(x.sum()), 1)]
R = {}
for code, nm in (("122630", "KODEX 레버리지"), ("233740", "KODEX 코스닥150레버리지")):
    R[code] = {"name": nm}
    TV = L.load_bars_tv("collect/data/kiwoom_min_%s.csv" % code); names = [n for n in TV if n < "20261217" and len(TV[n]) >= 300]
    nd = len(names); half = np.arange(nd) < nd // 2
    print("\n══ %s — 1분봉 %d일 (%s ~ %s) ══" % (nm, nd, names[0], names[-1]))
    # 1. 시간대별
    print("1. 시간대별 등락(30분 단위)")
    def grid(n, k, fill):
        """그날 1분봉을 09:00부터 380칸에 맞춘다. 빈 분은 fill이 True면 직전 값, 아니면 0."""
        g = [None] * 380
        for x in TV[n]:
            i = (x[0] - 9 * 3600) // 60
            if 0 <= i < 380: g[i] = x[k] if k != -1 else (x[2] + x[3] + x[4]) / 3
        last = TV[n][0][1]
        for i in range(380):
            if g[i] is None: g[i] = last if fill else 0
            elif fill: last = g[i]
        return g
    C = np.array([grid(n, 4, True) for n in names], float); O = np.array([TV[n][0][1] for n in names], float)
    P = np.concatenate([O[:, None], C], axis=1)            # 0 = 시가, k = k분 종가
    R[code]["tod"] = []
    for a in range(0, 380, 30):
        b = min(380, a + 30); x = np.log(P[:, b] / P[:, a]) * 100
        R[code]["tod"].append(row("%02d:%02d ~ %02d:%02d" % (9 + a // 60, a % 60, 9 + b // 60, b % 60), x, half) + [round(float(x[half].mean()), 4), round(float(x[~half].mean()), 4)])
    # 2. 장 초반 방향과 그 뒤
    print("2. 장 초반 방향과 그 뒤(그 시각에 사서 15:20까지 들고 있을 때, 수수료 0.03% 뺌)")
    R[code]["mom"] = []
    V = np.array([grid(n, 5, False) for n in names], float); TP = np.array([grid(n, -1, True) for n in names], float)
    VW = np.cumsum(TP * V, axis=1) / np.maximum(1, np.cumsum(V, axis=1))
    for T in (5, 10, 30, 60, 120):
        fwd = np.log(P[:, 380] / P[:, T]) * 100 - 0.03; first = np.log(P[:, T] / P[:, 0]) * 100
        for label, m in (("%d분 뒤 시가 위" % T, first > 0), ("%d분 뒤 시가 아래" % T, first <= 0), ("%d분 뒤 시가보다 1%% 넘게 위" % T, first > 1), ("%d분 뒤 평균가 위" % T, P[:, T] > VW[:, T - 1]),
                         ("%d분 뒤 시가 위 + 평균가 위" % T, (first > 0) & (P[:, T] > VW[:, T - 1]))):
            if m.sum() >= 10: R[code]["mom"].append(row(label, fwd[m], half[m]) + [round(float(fwd[m & half].mean()), 4) if (m & half).sum() else 0, round(float(fwd[m & ~half].mean()), 4) if (m & ~half).sum() else 0])
    # 3. 그날의 종류(일봉 전체)
    req = urllib.request.Request("https://api.stock.naver.com/chart/domestic/item/%s/day?startDateTime=200001010000&endDateTime=209912312359" % code, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r: d = json.loads(r.read().decode())
    d = [x for x in d if x.get("openPrice") and x.get("closePrice") and x["localDate"] < "20261217"]
    dt = np.array([x["localDate"] for x in d]); Od = np.array([x["openPrice"] for x in d], float); Cd = np.array([x["closePrice"] for x in d], float)
    Hd = np.array([x["highPrice"] for x in d], float); Ld = np.array([x["lowPrice"] for x in d], float)
    day = np.log(Cd / Od) * 100 - 0.03; gap = np.r_[0, np.log(Od[1:] / Cd[:-1]) * 100]; prev = np.r_[0, day[:-1] + 0.03]
    ma = lambda k: np.array([Cd[max(0, i - k):i].mean() if i else Cd[0] for i in range(len(Cd))])      # 전날까지의 평균
    pc = np.r_[Cd[0], Cd[:-1]]; rng5 = np.array([((Hd[max(0, i - 5):i] - Ld[max(0, i - 5):i]) / Od[max(0, i - 5):i]).mean() * 100 if i else 0 for i in range(len(Cd))])
    ok = np.abs(gap) < 25; ok[:130] = False; hf = np.arange(len(d)) < (130 + len(d)) // 2
    print("3. 그날의 종류별 낮 등락(시가에 사서 종가에 팔 때, 수수료 뺌) — 일봉 %d일 (%s ~ %s)" % (ok.sum(), dt[ok][0], dt[-1]))
    R[code]["daytype"] = []
    conds = [("모든 날", np.ones(len(d), bool)), ("밤사이 1% 넘게 올라 시작", gap > 1), ("밤사이 0 ~ 1% 올라 시작", (gap > 0) & (gap <= 1)), ("밤사이 0 ~ 1% 내려 시작", (gap <= 0) & (gap > -1)),
             ("밤사이 1% 넘게 내려 시작", gap <= -1), ("밤사이 2% 넘게 내려 시작", gap <= -2), ("밤사이 3% 넘게 내려 시작", gap <= -3),
             ("전날 낮 오름", prev > 0), ("전날 낮 내림", prev <= 0), ("전날 낮 2% 넘게 내림", prev <= -2), ("전날 낮 2% 넘게 오름", prev >= 2),
             ("전날 종가가 20일 평균 위", pc > ma(20)), ("전날 종가가 20일 평균 아래", pc <= ma(20)), ("전날 종가가 120일 평균 위", pc > ma(120)), ("전날 종가가 120일 평균 아래", pc <= ma(120)),
             ("직전 5일 출렁임 큼(위 1/3)", rng5 >= np.quantile(rng5[ok], 2 / 3)), ("직전 5일 출렁임 작음(아래 1/3)", rng5 <= np.quantile(rng5[ok], 1 / 3)),
             ("120일 평균 위 + 밤사이 1% 넘게 내려 시작", (pc > ma(120)) & (gap <= -1)), ("120일 평균 아래 + 밤사이 1% 넘게 내려 시작", (pc <= ma(120)) & (gap <= -1)),
             ("120일 평균 위 + 전날 낮 내림", (pc > ma(120)) & (prev <= 0)), ("20일 평균 아래 + 밤사이 2% 넘게 내려 시작", (pc <= ma(20)) & (gap <= -2))]
    import datetime
    dow = np.array([datetime.date(int(x[:4]), int(x[4:6]), int(x[6:8])).weekday() for x in dt])
    conds += [("%s요일" % "월화수목금"[k], dow == k) for k in range(5)]
    for name, m in conds:
        m = m & ok
        if m.sum() >= 30: R[code]["daytype"].append(row(name, day[m], hf[m]) + [round(float(day[m & hf].mean()), 4) if (m & hf).sum() else 0, round(float(day[m & ~hf].mean()), 4) if (m & ~hf).sum() else 0])
if OUT: json.dump(R, open(OUT + "/daytype.json", "w"), ensure_ascii=False)
