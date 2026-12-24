#!/usr/bin/env python3
"""t5 f2 후보: 쉬는 날의 업종 ETF 바구니 — 여러 종목을 모아 배운 판단 모델(시험대 전략이 아니라 혼자 도는 계산. daily()가 날마다 손익을 낸다).

  PYTHONPATH=. uv run --with numpy==2.5.5 python sim/day_strats/t5_f2_sector.py                 찾은 기간(2022-01 ~ 2025-06)
  T5_ROLE=verify PYTHONPATH=. uv run --with numpy==2.5.5 python sim/day_strats/t5_f2_sector.py  끝까지(처음 보는 기간 포함)

왜: pup2는 233740 하나를 2016-07 ~ 로만 배운다. 재료 43가지는 그대로 두고 배우는 방법만 바꿨다.
 1) 재료의 단위를 그 종목의 앞 20일 하루 폭(밖의 값은 앞 60일 표준편차)으로 나눠 종목 · 시기끼리 견줄 수 있게 하고,
 2) 지수 · 업종 ETF 25개를 한 표로 모아 2004-06부터 배운다(직전 20일 평균 거래대금 10억 원 이상인 날만, 날마다 무게를 같게 = 그날 종목 수로 나눔).
 3) 해마다 그 앞의 해들로만: 릿지 로지스틱(시가 → 종가가 수수료보다 오르나, C 0.05)과 릿지(9시 1분에 사서 종가에 판 순수익 ÷ 하루 폭, ±3에서 자름. 세기는 배우는 해들 안의 마지막 세 해로 고름).
규칙(9시 시가 뒤에 한 번)
  점수 = 두 예측을 저마다 그 종목의 직전 250일 예측 기준 z로 바꾼 평균. 점수가 그 종목 직전 250일 점수의 위 q(25%)에 들면 '켜짐'.
  지금 규칙(pup2 ≥ a 또는 간격 ≥ g × 하루 폭, rethink.json)이 쉬는 날이고, 그날 살 수 있는(거래대금 10억 원 이상) 업종 ETF 가운데 f(40%) 이상 · 2개 이상이 켜졌으면
  켜진 업종 ETF를 똑같이 나눠 9시 1분쯤 사서 종가 단일가에 판다. 코스닥150 · 코스피200 넷은 배우는 데만 쓰고 사지 않는다.
비용: t5lib.buy_open(시가 × (1 + 0.027 × 하루 폭) + 반 칸), 종가 단일가 매도, 수수료 0.03%. cost2=True면 두 배.
넣는 돈(WEIGHT): 일반 계좌 0.5(그날 장 끝 밤 층 몫 절반을 비워 둔다), 퇴직연금 0.7(위험자산 한도).
"""
import bisect
import csv
import json
import math
import os
import statistics as st
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import pupcore as PC, t5lib as T  # noqa: E402

LEARN_ONLY = ("069500", "229200", "233740", "122630")
SECTOR = ("091160", "091170", "091180", "102970", "140700", "117680", "117460", "117700", "140710", "102960", "266370", "139260", "143860", "244580", "305720", "157490", "139230",
          "228790", "102780", "266360", "300610")
PARAMS = {"q": 0.25, "f": 0.40, "min_on": 2, "amt": 10.0, "C": 0.05, "look": 250}
WEIGHT = {"gen": 0.5, "pen": 0.7}
ALPHAS = (.03, .1, .3, 1., 3.)
LEARN_FROM = "20040601"
END = "99999999" if T.ROLE == "verify" else "20250630"       # 배우기에는 2019-11 앞도 쓴다(성적은 보지 않음)


def _bars(path, end, idx=False):
    with open(path, encoding="utf-8") as fp:
        R = [r for r in csv.DictReader(fp) if r["date"] <= end]
    if idx:
        return {r["date"]: tuple(float(r[k]) for k in "ohlc") for r in R} if "o" in R[0] else {r["date"]: float(r["c"]) for r in R}
    return {r["date"]: tuple(T.F(r[k]) for k in ("open", "high", "low", "close", "volume")) for r in R if T.F(r["open"]) > 0 and T.F(r["volume"]) > 0}


