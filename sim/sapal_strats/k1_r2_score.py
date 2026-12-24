"""k1 2바퀴 후보(2026-12-22): 날마다 그날 앞의 날들로 '상태별 점수표(정답지)'를 다시 만들어, 깊은 과매도의 반등 신호를 살지 정한다.

사는 자리 후보(문): 그 분까지의 저점에서 종가가 0.1%(칸 올림, 적어도 1칸) 넘게 반등한 분(k3_deep과 같은 신호, 신호 뒤 저점은 그 분 종가로),
  그리고 RSI14(와일더, 그날 첫 분부터) ≤ rsi_max · 직전 10분 1분봉 폭 평균 ≥ vola_min % ·
  30분 고점에서 내려온 폭 ÷ 이 종목 직전 5일 하루 폭(1분봉으로 셈) = z30 ≤ z_max.
점수표: 그날 앞의 모든 날(pool의 종목들, 깊이를 하루 폭으로 나눠 종목끼리 견줄 수 있게 함)의 같은 문을 통과한 신호마다
  '그 분 종가 + 1칸에 사서 산 값 + g_pct%(칸 올림)에 지정가, 못 팔면 장 끝 종가 − 1칸, 수수료 각 0.015%'의 묶음 손익을 모은다.
  날 단위 평균(같은 날 신호들은 한 날로 묶음)의 전체 평균 μ0, 그리고 축(z30 · RSI14 · 폭 · 장 시작 뒤 분)마다 칸 평균 μ(칸)을
  날 수 n으로 줄여 잡아(n / (n + kappa)) 더한다: 점수 = μ0 + Σ (μ(칸) − μ0) · n / (n + kappa).
  점수 > margin(%)이고 그날 앞의 날 수가 nd_min 이상이면 산다. 표는 날마다 새로 만들고 그날 · 그 뒤의 자료는 쓰지 않는다.
같은 값(종가 + 1칸)에 들고 있는 묶음이 있으면 안 산다. 손절 · 시간 정리 없음(장 끝 정리).
다른 종목의 앞날 1분봉은 k3_feat.mins(SAPAL_MIN_LOCK을 지킴)에서 그날보다 앞선 날만 쓴다.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k3_feat as K  # noqa: E402

PARAMS = {"rsi_max": 30.0, "vola_min": 0.4, "z_max": -0.3, "up_pct": 0.1, "g_pct": 0.5, "size": 1.0,
          "axes": [["z30", [-1.0, -0.7, -0.55, -0.45, -0.4, -0.35]], ["rsi14", [10, 20, 25, 30]],
                   ["vola10", [0.5, 0.6, 0.7, 0.9]], ["m", [10, 30, 120, 240]]],
          "kappa": 10.0, "margin": 0.1, "nd_min": 5, "pool": ["122630", "233740", "233160"], "window": 0}

_EV = {}        # (종목, 날, 문 · 나가기) → [(칸 번호들, 손익 %)]


def _bin(x, ed):
    i = 0
    while i < len(ed) and x >= ed[i]:
        i += 1
    return i


def _fv(f, nm):
    if nm == "z30":
        return f["dd30"] / f["vol5own"]
    return f[nm]


def _gate(f, p):
    return f["rsi14"] <= p["rsi_max"] and f["vola10"] >= p["vola_min"] and f["dd30"] / f["vol5own"] <= p["z_max"]


def _key(p):
    return (p["rsi_max"], p["vola_min"], p["z_max"], p["up_pct"], p["g_pct"], str(p["axes"]))


def day_events(code, d, p):
    """지난 날 하나의 문을 통과한 신호들: (칸 번호 튜플, 묶음 손익 %)."""
    k = (code, d, _key(p))
    if k not in _EV:
        bars = K.mins(code).get(d)
        out = []
        if bars:
            for f in K.signals(code, d, bars, up_ticks=1, up_pct=p["up_pct"]):
                if _gate(f, p):
                    r = K.outcome(bars, f["m"], g_pct=p["g_pct"])[0]
                    out.append((tuple(_bin(_fv(f, nm), ed) for nm, ed in p["axes"]), r))
        _EV[k] = out
    return _EV[k]


def build_table(d, p):
    """그날(d) 앞의 날들로 점수표: μ0, 축마다 {칸: (평균, 날 수)}, 날 수."""
    keys = []
    for c in p["pool"]:
        ds = [x for x in sorted(K.mins(c)) if x < d]
        if p["window"]:
            ds = ds[-p["window"]:]
        keys += [(c, x) for x in ds]
    nax = len(p["axes"])
    tot = {}                                  # 날 → [합, 수]
    per = [dict() for _ in range(nax)]       # 축 → 칸 → 날 → [합, 수]
    for c, x in keys:
        for bins, r in day_events(c, x, p):
            s = tot.setdefault((c, x), [0.0, 0])
            s[0] += r
            s[1] += 1
            for j in range(nax):
                q = per[j].setdefault(bins[j], {}).setdefault((c, x), [0.0, 0])
                q[0] += r
                q[1] += 1
    if not tot:
        return None
    mu0 = sum(a / n for a, n in tot.values()) / len(tot)
    tab = []
    for j in range(nax):
        tab.append({b: (sum(a / n for a, n in dd.values()) / len(dd), len(dd)) for b, dd in per[j].items()})
    return mu0, tab, len(tot)


def score(T, bins, p):
    mu0, tab, nd = T
    s = mu0
    for j, b in enumerate(bins):
        if b in tab[j]:
            mu, n = tab[j][b]
            s += (mu - mu0) * n / (n + p["kappa"])
    return s


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        p = self.p
        self.T = build_table(day.d, p)
        self.tr = K.Track(day.code, day.d)
        self.low = None
        self.t = day.tick

    def on_bar(self, ctx):
        p, t = self.p, self.t
        bar = ctx.bar
        c, l = bar[4], bar[3]
        self.tr.add(bar)
        self.low = l if self.low is None else min(self.low, l)
        need = max(t, -(-c * p["up_pct"] / 100 // t) * t)
        if ctx.m >= 1 and c - self.low >= need:
            self.low = c
            if self.T is None or self.T[2] < p["nd_min"]:
                return
            f = self.tr.feats()
            if not _gate(f, p):
                return
            bins = tuple(_bin(_fv(f, nm), ed) for nm, ed in p["axes"])
            if score(self.T, bins, p) <= p["margin"]:
                return
            b = c + t
            if any(L["buy"] == b for L in ctx.lots()):
                return
            lid = ctx.buy(p["size"])
            if lid is not None:
                ctx.limit_sell(lid, b + (-(-b * p["g_pct"] / 100 // t)) * t)


def make(p):
    return S(dict(PARAMS, **p))
