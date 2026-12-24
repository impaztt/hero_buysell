"""e5: 판단 모델의 예측 파일 만들기(전략 파일이 아니다). 해마다 Y의 예측은 Y년 1월 1일 앞의 날들로만 배운 모델로 낸다.

  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/day_strats/e5_feat.py     (재료 표, 먼저)
  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/day_strats/e5_model.py    → collect/data/day_team/e5/pred_<LOCK>.json
  검증하는 사람: E5_LOCK=99999999를 두 명령에 같이 붙이면 2026년까지 낸다(2025-07 뒤는 그 뒤 해의 예측에서만 배운다).

!! 아침 분위기(br_*) 재료는 쓰면 안 된다(2026-12-21 확인): 거래가 적은 ETF의 네이버 일봉 '시가'는 9시 단일가가 아니라 그날 첫 체결이라
   9시 뒤의 움직임이 들어 있다(예: DAISHIN K200의 간격 − KODEX 200 간격과 KODEX 200 시가→종가의 상관 +0.60). 50억 이상 종목만으로 세면
   맞히는 힘이 없어진다(e5_x_liq.py). 그래서 br_*를 쓴 ridge · ridge_b · ridge_ng · lr · ridge_<종목>은 결과로 치지 않는다. 깨끗한 판은 *_nb.
모델(배우는 날: 2019-11-05부터. 아침 분위기 재료가 그때부터 있다)
  ridge  : pup2의 재료 44가지 + 새 재료 28가지 → 그날 9시 1분 매수 → 종가 순수익(%, 비용 · 수수료 뺌, ±8에서 자름), Ridge(alpha 200)
  ridge_b: pup2의 재료 44가지 + 아침 분위기 6가지만, 같은 방법
  ridge_ng: ridge에서 이 종목(233740) · 122630의 시가 간격이 들어간 재료를 모두 뺀 판(gap · gapz · 다른 종목 간격 · 두 간격의 차 ·
           간격 − 2 × 나스닥 · 코스닥 · 코스피, br_spread). 이 종목 시가 단일가의 어긋남이 첫 1분에 되돌아오는 몫을 배우지 못하게.
  lr     : 작은 묶음 10가지(pup2 · pupk2 · br_up · br_med · oc60 · on20 · kq_r60 · turn1 · vix_chg · gapz) → 순수익 > 0 확률, 로지스틱(C 0.05)
"""
import json
import os
import warnings

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOCK = os.environ.get("E5_LOCK", "20250630")
OUT = os.path.join(ROOT, "collect", "data", "day_team", "e5")
F44 = ["f%02d" % k for k in range(44)]
BR = ["br_up", "br_med", "br_dn", "br_sd", "br_spread", "br_for"]
NEW = BR + ["oc60", "oc20", "on20", "on60", "kq_r60", "kq_ma200", "kq_rv20", "kq_dd", "vix_rel60", "vix_chg5", "fx20", "kb10_r20", "ub10_r20",
            "nq_ma50", "sox_ma50", "sox_r20", "turn1", "kq_ma20", "kq_ma60", "kq_r20", "kq_rv60", "oc5"]
SMALL = ["pup2", "pupk2", "br_up", "br_med", "oc60", "on20", "kq_r60", "turn1", "vix_chg", "gapz"]
OWNGAP = ["f00", "f12", "f13", "f17", "f41", "f42", "f43", "br_spread"]
MODELS = {"ridge": (F44 + NEW, "reg"), "ridge_b": (F44 + BR, "reg"), "ridge_ng": ([k for k in F44 + NEW if k not in OWNGAP], "reg"), "lr": (SMALL, "cls")}
# 종목 묶음마다 따로 맞히는 모델: 같은 재료 + 그 종목의 간격 · 간격 ÷ 하루 폭 → 그 종목의 9시 1분 → 종가 순수익
TARGETS = {"ridge": "n_B"}
for _c in ("122630", "091160", "069500", "133690"):
    MODELS["ridge_" + _c] = (F44 + NEW + ["gap_" + _c, "gapz_" + _c], "reg")
    TARGETS["ridge_" + _c] = "n_" + _c
