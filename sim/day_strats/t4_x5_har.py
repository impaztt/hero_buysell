#!/usr/bin/env python3
"""x5: 그날 하루 폭의 예측(직전 1 · 5 · 20일 폭과 그날 앞의 미국 VIX 종가, 로그 회귀)을 만든다 → collect/data/team4/x5/har_<종목>.json {날: [예측 폭 %, 앞 2년 예측의 가운데 값]}.
회귀식은 해마다 그 앞의 해들로만. 그날의 값은 쓰지 않는다(장 시작 전에 안다). 쓰는 곳: t4_x5_core.py의 sz="har".

  PYTHONPATH=. uv run --with numpy==2.5.5 python sim/day_strats/t4_x5_har.py [끝 날짜]
"""
import bisect, csv, json, os, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LONG, OUT = os.path.join(ROOT, "collect", "data", "long"), os.path.join(ROOT, "collect", "data", "team4", "x5")


def main():
    end = sys.argv[1] if len(sys.argv) > 1 else "99999999"
    vx = {r["date"]: float(r["c"]) for r in csv.DictReader(open(os.path.join(LONG, "VIX.csv"), encoding="utf-8"))}
    vk = sorted(vx)
    for code in ("233740", "229200"):
        R = [(r["date"], float(r["o"]), float(r["h"]), float(r["l"])) for r in csv.DictReader(open(os.path.join(LONG, code + ".csv"), encoding="utf-8")) if float(r["o"]) > 0 and r["date"] <= end]
        g = [max((h - l) / o * 100, 0.2) for _, o, h, l in R]
        X, y, ds = [], [], []
        for i in range(20, len(R)):
            j = bisect.bisect_left(vk, R[i][0]) - 1
            X.append([1, np.log(g[i - 1]), np.log(np.mean(g[i - 5:i])), np.log(np.mean(g[i - 20:i])), np.log(vx[vk[j]])])
            y.append(np.log(g[i])); ds.append(R[i][0])
        X, y = np.array(X), np.array(y)
        yr = np.array([int(d[:4]) for d in ds])
        out = {}
        for Y in sorted(set(yr)):
            tr = yr < Y
            if tr.sum() < 200:
                continue
            be = np.linalg.lstsq(X[tr], y[tr], rcond=None)[0]
            ref = float(np.median(np.exp(X[tr & (yr >= Y - 2)] @ be)))
            for i in np.where(yr == Y)[0]:
                out[ds[i]] = [round(float(np.exp(X[i] @ be)), 3), round(ref, 3)]
        json.dump(out, open(os.path.join(OUT, "har_%s.json" % code), "w"))
        print(code, len(out), min(out), max(out))


if __name__ == "__main__":
    main()