def _sd60(S, keys):
    c = np.array([S[d][3] if isinstance(S[d], tuple) else S[d] for d in keys], float)
    r = np.zeros(len(c))
    r[1:] = np.log(c[1:] / c[:-1]) * 100
    q = np.concatenate([[0], np.cumsum(r * r)])
    return {d: max(1e-6, math.sqrt((q[i + 1] - q[max(0, i - 59)]) / (i + 1 - max(0, i - 59)))) for i, d in enumerate(keys)}


class Data:
    def __init__(self, end=END):
        L = lambda n: _bars(os.path.join(T.DATA, "long", n + ".csv"), end, True)
        self.E = {k: (lambda S: (S, sorted(S)))(L(n)) for k, n in (("nq", "NASDAQ"), ("sox", "SOX"), ("spx", "SPX"), ("vix", "VIX"), ("kq", "KOSDAQ"), ("ks", "KOSPI"))}
        self.FX = L("USDKRW")
        self.FXK = sorted(self.FX)
        self.sd = {k: _sd60(*self.E[k]) for k in self.E}
        self.sd["fx"] = _sd60(self.FX, self.FXK)
        codes = LEARN_ONLY + SECTOR
        self.D = {c: _bars(os.path.join(T.NEW, "etfday", c + ".csv"), end) for c in codes}
        PF = {c: PC.pre_features(self.D[c]) for c in codes}
        self.net, self.net2, self.amt, self.u, self.X, self.days, self.up = {}, {}, {}, {}, {}, {}, {}
        ext = {}
        for c in codes:
            self._money(c)
            oth = {"233740": "122630", "122630": "233740", "069500": "229200"}.get(c, "069500")
            ds, X = [], []
            for d in sorted(PF[c]):
                if d < LEARN_FROM or d not in self.net[c]:
                    continue
                if d not in ext:
                    ext[d] = PC.more(self.E, self.FX, self.FXK, d)[0]
                ds.append(d)
                X.append(self._row(PF[c][d], PF[oth].get(d) or PF[c][d], d, ext[d]))
            self.days[c], self.X[c] = ds, np.clip(np.nan_to_num(np.array(X, float)), -6, 6)

    def _money(self, c):
        """9시 1분 → 종가 순수익(비용 한 배 · 두 배), 직전 20일 평균 거래대금(억), 앞 20일 하루 폭(%)"""
        D, ds = self.D[c], sorted(self.D[c])
        a, r = [D[d][3] * D[d][4] / 1e8 for d in ds], [(D[d][1] - D[d][2]) / D[d][0] for d in ds]
        n, n2, am, u = {}, {}, {}, {}
        for i in range(20, len(ds)):
            o, cl = D[ds[i]][0], D[ds[i]][3]
            b = T.buy_open(o, st.mean(r[i - 5:i]))
            n[ds[i]], n2[ds[i]] = T.net(b, cl), T.net2(o, b, cl, cl)
            am[ds[i]], u[ds[i]] = sum(a[i - 20:i]) / 20, max(.05, st.mean(r[i - 20:i]) * 100)
        self.net[c], self.net2[c], self.amt[c], self.u[c] = n, n2, am, u

    def _row(self, f, p, d, e):
        """pup2의 43가지를 단위만 바꾼 것(순서는 pupcore.row와 같음). f 그 종목, p 짝(코스피200), e 밖의 값 19가지"""
        def s(k):
            K = self.E[k][1] if k != "fx" else self.FXK
            return self.sd[k][K[bisect.bisect_left(K, d) - 1]]
        u, up = max(.05, f["vol20"]), max(.05, p["vol20"])
        g = [f["gap"] / u, f["pd"] / u, f["pn"] / u, f["r5"] / u / 2.2, f["r20"] / u / 4.5, f["ma20"] / u / 2.6, f["ma60"] / u / 4.5, f["ma120"] / u / 6.3,
             math.log(max(.05, f["vol5"]) / u) * 3, math.log(u / 1.5), (f["cloc"] - .5) * 3, math.log(max(.05, f["vr"])), f["gapz"]]
        o = [p["gap"] / up, p["pd"] / up, p["r5"] / up / 2.2, p["ma20"] / up / 2.6]
        nq, sx, sp, kq, ks, fx = s("nq"), s("sox"), s("spx"), s("kq"), s("ks"), s("fx")
        x = [e[0] / nq, e[1] / nq, e[2] / nq / 2.2, e[3] / sx, e[4] / sx, e[5] / sx / 2.2, e[6] / sp, e[7] / sp, e[8] / sp / 2.2, math.log(max(5, e[9]) / 20) * 3, e[10] / s("vix"),
             e[11] / kq, e[12] / kq, e[13] / kq, e[14] / ks, e[15] / ks, e[16] / ks, e[17] / fx, e[18] / fx / 2.2]
        return g + o + [g[0] - o[0]] + PC.weekday(d) + x + [g[0] - x[0], g[0] - x[13], g[0] - x[16]]