# 아침 분위기(br_*)를 뺀 깨끗한 판: 이 종목 · 122630 · 지수 · 밖의 값 · 거래대금 · 국면 재료만
NB = [k for k in F44 + NEW if not k.startswith("br")]
MODELS["ridge_nb"] = (NB, "reg")
for _c in ("122630", "091160", "069500"):
    MODELS["ridge_%s_nb" % _c] = (NB + ["gap_" + _c, "gapz_" + _c], "reg")
    TARGETS["ridge_%s_nb" % _c] = "n_" + _c
# pup2 + 국면(깨끗한 재료) 쌓기. stk4: 해마다 계수 부호가 같았던 넷(2026-12-21 e5_x_clean.py에서 보고 고름 — 맞춘 기간에서 고른 것)
STACK = {"stk4": ["pup2", "oc60", "gapz", "vix_chg"],
         "stk10": ["pup2", "pupk2", "oc60", "on20", "kq_r60", "turn1", "vix_chg", "gapz", "kq_rv20", "kb10_r20"]}
# 세기(alpha)를 바꾼 판(튼튼한지 보려고): ridge와 같은 재료
ALPHA = {"ridge_a50": 50.0, "ridge_a1000": 1000.0}
for _k in ALPHA:
    MODELS[_k] = (F44 + NEW, "reg")


def main():
    F = json.load(open(os.path.join(OUT, "feat_%s.json" % LOCK)))
    days = [d for d in sorted(F) if d >= "20191105" and d <= LOCK and F[d].get("br_up") is not None and F[d].get("pup2") is not None]
    yr = np.array([int(d[:4]) for d in days])
    out = {}
    for name, (keys, kind) in MODELS.items():
        tg = TARGETS.get(name, "n_B")
        y = np.array([F[d][tg] if F[d].get(tg) is not None else np.nan for d in days])
        X = np.clip(np.nan_to_num(np.array([[F[d].get(k) if F[d].get(k) is not None else 0.0 for k in keys] for d in days], float)), -60, 60)
        p = {}
        for Y in range(2021, int(LOCK[:4]) + 1 if LOCK < "99999999" else 2027):
            tr = (yr < Y) & ~np.isnan(y)            # 그해 1월 1일 앞의 날만
            te = yr == Y
            if te.sum() == 0 or tr.sum() < 200:
                continue
            if kind == "reg":
                m = make_pipeline(StandardScaler(), Ridge(alpha=ALPHA.get(name, 200.0))).fit(X[tr], np.clip(y[tr], -8, 8))
                v = m.predict(X[te])
            else:
                m = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=1000)).fit(X[tr], (y[tr] > 0).astype(int))
                v = m.predict_proba(X[te])[:, 1]
            for d, x in zip(np.array(days)[te], v):
                p[d] = round(float(x), 5)
        out[name] = p
        print(name, len(p), "일", min(p) if p else "-", max(p) if p else "-")
    # pup2에 국면 재료를 쌓는 작은 로지스틱(아침 분위기 없음): 재료가 다 있는 날만, 2017년부터 배운다
    for name, keys in STACK.items():
        ds = [d for d in sorted(F) if "20170101" <= d <= LOCK and all(F[d].get(k) is not None for k in keys) and F[d].get("n_B") is not None]
        X = np.array([[F[d][k] for k in keys] for d in ds], float)
        y = np.array([F[d]["n_B"] for d in ds])
        yr = np.array([int(d[:4]) for d in ds])
        allds = [d for d in sorted(F) if "20170101" <= d <= LOCK and all(F[d].get(k) is not None for k in keys)]
        XA = np.array([[F[d][k] for k in keys] for d in allds], float)
        yA = np.array([int(d[:4]) for d in allds])
        p = {}
        for Y in range(2019, int(LOCK[:4]) + 1 if LOCK < "99999999" else 2027):
            tr = yr < Y
            te = yA == Y
            if te.sum() == 0 or tr.sum() < 200:
                continue
            m = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=1000)).fit(X[tr], (y[tr] > 0).astype(int))
            for d, x in zip(np.array(allds)[te], m.predict_proba(XA[te])[:, 1]):
                p[d] = round(float(x), 5)
        out[name] = p
        print(name, len(p), "일", min(p) if p else "-", max(p) if p else "-")
    json.dump(out, open(os.path.join(OUT, "pred_%s.json" % LOCK), "w"))


if __name__ == "__main__":
    main()
