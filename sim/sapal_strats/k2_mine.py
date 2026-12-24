"""k2 정답지 찾기(numpy, 2026-12-22): 모양 조건 1 ~ 2개를 묶은 규칙 × 파는 법마다 '그 분에 샀다면'의 손익을 날마다 모으고,
달마다 그 달 앞의 날들로만 규칙을 골라(walk-forward) 그 달에 대 본다. 종목마다 따로 고른다.
  PYTHONPATH=. uv run --with numpy python sim/sapal_strats/k2_mine.py [--tmin 2.5] [--mmin 0.05] [--top 5]
"""
import argparse
import itertools
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import k2_study as KS  # noqa: E402

CODES = ["122630", "233740", "233160"]
EX = ["p0.3T10", "p0.5T10", "p0.8T10", "p0.5T30", "p0.8T30", "g5T10", "g8T30", "p0.3s0.5T30", "p0.5s0.5T30", "p0.8s1.0T30", "p0.5s1.0", "p0.8s1.0"]


def conds(c):
    hm = c["hm"]
    C = {
        "t<=915": hm <= 915, "t<=930": hm <= 930, "t930-1100": (hm > 930) & (hm <= 1100), "t1100-1300": (hm > 1100) & (hm <= 1300), "t>1300": hm > 1300,
        "rsi<15": c["rsi14"] < 15, "rsi<20": c["rsi14"] < 20, "rsi<25": c["rsi14"] < 25, "rsi<30": c["rsi14"] < 30, "rsi5<10": c["rsi5"] < 10, "rsi5<20": c["rsi5"] < 20,
        "dnp>=2": c["dnp"] >= 2, "dnp>=3": c["dnp"] >= 3, "dnp>=5": c["dnp"] >= 5, "dn>=3": c["dn"] >= 3, "dn>=5": c["dn"] >= 5,
        "up": c["up"] == 1, "bull": c["bull"] == 1, "shr<.5": c["shr"] < 0.5,
        "lw>.5": c["lw"] > 0.5, "lwv>1": c["lwv"] > 1, "vr>2": c["vr"] > 2, "vr5>3": c["vr5"] > 3, "vr5>5": c["vr5"] > 5,
        "cap": c["cap"] == 1, "db": c["db"] == 1, "hl": c["hl"] == 1, "dv": c["dv"] == 1, "vwr": c["vwr"] == 1, "opr": c["opr"] == 1,
        "vw<-.5": c["vw"] < -0.5, "vw<-1": c["vw"] < -1, "vw<-2": c["vw"] < -2, "vw>0": c["vw"] > 0,
        "op<-.5": c["op"] < -0.5, "op<-1": c["op"] < -1, "op<-2": c["op"] < -2, "op<-3": c["op"] < -3, "op>0": c["op"] > 0,
        "dlo<.2": c["dlo"] < 0.2, "dlo>1": c["dlo"] > 1, "dhi>1": c["dhi"] > 1, "dhi>2": c["dhi"] > 2, "dhi>3": c["dhi"] > 3,
        "dz<-1.5": c["dz"] < -1.5, "dz<-2.5": c["dz"] < -2.5, "dz<-4": c["dz"] < -4, "r30<-1": c["r30"] < -1, "r30<-2": c["r30"] < -2,
        "r10>0": c["r10"] > 0, "vola>.3": c["vola"] > 0.3, "vola>.5": c["vola"] > 0.5, "vola<.2": c["vola"] < 0.2, "sw<.3": c["sw"] < 0.3,
        "bsl<=3": c["bsl"] <= 3, "nlo": c["nlo"] == 1,
    }
    return C


def rules(C):
    names = list(C)
    R = [(n,) for n in names]
    R += list(itertools.combinations(names, 2))
    return R


def daysums(T, R, C, w):
    """규칙 × 날 × 파는 법의 합과 건수."""
    di = T["di"]
    nd = len(T["days"])
    E = np.stack([T["R"][:, T["exits"].index(e)] for e in EX], 1)
    E = np.nan_to_num(E)
    valid = w & ~np.isnan(T["R"][:, 0])
    oh = np.zeros((len(di), nd), dtype=np.float32)
    oh[np.arange(len(di)), di] = 1
    S = np.zeros((len(R), nd, len(EX)), dtype=np.float64)
    N = np.zeros((len(R), nd), dtype=np.float64)
    for i0 in range(0, len(R), 200):
        chunk = R[i0:i0 + 200]
        M = np.stack([np.logical_and.reduce([C[n] for n in r]) & valid for r in chunk]).astype(np.float32)
        N[i0:i0 + len(chunk)] = M @ oh
        for k in range(len(EX)):
            S[i0:i0 + len(chunk), :, k] = (M * E[:, k][None, :].astype(np.float32)) @ oh
    return S, N


