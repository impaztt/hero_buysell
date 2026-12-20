#!/usr/bin/env python3
"""장 시작 1초 판정(§4-46): 장이 열리기 전에 오를 가능성(pup2)의 모델 다섯을 배워 두고, 9시에 두 ETF와 두 지수의 시가만 넣어 그날의 판단 값을 낸다.
study_dayup.py는 같은 일을 일봉 · 밖의 자료를 새로 받고 모델을 다시 배워 22초쯤 걸린다. 판정이 30초 늦으면 시가보다 비싸게 산다(§4-46).
재료와 모델은 sim/pupcore.py(study_dayup.py와 같은 코드)를 쓴다.

  PYTHONPATH=. uv run --with numpy --with scikit-learn python -m sim.fastpup --prepare             오늘의 준비(장 시작 전, 약 20초) → collect/data/shadow/fastpup_<날>.pkl
  PYTHONPATH=. uv run --with numpy --with scikit-learn python -m sim.fastpup --check               올해의 지난 날들을 이 방식으로 다시 내서 pup_233740.json과 같은지
  PYTHONPATH=. uv run --with numpy --with scikit-learn python -m sim.fastpup --serve <pkl>         한 줄에 JSON 하나씩 받아 답한다(그림자 매매 live/shadow.py가 띄운다)
     받는 것: {"day": "20261221", "opens": {"233740": 4590, "122630": 52000, "kq": 1010.5, "ks": 4200.1}}
     내는 것: {"pup2", "gap", "gap_other", "gap_diff", "vol5", "ms"}
배우는 것: 그해 1월 1일 앞의 날들(study_dayup.py가 그해의 날에 쓰는 모델과 같다). 그날의 값으로 쓰는 것은 네 시가뿐이다.
"""
import argparse
import json
import os
import pickle
import sys
import time

import numpy as np

from sim import pupcore as PC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "collect", "data")
OUTDIR = os.path.join(DATA, "shadow")
CODE, OTHER = "233740", "122630"


def prepare(day):
    """day 앞의 자료로 모델 다섯을 배우고 그날 판단에 필요한 것을 모은다."""
    t0 = time.time()
    DD = {c: PC.daily(c, day) for c in (CODE, OTHER)}
    EXT, (FX, FXK) = PC.fetch_ext(day)
    PF = {c: PC.pre_features(DD[c]) for c in DD}
    Y = int(day[:4])
    ds = [d for d in sorted(PF[CODE]) if d in PF[OTHER] and int(d[:4]) < Y]
    rows = []
    for d in ds:
        f, nq, gaps = PC.more(EXT, FX, FXK, d)
        rows.append(PC.row(PF[CODE][d], PF[OTHER][d], d, f, nq, gaps))
    X, y = PC.clip(rows), np.array([PF[CODE][d]["y"] for d in ds])
    models = [make().fit(X, (y > 0).astype(int)) for make in PC.models5().values()]
    return {"day": day, "train_until": str(Y - 1) + "1231", "n_train": len(ds), "models": models, "DD": DD, "EXT": EXT, "FX": FX, "FXK": FXK,
            "last": {c: max(DD[c]) for c in DD}, "secs": round(time.time() - t0, 1)}


def predict(prep, day, opens):
    """opens: {"233740", "122630", "kq", "ks"} 시가. 그날의 판단 값(pup 파일의 한 줄과 같은 모양)."""
    t0 = time.perf_counter()
    pc = PC.pre_today(prep["DD"][CODE], day, float(opens[CODE]))
    po = PC.pre_today(prep["DD"][OTHER], day, float(opens[OTHER]))
    if pc is None or po is None:
        return {"pup2": None, "why": "간격이 25%를 넘거나 자료가 짧음"}
    f, nq, gaps = PC.more(prep["EXT"], prep["FX"], prep["FXK"], day, {"kq": float(opens["kq"]), "ks": float(opens["ks"])})
    X = PC.clip([PC.row(pc, po, day, f, nq, gaps)])
    P = np.array([m.predict_proba(X)[:, 1] for m in prep["models"]])
    return {"pup2": round(float(P.mean(axis=0)[0]), 4), "gap": round(float(pc["gap"]), 3), "gap_other": round(float(po["gap"]), 3),
            "gap_diff": round(float(pc["gap"] - po["gap"]), 3), "vol5": round(float(pc["vol5"]), 3), "ms": round((time.perf_counter() - t0) * 1000, 1)}


