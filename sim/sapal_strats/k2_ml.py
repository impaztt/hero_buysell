"""k2 기계학습 정답지(numpy · scikit-learn, 2026-12-22): 모양 값 전부로 '그 분에 샀다면'의 손익을 배우고(그 달 앞의 날들로만),
그 달에는 예측이 기준 위인 분에서만 산다. 종목마다 따로. 판정용(전략 파일은 아니다).
  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/sapal_strats/k2_ml.py
"""
import os
import sys

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import k2_study as KS  # noqa: E402

CODES = ["122630", "233740", "233160"]
FEATS = ["m", "tk", "r1", "r3", "r5", "r10", "r30", "rsi14", "rsi5", "dn", "dnp", "dnd", "up", "bull", "shr", "lw", "lwv", "uw",
         "vr", "vr5", "cap", "capv", "dlo", "dhi", "nlo", "bsl", "vw", "vwr", "op", "opr", "vola", "dz", "db", "hl", "dv", "sw"]


def main():
    for ex in ("p0.5T10", "p0.8T30", "g5T30"):
        for code in CODES:
            T = KS.load(code)
            c = T["col"]
            X = np.stack([c[f] for f in FEATS], 1)
            y = T["R"][:, T["exits"].index(ex)]
            hm = c["hm"]
            w = (hm >= 901) & (hm <= 1510) & ~np.isnan(y)
            mon = np.array([d[:6] for d in T["dstr"]])
            out = []
            allr = {q: [] for q in (0.99, 0.995, 0.999)}
            for M in sorted(set(mon)):
                if M < "202602":
                    continue
                tr = w & (mon < M)
                te = w & (mon == M)
                mdl = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=200, random_state=0)
                mdl.fit(X[tr], y[tr])
                ptr = mdl.predict(X[tr])
                pte = mdl.predict(X[te])
                s = []
                for q in allr:
                    thr = np.quantile(ptr, q)           # 앞의 날 예측의 위 몇 %를 기준으로
                    pick = pte >= thr
                    allr[q] += list(y[te][pick])
                    s.append("%d번 %+.3f" % (pick.sum(), y[te][pick].mean() if pick.sum() else 0))
                out.append("%s[%s]" % (M[2:], " / ".join(s)))
            summ = " · ".join("위 %.1f%%: %d번 %+.3f" % ((1 - q) * 100, len(v), np.mean(v) if v else 0) for q, v in allr.items())
            print("%s %s 처음 대 본 달 합: %s | %s" % (ex, code, summ, " ".join(out)))


if __name__ == "__main__":
    main()
