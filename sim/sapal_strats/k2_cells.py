"""k2 정답지 표(numpy, 2026-12-22): 상태(연속 하락 수 × RSI × 시각 × 모양 …)를 칸으로 나눠,
칸마다 '그 분에 샀다면'의 평균 손익을 앞의 날들로만 재고(줄여 잡기: (합 + k × 전체 평균) ÷ (건수 + k)),
그 값이 기준을 넘는 칸 × 파는 법에서만 다음 달에 산다. 종목마다 따로.
  PYTHONPATH=. uv run --with numpy python sim/sapal_strats/k2_cells.py [--grid G1] [--k 30] [--thr 0.05] [--win 0]
"""
import argparse
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import k2_study as KS  # noqa: E402

CODES = ["122630", "233740", "233160"]
EX = ["f5", "f10", "f20", "p0.3T10", "p0.5T10", "p0.8T10", "p0.5T30", "p0.8T30", "p0.5s1.0", "p0.8s1.0", "g5T30", "p0.3s0.5T30"]


def bucket(x, edges):
    return np.searchsorted(np.array(edges), x, side="right")


def grid(c, name):
    hm = c["hm"]
    tb = bucket(hm, [930, 1100, 1300])
    rb = bucket(c["rsi14"], [15, 25, 35, 50, 65])
    db = np.minimum(c["dnp"], 5).astype(int)
    up = c["up"].astype(int)
    if name == "G1":       # 연속 하락 수(앞 분까지) × RSI × 지금 분 오름
        parts = [db, rb, up]
    elif name == "G2":     # + 시각
        parts = [db, rb, up, tb]
    elif name == "G3":     # 모양 × 출렁임 단위 낙폭 × 시각
        sh = np.select([c["cap"] == 1, c["dv"] == 1, c["db"] == 1, c["hl"] == 1, (c["lw"] > 0.5) & (c["lwv"] > 1),
                        (c["dnp"] >= 3) & (c["shr"] < 0.5) & (c["up"] == 1)], [1, 2, 3, 4, 5, 6], 0)
        parts = [sh, bucket(c["dz"], [-4, -2.5, -1.5, 0]), tb]
    elif name == "G4":     # RSI × 평균가 대비 × 시가 대비
        parts = [rb, bucket(c["vw"], [-2, -1, -0.5, 0, 0.5]), bucket(c["op"], [-3, -1.5, -0.5, 0.5, 1.5])]
    elif name == "G5":     # 연속 하락 수 × 낙폭(그 구간) × 거래량 × 시각
        parts = [db, bucket(c["dnd"], [-1.5, -0.8, -0.4, -0.2]), bucket(c["vr5"], [1.5, 3, 5]), tb]
    key = np.zeros(len(hm), dtype=np.int64)
    for p in parts:
        key = key * 10 + p
    return key


def run(code, gname, k, thr, win, kd, first="202602", verbose=False):
    T = KS.load(code)
    c = T["col"]
    key = grid(c, gname)
    hm = c["hm"]
    w = (hm >= 901) & (hm <= 1510) & ~np.isnan(T["R"][:, 0])
    E = np.stack([T["F"][:, ["f5", "f10", "f20", "f30"].index(e)] if e[0] == "f" else T["R"][:, T["exits"].index(e)] for e in EX], 1)
    days = T["days"]
    dmon = np.array([d[:6] for d in days])
    rowm = dmon[T["di"]]
    res, picks_log = [], []
    for M in sorted(set(dmon)):
        if M < first:
            continue
        tr = w & (rowm < M)
        if win:
            ok_days = [i for i, d in enumerate(days) if d[:6] < M][-win:]
            tr &= np.isin(T["di"], ok_days)
        te = w & (rowm == M)
        prior = E[tr].mean(0)
        uk, inv = np.unique(key[tr], return_inverse=True)
        n = np.bincount(inv)
        sel = []
        for ei in range(len(EX)):
            s = np.bincount(inv, weights=E[tr, ei])
            shr = (s + k * prior[ei]) / (n + k)
            # 날 수
            nd = np.array([len(set(T["di"][tr][inv == j])) for j in range(len(uk))]) if ei == 0 else nd
            for j in np.where((shr > thr) & (nd >= kd))[0]:
                sel.append((shr[j], uk[j], ei))
        sel.sort(reverse=True)
        # 칸마다 가장 좋은 파는 법 하나
        best = {}
        for sv, kk, ei in sel:
            if kk not in best:
                best[kk] = (ei, sv)
        rows = np.where(te & np.isin(key, list(best)))[0]
        r = np.array([E[i, best[key[i]][0]] for i in rows])
        res.append((M, rows, r))
        picks_log.append((M, len(best)))
    allr = np.concatenate([x[2] for x in res]) if res else np.array([])
    alli = np.concatenate([x[1] for x in res]).astype(int) if res else np.array([], dtype=int)
    dd = {}
    for i, x in zip(alli, allr):
        dd[T["di"][i]] = dd.get(T["di"][i], 0) + x
    dv = np.array(list(dd.values())) if dd else np.array([0.0])
    months = " · ".join("%s %d칸 %d번 %+.3f" % (M[2:], nb, len(r), r.mean() if len(r) else 0) for (M, _, r), (_, nb) in zip(res, picks_log))
    return len(allr), (allr.mean() if len(allr) else 0), ((allr > 0).mean() * 100 if len(allr) else 0), len(dd), dv.mean(), (dv < 0).sum(), months


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", default="G1")
    ap.add_argument("--k", type=float, default=30)
    ap.add_argument("--thr", type=float, default=0.05)
    ap.add_argument("--win", type=int, default=0)
    ap.add_argument("--kd", type=int, default=8)
    a = ap.parse_args()
    for code in CODES:
        n, mu, win, nd, dmu, dneg, months = run(code, a.grid, a.k, a.thr, a.win, a.kd)
        print("%s %s k%g thr%g win%d: 처음 대 본 달 %d번 묶음 평균 %+.3f%% 이김 %.0f%% · %d일(날 합 평균 %+.3f, 마이너스 %d일) | %s" % (
            code, a.grid, a.k, a.thr, a.win, n, mu, win, nd, dmu, dneg, months))


if __name__ == "__main__":
    main()
