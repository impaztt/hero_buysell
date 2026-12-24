"""k2 분석(2026-12-22): 1분봉 모든 분에 '여기서 샀다면'의 결과를 여러 파는 법으로 매기고, 캔들 · 흐름 모양별로 모은다.
numpy가 필요하다: PYTHONPATH=. uv run --with numpy python sim/sapal_strats/k2_study.py build
잠금: 2026-06-30 뒤는 읽지 않는다(LOCK). 체결은 sim/sapal_min.py와 같다: 산 값 = 그 분 종가 + 1칸,
지정가 p는 뒤 분 고가 ≥ p + 1칸이면 p, 시장가(손절 · 시간) = 그 분 종가 − 1칸, 장 끝 = 마지막 분 종가 − 1칸, 수수료 각 0.015%.
같은 분에 지정가와 손절이 겹치면 지정가가 먼저(시험대도 지정가 체결을 on_bar 앞에 본다).
"""
import os
import pickle
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from sim import sapal_min as SM  # noqa: E402
import k2_lib  # noqa: E402

LOCK = "20260630"
OUT = os.path.join(HERE, "..", "..", "collect", "data", "sapal_team3", "k2")
FEE = SM.FEE

# 파는 법: (이름, 목표, 목표 단위 't' 칸 / 'p' %, 손절 % 또는 None, 시간 분 또는 None)
EXITS = []
for g in (2, 3, 5, 8, 12):
    EXITS.append(("g%d" % g, g, "t", None, None))
for g in (3, 5, 8):
    for T in (5, 10, 20, 30, 60):
        EXITS.append(("g%dT%d" % (g, T), g, "t", None, T))
for tp in (0.2, 0.3, 0.5, 0.8, 1.2):
    for sl in (0.3, 0.5, 1.0):
        for T in (30, None):
            EXITS.append(("p%.1fs%.1f%s" % (tp, sl, "T%d" % T if T else ""), tp, "p", sl, T))
for tp in (0.3, 0.5, 0.8):
    for T in (10, 30):
        EXITS.append(("p%.1fT%d" % (tp, T), tp, "p", None, T))
ENAMES = [e[0] for e in EXITS]


def outcomes(bars, t):
    """모든 분 m에서 샀다면 파는 법마다의 손익(묶음 대비 %). 마지막 분은 nan."""
    h = np.array([b[2] for b in bars])
    c = np.array([b[4] for b in bars])
    N = len(c)
    B = c + t
    J = np.arange(N)
    after = J[None, :] > J[:, None]
    R = np.full((N, len(EXITS)), np.nan)
    eod = np.full(N, N - 1)
    for ei, (_, g, unit, sl, T) in enumerate(EXITS):
        P = B + g * t if unit == "t" else np.ceil(B * (1 + g / 100) / t) * t
        hit = after & (h[None, :] >= (P + t)[:, None])
        jt = np.where(hit.any(1), hit.argmax(1), N)
        if sl is not None:
            st = after & (c[None, :] <= (B * (1 - sl / 100))[:, None])
            js = np.where(st.any(1), st.argmax(1), N)
        else:
            js = np.full(N, N)
        jT = np.minimum(J + T, N - 1) if T else eod
        jm = np.minimum(np.minimum(js, jT), eod)
        use_t = jt <= jm
        S = np.where(use_t, P, c[np.minimum(jm, N - 1)] - t)
        r = (S - B - (B + S) * FEE) / B * 100
        r[N - 1] = np.nan
        R[:, ei] = r
    # 그냥 n분 뒤 종가 − 1칸에 판다면(파는 법 없이 흐름만)
    F = np.full((N, 4), np.nan)
    for i, k in enumerate((5, 10, 20, 30)):
        j = np.minimum(J + k, N - 1)
        S = c[j] - t
        F[:, i] = (S - B - (B + S) * FEE) / B * 100
    F[N - 1] = np.nan
    return R, F


def build():
    os.makedirs(OUT, exist_ok=True)
    for code in SM.CODES:
        D = SM.load_code(code)
        days = [d for d in sorted(D) if "20251201" <= d <= LOCK]
        rows, Rs, Fs, dayi = [], [], [], []
        for i, d in enumerate(days):
            bars = D[d]
            fs = k2_lib.feats_day(bars)
            t = k2_lib.tick(bars[0][1])
            R, F = outcomes(bars, t)
            for m, f in enumerate(fs):
                rows.append([f[k] for k in k2_lib.NAMES] + [int(bars[m][0])])
            Rs.append(R)
            Fs.append(F)
            dayi += [i] * len(bars)
        X = np.array(rows, dtype=float)
        obj = {"days": days, "names": k2_lib.NAMES + ["hm"], "X": X, "R": np.vstack(Rs), "F": np.vstack(Fs),
               "di": np.array(dayi), "exits": ENAMES}
        with open(os.path.join(OUT, "tab_%s.pkl" % code), "wb") as f:
            pickle.dump(obj, f)
        print(code, len(days), X.shape)


def load(code):
    with open(os.path.join(OUT, "tab_%s.pkl" % code), "rb") as f:
        T = pickle.load(f)
    T["col"] = {n: T["X"][:, i] for i, n in enumerate(T["names"])}
    T["dstr"] = np.array([T["days"][i] for i in T["di"]])
    return T


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