def tstat(S, N, sel):
    """날마다 평균의 t(그 규칙이 나온 날만)."""
    n = N[:, sel]
    s = S[:, sel, :]
    has = n > 0
    dm = np.where(has[:, :, None], s / np.maximum(n, 1)[:, :, None], np.nan)
    k = has.sum(1)
    mu = np.nanmean(dm, 1)
    sd = np.nanstd(dm, 1, ddof=1)
    t = mu / (sd / np.sqrt(np.maximum(k, 1))[:, None])
    tot = s.sum(1) / np.maximum(n.sum(1), 1)[:, None]
    return np.nan_to_num(t), tot, k, n.sum(1)


def policy(T, C, R, S, N, tr, te, w, tmin, mmin, kmin, top, half=False):
    """앞의 날(tr)로 규칙을 골라 그 달(te)에 쓴다. 고른 순서대로 그 분의 파는 법을 정하고, 한 분에는 한 묶음."""
    t, mu, k, n = tstat(S, N, tr)
    ok = (t >= tmin) & (mu >= mmin) & (k[:, None] >= kmin)
    if half:   # 앞의 날을 둘로 나눠 두 쪽 모두 플러스인 것만
        idx = np.where(tr)[0]
        h1 = np.zeros_like(tr); h1[idx[:len(idx) // 2]] = True
        h2 = tr & ~h1
        _, mu1, _, _ = tstat(S, N, h1)
        _, mu2, _, _ = tstat(S, N, h2)
        ok &= (mu1 > 0) & (mu2 > 0)
    score = np.where(ok, t, -np.inf)
    flat = np.argsort(-score, axis=None)[:top]
    picks = [(int(i // len(EX)), int(i % len(EX))) for i in flat if np.isfinite(score.flat[i])]
    rows_te = np.isin(T["di"], np.where(te)[0]) & w & ~np.isnan(T["R"][:, 0])
    assigned = np.full(len(T["di"]), -1)
    for ri, ei in picks:
        m = np.logical_and.reduce([C[x] for x in R[ri]]) & rows_te & (assigned < 0)
        assigned[m] = T["exits"].index(EX[ei])
    sel = np.where(assigned >= 0)[0]
    r = T["R"][sel, assigned[sel]]
    return picks, sel, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tmin", type=float, default=2.5)
    ap.add_argument("--mmin", type=float, default=0.05)
    ap.add_argument("--kmin", type=int, default=10)
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--half", action="store_true")
    ap.add_argument("--first", default="202602")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    for code in CODES:
        T = KS.load(code)
        C = conds(T["col"])
        R = rules(C)
        hm = T["col"]["hm"]
        w = (hm >= 901) & (hm <= 1510)
        S, N = daysums(T, R, C, w)
        days = np.array(T["days"])
        months = sorted(set(d[:6] for d in days))
        allr, alld = [], []
        out = []
        for M in months:
            if M < a.first:
                continue
            tr = np.array([d[:6] < M for d in days])
            te = np.array([d[:6] == M for d in days])
            picks, sel, r = policy(T, C, R, S, N, tr, te, w, a.tmin, a.mmin, a.kmin, a.top, a.half)
            allr += list(r)
            alld += list(T["di"][sel])
            out.append("%s %d번 %+.3f" % (M[2:], len(r), r.mean() if len(r) else 0))
            if a.v:
                for ri, ei in picks:
                    print("   ", M, "&".join(R[ri]), EX[ei])
        allr = np.array(allr)
        dd = {}
        for d, x in zip(alld, allr):
            dd[d] = dd.get(d, 0) + x
        dv = np.array(list(dd.values()))
        print("%s 처음 대 본 달(%s~): %d번 묶음 평균 %+.3f%% 이김 %.0f%% · 한 날 %d일 날 합 평균 %+.3f 마이너스 날 %d | %s" % (
            code, a.first, len(allr), allr.mean() if len(allr) else 0, (allr > 0).mean() * 100 if len(allr) else 0,
            len(dv), dv.mean() if len(dv) else 0, (dv < 0).sum(), " · ".join(out)))


if __name__ == "__main__":
    main()