def path_for(day):
    return os.path.join(OUTDIR, "fastpup_%s.pkl" % day)


def check(start):
    """올해의 지난 날들(start ~)을 이 방식으로 다시 내서 collect/data/pup_233740.json(study_dayup.py)과 맞댄다."""
    today = time.strftime("%Y%m%d")
    prep = prepare(today)
    stored = json.load(open(os.path.join(DATA, "pup_%s.json" % CODE), encoding="utf-8"))
    y0 = today[:4] + "0101"
    days = [d for d in sorted(stored) if d >= max(start, y0) and d in prep["DD"][CODE] and d in prep["DD"][OTHER] and stored[d].get("pup2") is not None]
    bad, worst, ms = 0, 0.0, []
    for d in days:
        kq, ks = prep["EXT"]["kq"][0].get(d), prep["EXT"]["ks"][0].get(d)
        if not kq or not ks:
            continue
        p = predict(prep, d, {CODE: prep["DD"][CODE][d][0], OTHER: prep["DD"][OTHER][d][0], "kq": kq[0], "ks": ks[0]})
        ms.append(p["ms"])
        for k in ("pup2", "gap", "gap_other", "gap_diff", "vol5"):
            dv = abs((p[k] or 0) - (stored[d][k] or 0))
            worst = max(worst, dv)
            if dv > 1e-9:
                bad += 1
                if bad <= 5:
                    print("   다름 %s %s: 빠른 판정 %s · 저장된 값 %s" % (d, k, p[k], stored[d][k]))
    print("빠른 판정 확인: %s ~ %s %d일 × 다섯 값, 다른 것 %d개(가장 큰 차 %.6f) · 배우기 %.1f초(%d일) · 한 번 판정 가운데 %.1fms" % (
        days[0], days[-1], len(days), bad, worst, prep["secs"], prep["n_train"], sorted(ms)[len(ms) // 2]))
    return bad == 0


def serve(path):
    prep = pickle.load(open(path, "rb"))
    d0 = prep["day"]
    warm = predict(prep, d0, {CODE: prep["DD"][CODE][prep["last"][CODE]][3], OTHER: prep["DD"][OTHER][prep["last"][OTHER]][3],
                              "kq": prep["EXT"]["kq"][0][prep["EXT"]["kq"][1][-1]][3], "ks": prep["EXT"]["ks"][0][prep["EXT"]["ks"][1][-1]][3]})   # 첫 판정이 느리지 않게 한 번 돌려 둔다
    print(json.dumps({"ready": True, "day": d0, "train_until": prep["train_until"], "warm_ms": warm.get("ms")}), flush=True)
    for line in sys.stdin:
        try:
            q = json.loads(line)
            if q.get("day") != d0:
                out = {"pup2": None, "why": "준비한 날(%s)과 다른 날(%s)" % (d0, q.get("day"))}
            else:
                out = predict(prep, q["day"], q["opens"])
        except Exception as e:                     # 판정을 못 하면 그날은 쉰다(그림자 매매가 그렇게 기록한다)
            out = {"pup2": None, "why": "%s: %s" % (type(e).__name__, e)}
        print(json.dumps(out), flush=True)


def main():
    ap = argparse.ArgumentParser(description="장 시작 1초 판정")
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--day", default=time.strftime("%Y%m%d"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--from", dest="start", default="00000000")
    ap.add_argument("--serve")
    ap.add_argument("--opens", help="한 번 계산: 233740=4590,122630=52000,kq=1010.5,ks=4200.1")
    a = ap.parse_args()
    if a.check:
        sys.exit(0 if check(a.start) else 1)
    if a.serve:
        serve(a.serve)
        return
    if a.prepare or a.opens:
        os.makedirs(OUTDIR, exist_ok=True)
        if a.prepare or not os.path.exists(path_for(a.day)):
            prep = prepare(a.day)
            pickle.dump(prep, open(path_for(a.day), "wb"))
            print("준비 끝: %s · %s까지의 %d일로 배움 · 일봉 %s · %.1f초 → %s" % (a.day, prep["train_until"], prep["n_train"], prep["last"][CODE], prep["secs"], path_for(a.day)))
        if a.opens:
            prep = pickle.load(open(path_for(a.day), "rb"))
            print(json.dumps(predict(prep, a.day, {k: float(v) for k, v in (x.split("=") for x in a.opens.split(","))}), ensure_ascii=False))
        return
    ap.print_help()


if __name__ == "__main__":
    main()
