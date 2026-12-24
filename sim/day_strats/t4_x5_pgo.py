#!/usr/bin/env python3
"""x5: 장 시작 전(8시 59분)에 아는 것만으로 '오늘 산다가 될지'를 60가지 시나리오로 낸다 → collect/data/team4/x5/pgo.json {날: {p, gz, ps[60], gs[60]}}.

그날 판정(pup2 · 간격)을 정하는 그날의 값은 네 시가(233740 · 122630 · 코스닥 · 코스피)뿐이다. 그 넷의 간격을 전날 밤 미국 장(나스닥 · 반도체 · S&P500 · VIX) · 전날 한국 지수 · 환율로
예측하고(회귀는 그해 앞의 해들), 그해 앞 2년의 예측 오차를 뽑아 더한 60가지 시가를 그해의 판단 모델(그해 앞의 해로만 배운 것, study_dayup · pupcore와 같은 코드)에 넣는다.
ps = 시나리오마다의 pup2, gs = 간격 ÷ 직전 5일 하루 폭. '산다가 될 확률' P(go) = ps ≥ a 또는 gs ≥ g인 비율(기준 a · g는 쓰는 쪽에서 준다: t4_x5_core.py의 pre).
p · gz는 실제 시가로 낸 값(저장된 pup_233740.json과 같은지 확인용)이고 미리 사는 판단에는 쓰지 않는다.
자료: collect/data/dayraw.json(2015-12 ~), 그 뒤의 날은 collect/data/long/. 시나리오 난수는 고정(7).

  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python sim/day_strats/t4_x5_pgo.py [끝 날짜] [시작 해]
"""
import csv
import json
import os
import sys
import warnings

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import pupcore as PC  # noqa: E402
from sim.uscal import align  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team4", "x5", "pgo.json")
K = 60
NAMES = {"B": "233740", "A": "122630", "nq": "NASDAQ", "sox": "SOX", "spx": "SPX", "vix": "VIX", "kq": "KOSDAQ", "ks": "KOSPI"}


def longcsv(n):
    with open(os.path.join(DATA, "long", n + ".csv"), encoding="utf-8") as f:
        return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r.get("v") or 0)) for r in csv.DictReader(f)}


def main():
    warnings.filterwarnings("ignore")
    end = sys.argv[1] if len(sys.argv) > 1 else "99999999"
    y0 = int(sys.argv[2]) if len(sys.argv) > 2 else 2020
    raw = json.load(open(os.path.join(DATA, "dayraw.json"), encoding="utf-8"))
    S = {}
    for k, n in NAMES.items():
        a = {d: tuple(v) for d, v in raw["S"][k].items() if d < max(raw["S"][k])}      # 받은 날의 마지막 줄은 끝나지 않은 값일 수 있어 버린다
        b = longcsv(n)
        last = max(a)
        a.update({d: v if k in ("A", "B") else v[:4] for d, v in b.items() if d > last})
        S[k] = {d: v for d, v in a.items() if d <= end}
    EXT = {k: (S[k], sorted(S[k])) for k in ("nq", "sox", "spx", "kq", "ks")}
    v = align(S["vix"], EXT["spx"][1])
    EXT["vix"] = (v, sorted(v))
    FX = {d: x for d, x in raw["fx"].items()}
    with open(os.path.join(DATA, "long", "USDKRW.csv"), encoding="utf-8") as f:
        lastfx = max(FX)
        FX.update({r["date"]: float(r["c"]) for r in csv.DictReader(f) if r["date"] > lastfx})
    FX = {d: x for d, x in FX.items() if d <= end}
    FXK = sorted(FX)
    PB, PA = PC.pre_features(S["B"]), PC.pre_features(S["A"])
    days = [d for d in sorted(PB) if d in PA]
    ex = [PC.more(EXT, FX, FXK, d) for d in days]
    X = PC.clip([PC.row(PB[d], PA[d], d, *e) for d, e in zip(days, ex)])
    y = np.array([PB[d]["y"] for d in days])
    yr = np.array([int(d[:4]) for d in days])
    G = np.array([[PB[d]["gap"], PA[d]["gap"], e[2]["kq"], e[2]["ks"]] for d, e in zip(days, ex)])
    U = np.array([[1] + [e[0][j] for j in (0, 1, 3, 4, 6, 7, 10, 11, 12, 14, 15, 17)] for e in ex], float)      # 모두 전날까지의 값(오늘 시가가 든 13 · 16번은 빼 둔다)

    def scen(i, g):
        b, a, f = dict(PB[days[i]]), dict(PA[days[i]]), list(ex[i][0])
        b["gap"], a["gap"], f[13], f[16] = g[0], g[1], g[2], g[3]
        b["gapz"] = g[0] / b["vol5"] if b["vol5"] > 0 else 0.0
        return PC.row(b, a, days[i], f, ex[i][1], {"kq": g[2], "ks": g[3]})

    stored = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    rng = np.random.default_rng(7)
    out = {}
    for Y in range(y0, int(days[-1][:4]) + 1):
        tr, te = yr < Y, np.where(yr == Y)[0]
        M = [m().fit(X[tr], (y[tr] > 0).astype(int)) for m in PC.models5().values()]
        pr = lambda Z: np.mean([m.predict_proba(PC.clip(Z))[:, 1] for m in M], axis=0)
        p0 = pr([X[i] for i in te])
        bad = [abs(p0[k] - stored[days[i]]["pup2"]) for k, i in enumerate(te) if stored.get(days[i], {}).get("pup2") is not None]
        be = np.linalg.lstsq(U[tr], G[tr], rcond=None)[0]
        rec = np.where((yr < Y) & (yr >= Y - 2))[0]
        rs, vs = (G - U @ be)[rec], np.array([PB[days[i]]["vol5"] for i in rec])
        Z, zs = [], []
        for i in te:
            pick = rng.integers(0, len(rs), K)
            v5 = PB[days[i]]["vol5"]
            g = U[i] @ be + rs[pick] * np.sqrt(v5 / vs[pick])[:, None]
            Z += [scen(i, q) for q in g]
            zs.append(g[:, 0] / v5)
        ps = pr(Z).reshape(len(te), K)
        for k, i in enumerate(te):
            out[days[i]] = {"p": round(float(p0[k]), 4), "gz": round(PB[days[i]]["gapz"], 3), "ps": [round(float(q), 3) for q in ps[k]], "gs": [round(float(q), 3) for q in zs[k]]}
        print(Y, "배움 %d일 · 채점 %d일 · 실제 시가로 낸 값과 저장된 pup2의 가장 큰 차 %.4f(다른 날 %d)" % (tr.sum(), len(te), max(bad), sum(b > 1e-3 for b in bad)), flush=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"))
    print("→", OUT, len(out), "일", min(out), "~", max(out))


if __name__ == "__main__":
    main()
