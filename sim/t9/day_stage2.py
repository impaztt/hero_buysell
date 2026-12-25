"""팀 9 · day — H5 2단 모델: '산다'인 날 안에서 이익 / 손실을 가를 수 있는가. 해마다 그 앞의 해의 산 날로만 배운다(2019 ~). 주문 없음.

  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python sim/t9/day_stage2.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
FEATS = ["gz", "pup2", "r3", "r10", "hi20", "vix", "vix_chg5", "ndx5", "f_foreign", "fut_foreign", "f_person", "prog_nonarb", "etf_person5", "vratio", "krw1"]
FLOW = ["f_foreign", "fut_foreign", "f_person", "prog_nonarb"]


def main():
    import numpy as np
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sim.t9.day_anatomy import load
    from sim.t9.day_size import comp, mdd
    R = [t for t in load() if t["go"]]
    for name, cols in (("15변수", FEATS), ("수급 4변수", FLOW)):
        G = [t for t in R if all(t[c] is not None for c in cols)]
        X = np.array([[t[c] for c in cols] for t in G])
        y = np.array([t["ret"] > 0 for t in G]).astype(int)
        yr = np.array([t["y"] for t in G])
        for mname, mk in (("로지스틱", lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=500))),
                          ("부스팅(50 × 깊이 2)", lambda: GradientBoostingClassifier(n_estimators=50, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=0))):
            sc = np.full(len(G), np.nan)
            per = []
            for Y in ("2021", "2022", "2023", "2024", "2025"):
                tr, te = yr < Y, yr == Y
                if tr.sum() < 40 or te.sum() < 5:
                    continue
                m = mk().fit(X[tr], y[tr])
                sc[te] = m.predict_proba(X[te])[:, 1]
                per.append("%s %.2f(%d)" % (Y, roc_auc_score(y[te], sc[te]) if 0 < y[te].sum() < te.sum() else float("nan"), te.sum()))
            ok = ~np.isnan(sc)
            a = roc_auc_score(y[ok], sc[ok])
            # 해마다 그 앞의 해들의 점수 분포를 모르므로: 처음 보는 해 안에서의 아래 삼분위(그해가 끝나야 아는 값 → 참고용), 그리고 고정 문턱 0.5
            ret = np.array([t["ret"] for t in G])
            acct = np.array([t["acct"] for t in G])
            lo = ok & (sc < 0.5)
            print("%-10s %-18s 이어 붙인 AUC %.3f | 해마다 %s" % (name, mname, a, " · ".join(per)))
            print("    점수 < 0.5인 산 날 %d일 평균 %+.2f%% · 그 밖 %d일 평균 %+.2f%% | 전부 계좌 합 %+.1f%% → 점수 < 0.5를 빼면 %+.1f%%" % (
                lo.sum(), ret[lo].mean() if lo.sum() else 0, (ok & ~lo).sum(), ret[ok & ~lo].mean(), comp(list(acct[ok])), comp(list(acct[ok & ~lo]))))


if __name__ == "__main__":
    main()