def _std(X, w):
    m = (X * w[:, None]).sum(0) / w.sum()
    s = np.sqrt((w[:, None] * (X - m) ** 2).sum(0) / w.sum())
    s[s < 1e-9] = 1
    return lambda Z: (Z - m) / s


def _ridge(X, y, w, a):
    W = w / w.sum()
    my = (W * y).sum()
    return np.linalg.solve((X * W[:, None]).T @ X + a * np.eye(X.shape[1]), (X * W[:, None]).T @ (y - my)), my


def fit_size(X, y, w, yr):
    best = []
    for a in ALPHAS:
        s = 0.0
        for Y in sorted(set(yr))[-3:]:
            tr, te = yr < Y, yr == Y
            if tr.sum() < 300:
                continue
            q = _std(X[tr], w[tr])
            b, m = _ridge(q(X[tr]), y[tr], w[tr], a)
            s += (w[te] * ((y[te] - m) ** 2 - (y[te] - m - q(X[te]) @ b) ** 2)).sum()
        best.append((s, a))
    q = _std(X, w)
    b, m = _ridge(q(X), y, w, max(best)[1])
    return lambda Z: q(Z) @ b + m


def fit_sign(X, y, w, C):
    """릿지 로지스틱(뉴턴법, scikit-learn LogisticRegression(C)와 같은 목적 함수)"""
    q = _std(X, w)
    Z = np.column_stack([q(X), np.ones(len(X))])
    w = w * len(w) / w.sum()
    b, R = np.zeros(Z.shape[1]), np.eye(Z.shape[1]) / C
    R[-1, -1] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-Z @ b))
        step = np.linalg.solve((Z * (w * p * (1 - p))[:, None]).T @ Z + R, Z.T @ (w * (p - y)) + R @ b)
        b = b - step
        if abs(step).max() < 1e-9:
            break
    return lambda V: q(V) @ b[:-1] + b[-1]


def predict(D, first=2020, P=PARAMS):
    """{종목: {날: (오른다 점수, 크기 점수)}} — Y년 값은 Y년 1월 1일 앞의 날들로만 배운다."""
    X, y, up, d, c = [], [], [], [], []
    for i, k in enumerate(LEARN_ONLY + SECTOR):
        ok = [j for j, q in enumerate(D.days[k]) if D.amt[k][q] >= P["amt"]]
        X.append(D.X[k][ok])
        for j in ok:
            q = D.days[k][j]
            y.append(D.net[k][q] / D.u[k][q])
            up.append(D.D[k][q][3] > D.D[k][q][0] * 1.0003)
            d.append(q)
            c.append(i)
    X, y, up, d, c = np.concatenate(X), np.clip(np.array(y), -3, 3), np.array(up, float), np.array(d), np.array(c)
    yr, out = np.array([int(x[:4]) for x in d]), {}
    for Y in range(first, int(yr.max()) + 1):
        tr, te = yr < Y, yr == Y
        if len(set(d[tr])) < 250:
            continue
        _, inv, cnt = np.unique(d[tr], return_inverse=True, return_counts=True)
        w = 1.0 / cnt[inv]
        a, b = fit_sign(X[tr], up[tr], w, P["C"])(X[te]), fit_size(X[tr], y[tr], w, yr[tr])(X[te])
        for q, i, v1, v2 in zip(d[te], c[te], a, b):
            out.setdefault((LEARN_ONLY + SECTOR)[i], {})[str(q)] = (float(v1), float(v2))
    return out


