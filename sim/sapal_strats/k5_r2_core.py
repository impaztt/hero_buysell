"""k5 2바퀴 공용(1분봉 시험대 sim/sapal_min.py용): 반등 신호마다의 상태 값 · 과거 신호의 결과 · 날마다 다시 배우는 모형.

신호: k3_knife와 같다 — 지금까지의 저점에서 지금 값의 0.1%(칸 단위로 올림, 적어도 1칸) 넘게 반등한 분(m ≥ 1, 9:01 ~ 15:10).
     신호가 나면 저점을 그 분 종가로 다시 잡는다(산 것과 상관없이).
상태 값: k3_feat.Track.feats()(그 분까지의 오늘 1분봉 · 같은 시각까지의 지수 · 다른 레버리지 · 앞날까지의 일봉 · 그날 시가 뒤 pup).
        깊이 값은 그 종목 직전 5일 하루 폭(vol5own)으로 나눈 z_* 로 쓴다(종목 · 시기마다 기준이 저절로 바뀜).
과거 결과(정답): 신호 분 종가 + 1칸에 사서 +g% 지정가(다음 분부터, 고가 ≥ 매도가 + 1칸이면 팔림), K분 뒤 시장가(종가 − 1칸),
        못 팔면 마지막 분 종가 − 1칸. 수수료 각 0.015%. 시험대 체결과 같다.
배우기: 그날의 순번 idx(세 종목 날짜를 합친 목록에서 오늘 앞 날 수)로 anchor = mt + ⌊(idx − mt) / R⌋ × R을 잡고,
        anchor 앞 W일(합친 목록 기준)의 세 종목 신호 가운데 거름(pre)을 통과한 것으로 배운다. 오늘 · 뒤의 날은 쓰지 않는다.
자료: k3_feat.mins(SAPAL_MIN_LOCK을 따른다). numpy · scikit-learn 필요.
빠른 판(사건표): collect/data/sapal_team3/k5/r2/(build_ev.py · r2lib.py · wf2.py). 이 파일은 그것과 같은 값을 내야 한다(chk_harness.py).
"""
import math
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

import k3_feat as KF  # noqa: E402

FEE = 0.00015
CODES = ["122630", "233740", "233160"]
ZK = ("dd30", "leg", "r_open", "dd_hi", "ret10", "ret30", "ret60", "ret5", "vwap", "rf_30", "rf_10", "rs_10", "rs_30", "o_r30",
      "ik_r30", "ip_r30", "ik_open", "ip_open", "ik_dd", "ip_dd")
MKT = ("i_open", "i_dd", "i_r10", "i_r30", "i_rsi")
_EV = {}
_MD = {}
_DAYS = {}


def tick(p):
    return 5 if p >= 2000 else 1


def derive(f):
    """Track.feats() 사전에 z_* · tod를 더한다(r2lib.load와 같은 계산)."""
    v5 = f["vol5own"] if f["vol5own"] > 0 else 5.0
    for k in ZK:
        if k in f:
            f["z_" + k] = f[k] / v5
    f["z_vola10"] = f["vola10"] / v5
    f["z_vola30"] = f["vola30"] / v5
    f["tod"] = (f["hm"] // 100 - 9) * 60 + f["hm"] % 100
    return f


def vec(f, code, feats):
    mk = "p" if code == "122630" else "k"
    x = [f[n.replace("i_", "i%s_" % mk)] if n in MKT else f[n] for n in feats]
    a = np.array(x, dtype=float)
    a[~np.isfinite(a)] = np.nan
    return a


def pre_ok(f, pre):
    """pre: {"rsi_max": 35, "vola_min": 0.4, "z_max": -0.2} — 거름(배울 때와 살 때 같음)."""
    return f["rsi14"] <= pre["rsi_max"] and f["vola10"] >= pre["vola_min"] and f["z_dd30"] <= pre["z_max"]


def need(c, t, up_pct):
    return max(t, -(-c * up_pct / 100 // t) * t)


def day_events(code, d):
    """그 종목 그날(앞날)의 신호마다 (특징 사전, 분 번호). 지난 날에만 쓴다."""
    k = (code, d, KF.lock())
    if k not in _EV:
        bars = KF.mins(code)[d]
        out = []
        for f in KF.signals(code, d, bars, up_ticks=1, up_pct=0.1):
            if f["hm"] > 1510:
                continue
            out.append(derive(f))
        _EV[k] = out
    return _EV[k]


def outcome(bars, m, g, K):
    t = tick(bars[0][1])
    b = bars[m][4] + t
    L = b + math.ceil(b * g / 100 / t - 1e-9) * t if g is not None else float("inf")
    n = len(bars)
    for j in range(m + 1, n):
        if bars[j][2] >= L + t:
            s = L
            break
        if K is not None and j - m >= K:
            s = bars[j][4] - t
            break
    else:
        s = bars[-1][4] - t
    return (s - b - (b + s) * FEE) / b * 100


def union_days():
    k = KF.lock()
    if k not in _DAYS:
        _DAYS[k] = sorted(set(d for c in CODES for d in KF.mins(c)))
    return _DAYS[k]


def make_model(kind):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    if kind.startswith("ridge"):
        a = float(kind[5:]) if len(kind) > 5 else 300.0
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=a))
    if kind == "lr":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.05, max_iter=1000))
    raise ValueError(kind)


