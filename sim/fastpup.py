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
import datetime
import hashlib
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
TAIL_MORE = ("229200",)             # 판정에는 안 쓰지만 가상으로 사는 종목: 넣는 돈의 비율을 재는 최근 일봉을 아침에 같이 받는다(로컬 파일이 옛것인 날)
FX_FROM = "20151130"                # 환율은 배우는 기간(233740 상장 2015-12 ~)을 덮어야 한다. 받아 오는 것은 최근 4,740줄(2007년 ~)이고, 이보다 늦게 시작하면 받다가 끊긴 것이다


NYSE_OFF = set("20260101 20260119 20260216 20260403 20260525 20260619 20260703 20260907 20261126 20261225 "
               "20270101 20270118 20270215 20270326 20270531 20270618 20270705 20270906 20271125 20271224".split())      # 뉴욕 증시 휴장일(평일). 해마다 더한다


def us_last(day):
    """한국 날 day의 아침에 끝나 있어야 할 가장 최근 미국 장의 날짜. 휴장일 표(2027년까지)를 벗어나면 None."""
    if day > "20271231":
        return None
    d = datetime.date(int(day[:4]), int(day[4:6]), int(day[6:]))
    while True:
        d -= datetime.timedelta(days=1)
        s = d.strftime("%Y%m%d")
        if d.weekday() < 5 and s not in NYSE_OFF:
            return s


def stale(prep):
    """준비 자료 가운데 옛것(있으면 그날 판정에 쓰지 않는다): 국내 넷의 마지막 날이 서로 다르거나, 미국 지수가 간밤 장까지 없거나.
    2026년으로 재면 미국이 하루 옛것이면 39일, 국내 지수의 어제 줄이 없으면 41일의 판정이 뒤집힌다. 국내 넷이 똑같이 옛것이면 장이 열린 뒤 키움의 전날 종가로 알아챈다(live/shadow.py)."""
    kr = {k: v[0] for k, v in prep["base"].items()}
    top, u = max(kr.values()), us_last(prep["day"])
    out = (["%s %s까지(다른 것은 %s)" % (k, v, top) for k, v in kr.items() if v < top]
           + ["미국 %s %s까지(간밤은 %s)" % (n, prep["EXT"][n][1][-1], u) for n in ("nq", "sox", "spx") if u and prep["EXT"][n][1][-1] < u])
    # VIX와 환율도 본다(팀 7 감사 A3: 2026년으로 재면 VIX가 하루 옛것이면 10일, 환율이 하루 옛것이면 6일, 환율이 비면 10일의 판정이 뒤집힌다).
    # 지난 자료에서 환율은 국내 거래일 4,721일 모두, VIX는 S&P500 거래일 4,140일 모두 줄이 있었다(달력이 어긋나 잘못 막는 날 없음).
    vx, fxk = prep["EXT"]["vix"][1], prep.get("FXK") or []
    if not u:                                                   # 휴장일 표가 끝난 해: 미국 검사가 말없이 꺼지지 않게 막는다
        out.append("미국 휴장일 표가 2027년에서 끝남 → sim/fastpup.py의 NYSE_OFF에 다음 해를 더한다")
    if u and (not vx or vx[-1] < u):
        out.append("VIX %s까지(간밤은 %s)" % (vx[-1] if vx else "없음", u))
    if not fxk or fxk[-1] < top:
        out.append("환율 %s까지(국내 일봉은 %s)" % (fxk[-1] if fxk else "없음", top))
    elif fxk[0] > FX_FROM:
        out.append("환율이 %s부터만 옴(받다가 끊김, 배우는 기간은 %s 뒤부터)" % (fxk[0], FX_FROM))
    return out


def night_of(EXT, day):
    """밤 B 판정 재료(가상 계좌 장부 live/book.py가 15:19에 쓴다. 주문 없음). 못 만들면 까닭만 — 그러면 그날 밤은 사지 않는다."""
    try:
        from live.book import night_inputs
        return night_inputs(EXT["kq"][0], EXT["vix"][0], day, us_last(day))
    except Exception as e:
        return {"why": "밤 판정 재료를 만들지 못함(%s)" % type(e).__name__}