def scores(p, n):
    """두 예측을 저마다 직전 n일 예측 기준 z로 바꾼 평균(그날까지 아는 값만, 60일이 쌓인 뒤부터)."""
    ds = sorted(p)
    V, o = np.array([p[d] for d in ds]), {}
    for i, d in enumerate(ds):
        if i >= 60:
            w = V[max(0, i - n):i]
            o[d] = float(((V[i] - w.mean(0)) / (w.std(0) + 1e-9)).mean())
    return o


def rest_day():
    """지금 규칙이 낮에 쉬는 날인가(pup2 · 기준이 없는 옛날은 모두 쉬는 날로 본다)."""
    pup = json.load(open(os.path.join(T.DATA, "pup_233740.json")))
    R = json.load(open(os.path.join(T.DATA, "rethink.json")))["params"]["B"]

    def f(d):
        v, r = pup.get(d), R.get(d[:4])
        if not v or not r or v.get("pup2") is None:
            return True
        return not (v["pup2"] >= r["a"] or (v["gap"] / v["vol5"] if v.get("vol5") else 0.0) >= r["g"])
    return f


def picks(start="20220101", P=PARAMS, end=END, D=None):
    """{날: [산 업종 ETF]}(점수 높은 순)와 자료"""
    D = D or Data(end)
    pr, rest, on, el = predict(D, int(start[:4]) - 2, P), rest_day(), {}, {}
    for c in SECTOR:
        s = scores(pr.get(c, {}), P["look"])
        ds = sorted(s)
        v = np.array([s[d] for d in ds])
        for i, d in enumerate(ds):
            if i < 120 or d < start or not rest(d):
                continue
            el[d] = el.get(d, 0) + 1
            if v[i] >= np.quantile(v[max(0, i - P["look"]):i], 1 - P["q"]):
                on.setdefault(d, []).append((-v[i], c))
    return {d: [c for _, c in sorted(x)] for d, x in sorted(on.items()) if len(x) >= P["min_on"] and len(x) / el[d] >= P["f"]}, D


def daily(account=None, start="20220101", cost2=False, P=PARAMS, end=END):
    """{날: %}. account=None이면 이 자리에 넣은 돈 기준, 'gen' · 'pen'이면 계좌 전체 기준(WEIGHT를 곱함 → sim.t5lib.add에 그대로 넣는다)."""
    G, D = picks(start, P, end)
    n = D.net2 if cost2 else D.net
    w = WEIGHT.get(account, 1.0)
    return {d: w * st.mean(n[c][d] for c in v) for d, v in G.items()}


def main():
    G, D = picks()
    r = {d: st.mean(D.net[c][d] for c in v) for d, v in G.items()}
    r2 = {d: st.mean(D.net2[c][d] for c in v) for d, v in G.items()}
    print("%s ~ %s, 켜진 날 %d일, 한 날 평균 %.1f종목" % (min(r), max(r), len(r), st.mean(len(v) for v in G.values())))
    T.score(sorted(r.items()), "바구니(돈 100% 기준)")
    T.score(sorted(r2.items()), "비용 두 배")
    for y in sorted({d[:4] for d in r}):
        T.score([(d, x) for d, x in sorted(r.items()) if d[:4] == y], y)
    if max(r) > "20250630":
        T.score([(d, x) for d, x in sorted(r.items()) if d > "20250630"], "처음 보는 2025-07 ~")
        T.score([(d, x) for d, x in sorted(r2.items()) if d > "20250630"], "  비용 두 배")
    for k, w in (("gen", WEIGHT["gen"]), ("pen", WEIGHT["pen"])):
        for a, b in (("20220101", "20250630"),) + ((("20250701", "99999999"),) if max(r) > "20250630" else ()):
            T.add(k, {d: x * w for d, x in r.items()}, a, b, name=k + " 비중 %.1f" % w)
            T.add(k, {d: x * w for d, x in r2.items()}, a, b, name="  더한 몫 비용 두 배")


if __name__ == "__main__":
    main()