def model_for(today, p):
    """오늘(today) 쓸 모형 → (모형, 이긴 평균, 진 평균) 또는 None. 오늘 앞의 날만 쓴다."""
    U = union_days()
    idx = sum(1 for d in U if d < today)
    mt, R, W = p["mt"], p["R"], p["W"]
    if idx < mt:
        return None
    anchor = mt + (idx - mt) // R * R
    dk = U[anchor]
    d0 = U[max(0, anchor - W)]
    key = (dk, d0, KF.lock(), repr(sorted((a, repr(b)) for a, b in p.items() if a in ("feats", "pre", "g", "K", "model", "clip", "train_codes"))))
    if key in _MD:
        return _MD[key]
    Xs, ys = [], []
    for c in p.get("train_codes") or CODES:
        D = KF.mins(c)
        ds = sorted(D)
        first = ds[0] if ds else None
        for d in ds:
            if not (d0 <= d < dk) or d == first:          # 첫날은 앞날이 없어 사건표에서도 뺐다
                continue
            bars = D[d]
            for f in day_events(c, d):
                if not pre_ok(f, p["pre"]):
                    continue
                Xs.append(vec(f, c, p["feats"]))
                ys.append(outcome(bars, f["m"], p["g"], p["K"]))
    if len(ys) < p.get("min_rows", 200):
        _MD[key] = None
        return None
    X, y = np.vstack(Xs), np.array(ys)
    mdl = make_model(p["model"])
    if p["model"] == "lr":
        mdl.fit(X, (y > 0).astype(int))
        st = (float(y[y > 0].mean()) if (y > 0).any() else 0.0, float(y[y <= 0].mean()) if (y <= 0).any() else 0.0)
    else:
        lo = p.get("clip", 5.0)
        mdl.fit(X, np.clip(y, -lo, lo))
        st = None
    _MD[key] = (mdl, st)
    return _MD[key]


def predict(M, kind, x):
    mdl, st = M
    if kind == "lr":
        q = mdl.predict_proba(x[None, :])[0, 1]
        return q * st[0] + (1 - q) * st[1]
    return float(mdl.predict(x[None, :])[0])


class S:
    """날마다 다시 배우는 모형으로 신호를 고른다. p: feats · pre · g · K · model · thr · W · R · mt · maxday · size."""

    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.low, self.n_buy = None, 0
        self.T = KF.Track(day.code, day.d)
        self.M = model_for(day.d, self.p) if day.code in self.p.get("codes", CODES) else None
        self.mine = {}                                    # lid → 산 분

    def on_bar(self, ctx):
        p = self.p
        m, bar = ctx.m, ctx.bar
        hm, o, h, l, c, v = bar
        t = ctx.day.tick
        self.T.add(bar)
        held = {L["id"]: L for L in ctx.lots()}
        for lid in list(self.mine):                       # 지정가로 팔린 것 정리, K분 뒤 시장가
            if lid not in held:
                del self.mine[lid]
            elif p["K"] is not None and m - self.mine[lid] >= p["K"]:
                ctx.sell(lid)
                del self.mine[lid]
                held.pop(lid, None)
        self.low = l if self.low is None else min(self.low, l)
        if c - self.low >= need(c, t, 0.1) and m >= 1:
            if self.M is not None and int(hm) <= 1510:
                f = derive(self.T.feats())
                if pre_ok(f, p["pre"]) and (not p.get("maxday") or self.n_buy < p["maxday"]):
                    ev = predict(self.M, p["model"], vec(f, ctx.day.code, p["feats"]))
                    if ev >= p["thr"] and (c + t) not in {L["buy"] for L in held.values()}:
                        lid = ctx.buy(p.get("size", 1.0))
                        if lid is not None:
                            self.n_buy += 1
                            b = c + t
                            self.mine[lid] = m
                            if p["g"] is not None:
                                ctx.limit_sell(lid, b + math.ceil(b * p["g"] / 100 / t - 1e-9) * t)
            self.low = c


def make(p):
    return S(p)