def inputs_of(DD, EXT, FX, FXK, day):
    """그날 판정에 들어간 간밤 값의 기록(판정에는 쓰지 않는다). 그림자 매매 기록에 남겨 장 뒤 맞대기(sim/parity.py)가 지금 파일과 칸마다 견준다.
    last: 계열마다 day 앞의 마지막 줄(날짜, 시, 고, 저, 종 / 환율은 날짜, 값). sha: day 앞의 줄 전체의 지문(나중에 옛 줄이 바뀌면 드러난다)."""
    last, h = {}, hashlib.sha1()
    for c in sorted(DD):
        ks = sorted(q for q in DD[c] if q < day)
        last[c] = [ks[-1]] + [float(v) for v in DD[c][ks[-1]][:4]]
        h.update(json.dumps([c] + [[q] + [float(v) for v in DD[c][q][:4]] for q in ks]).encode())
    for n in sorted(EXT):
        S, ks = EXT[n][0], [q for q in EXT[n][1] if q < day]
        last[n] = [ks[-1]] + [float(v) for v in S[ks[-1]][:4]]
        h.update(json.dumps([n] + [[q] + [float(v) for v in S[q][:4]] for q in ks]).encode())
    ks = [q for q in FXK if q < day]
    last["fx"] = [ks[-1], float(FX[ks[-1]])]
    h.update(json.dumps(["fx"] + [[q, float(FX[q])] for q in ks]).encode())
    return {"last": last, "sha": h.hexdigest()[:16], "made": time.strftime("%Y-%m-%d %H:%M:%S")}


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
            "last": {c: max(DD[c]) for c in DD},
            "base": dict({c: (max(DD[c]), DD[c][max(DD[c])][3]) for c in DD}, **{n: (EXT[n][1][-1], EXT[n][0][EXT[n][1][-1]][3]) for n in ("kq", "ks")}),      # 전날 종가(장이 열린 뒤 키움 값과 맞댄다)
            "tail": dict({c: {d: DD[c][d][:4] for d in sorted(DD[c])[-8:]} for c in DD}, **tail_more(day)), "night": night_of(EXT, day),
            "inputs": inputs_of(DD, EXT, FX, FXK, day), "secs": round(time.time() - t0, 1)}


def tail_more(day):
    """TAIL_MORE 종목의 최근 8일 일봉. 못 받으면 뺀다(그러면 그 종목의 넣는 돈은 지금처럼 로컬 파일로 잰다. 판정과는 무관)."""
    out = {}
    for c in TAIL_MORE:
        try:
            D = PC.daily(c, day)
            out[c] = {d: D[d][:4] for d in sorted(D)[-8:]}
        except Exception:
            pass
    return out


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
            "gap_diff": round(float(pc["gap"] - po["gap"]), 3), "vol5": round(float(pc["vol5"]), 3), "ms": round((time.perf_counter() - t0) * 1000, 1),
            "p5": [round(float(v), 4) for v in P[:, 0]], "x": [round(float(v), 6) for v in X[0]]}      # 기록용: 모델 다섯의 값과 재료 44가지(장 뒤에 무엇이 달랐는지 칸마다 본다)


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
    if not ms:                                                  # 해의 첫 거래일: 그해의 지난 날이 아직 없다
        print("빠른 판정 확인: 맞댈 날이 없음(%s ~ , 올해의 지난 날 0일)" % max(start, y0))
        return True
    print("빠른 판정 확인: %s ~ %s %d일 × 다섯 값, 다른 것 %d개(가장 큰 차 %.6f) · 배우기 %.1f초(%d일) · 한 번 판정 가운데 %.1fms" % (
        days[0], days[-1], len(days), bad, worst, prep["secs"], prep["n_train"], sorted(ms)[len(ms) // 2]))
    return bad == 0


def serve(path):
    prep = pickle.load(open(path, "rb"))
    d0 = prep["day"]
    warm = predict(prep, d0, {CODE: prep["DD"][CODE][prep["last"][CODE]][3], OTHER: prep["DD"][OTHER][prep["last"][OTHER]][3],
                              "kq": prep["EXT"]["kq"][0][prep["EXT"]["kq"][1][-1]][3], "ks": prep["EXT"]["ks"][0][prep["EXT"]["ks"][1][-1]][3]})   # 첫 판정이 느리지 않게 한 번 돌려 둔다
    print(json.dumps({"ready": True, "day": d0, "train_until": prep["train_until"], "warm_ms": warm.get("ms"), "base": prep.get("base"), "tail": prep.get("tail"), "night": prep.get("night"), "inputs": prep.get("inputs")}), flush=True)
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
            old = stale(prep)
            if old:                                                        # 옛 자료로 배운 것은 남기지 않는다 → 부른 쪽이 다시 한다
                print("준비 못 함: 자료가 옛것 — " + " · ".join(old))
                sys.exit(3)
            tmp = path_for(a.day) + ".tmp"                                 # 쓰다 끊긴 파일이 남지 않게
            with open(tmp, "wb") as f:
                pickle.dump(prep, f)
            os.replace(tmp, path_for(a.day))
            print("준비 끝: %s · %s까지의 %d일로 배움 · 일봉 %s · %.1f초 → %s" % (a.day, prep["train_until"], prep["n_train"], prep["last"][CODE], prep["secs"], path_for(a.day)))
        if a.opens:
            prep = pickle.load(open(path_for(a.day), "rb"))
            print(json.dumps(predict(prep, a.day, {k: float(v) for k, v in (x.split("=") for x in a.opens.split(","))}), ensure_ascii=False))
        return
    ap.print_help()


if __name__ == "__main__":
    main()
