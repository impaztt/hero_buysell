"""e6 변형들을 233740 · 코스닥 넷 · 국내 주식형 묶음에서 재는 실행기.

  python3 sim/day_strats/e6_run.py E        사는 때 갈래
  python3 sim/day_strats/e6_run.py A X R    여러 갈래
결과는 collect/data/day_team/e6/<갈래>.json에도 남긴다. 기간은 e6_lib.FIND(찾기) · CHECK(확인)뿐(2026-07 뒤는 읽지 않음).
"""
import json
import os
import statistics as st
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e6_lib import Day, days_all, leg_ret, stats, paired, fmt, FIND, CHECK, OUT, ROOT  # noqa: E402
import e6_pol as P  # noqa: E402

L = {x["code"]: x for x in json.load(open(os.path.join(ROOT, "collect/data/etf/list.json"), encoding="utf-8"))}
W = [x["code"] for x in json.load(open(os.path.join(ROOT, "web/watchlist.json"), encoding="utf-8"))["codes"]]
KQ = ["233740", "229200", "232080", "233160"]
DOM = [c for c in W if L.get(c, {}).get("tab") in (1, 2, 3)]
DAYS = days_all()
_C = {}
COUNT = {"n": 0}


def day(code, d):
    k = (code, d)
    if k not in _C:
        _C[k] = Day(code, d)
    return _C[k]


def ev(pol, kw, codes=("233740",)):
    """→ [(날, 묶음 평균 계좌 손익 %, 들어갔나, 거래 수)]"""
    rows = []
    for d in DAYS:
        rs, inn, nl = [], False, 0
        for c in codes:
            X = day(c, d)
            if not X.ok():
                continue
            legs = pol(X, **kw) or []
            rs.append(sum(w * leg_ret(b, s) for w, b, s, _ in legs))
            inn = inn or bool(legs)
            nl += len(legs)
        rows.append((d, st.mean(rs) if rs else 0.0, inn, nl))
    return rows


BASE = (P.p_entry, {"mode": "t", "at": 901})


def show(name, pol, kw, out, codes_sets=(("233740", ("233740",)), ("KQ4", KQ), ("DOM", DOM))):
    COUNT["n"] += 1
    rec = {"name": name, "kw": {k: v for k, v in kw.items() if not callable(v)}}
    line = "%-40s" % name
    for lab, codes in codes_sets:
        rows = ev(pol, kw, codes)
        base = ev(BASE[0], BASE[1], codes)
        s1, s2 = stats(rows, *FIND), stats(rows, *CHECK)
        p1, p2 = paired(rows, base, *FIND), paired(rows, base, *CHECK)
        rec[lab] = {"find": s1, "check": s2, "d_find": p1, "d_check": p2}
        if lab == "233740":
            line += " 찾기 %+6.2f%%(%2d일 이익%3.0f%% 나쁜날%+5.2f) 확인 %+6.2f%%(%2d일 이익%3.0f%% 나쁜날%+5.2f)" % (
                s1["sum"], s1["days_in"], s1["win"], s1["worst"], s2["sum"], s2["days_in"], s2["win"], s2["worst"])
        line += " | %s 차 %+5.2f(t%4.1f) / %+5.2f(t%4.1f)" % (lab, p1["diff"], p1["t"], p2["diff"], p2["t"])
    print(line, flush=True)
    out.append(rec)
    return rec


def branch_E(out):
    show("기본 9:01 시장가", P.p_entry, {"mode": "t", "at": 901}, out)
    for at in (902, 903, 904, 905, 906, 908, 910, 915, 920, 930):
        show("시각 %d 시장가" % at, P.p_entry, {"mode": "t", "at": at}, out)
    for x in (0.02, 0.04, 0.06, 0.10):
        for N in (905, 910, 930):
            show("지정가 9:01값−%.2f×폭, %d까지, 못사면 시장가" % (x, N), P.p_entry, {"mode": "lim", "x": x, "N": N, "fb": "mkt"}, out)
    for x in (0.04, 0.10):
        show("지정가 9:01값−%.2f×폭, 9:30까지, 못사면 안 삼" % x, P.p_entry, {"mode": "lim", "x": x, "N": 930, "fb": "skip"}, out)
    for x in (0.0, 0.1, 0.2):
        for N in (910, 930):
            show("지정가 시가+%.1f%%, %d까지, 못사면 시장가" % (x, N), P.p_entry, {"mode": "open", "x": x, "N": N, "fb": "mkt"}, out)
    for N in (905, 910):
        show("첫 내린 봉 종가, %d까지" % N, P.p_entry, {"mode": "dip", "N": N, "fb": "mkt"}, out)
    for N in (910, 930):
        show("평균가 지정가, %d까지" % N, P.p_entry, {"mode": "vwap", "N": N, "fb": "mkt"}, out)
    show("절반 9:01 + 절반 9:05", P.p_split, {"mode": "t", "at": 905}, out)
    show("절반 9:01 + 절반 지정가−0.04×폭 9:10", P.p_split, {"mode": "lim", "x": 0.04, "N": 910, "fb": "mkt"}, out)


def branch_A(out):
    for cap in (1.0,):
        for T in (930, 1000, 1030):
            show("더 사기: %d까지 고가 돌파(1까지)" % T, P.p_add, {"how": "brk", "T": T, "cap": cap}, out)
        for T in (1000, 1030, 1100, 1300):
            show("더 사기: %d에 9:01값·평균가 위" % T, P.p_add, {"how": "conf", "T": T, "cap": cap}, out)
        for T in (1000, 1100):
            for dip in (0.2, 0.4):
                show("더 사기: %d에 9:01값+%.1f×폭·평균가 위" % (T, dip), P.p_add, {"how": "conf_up", "T": T, "dip": dip, "cap": cap}, out)
        for dip in (0.2, 0.4, 0.6):
            show("더 사기(물타기): 9:01값−%.1f×폭" % dip, P.p_add, {"how": "dip", "dip": dip, "cap": cap}, out)
        show("더 사기: 10시 뒤 평균가 찍고 반등", P.p_add, {"how": "vwap_bounce", "T": 1000, "cap": cap}, out)
    show("(비교) 출렁임 안 맞춤, 늘 1", P.p_entry, {"mode": "t", "at": 901, "vt": False}, out)


def branch_X(out):
    for y in (0.5, 1.0, 1.5):
        show("평균가 %.1f%% 아래 정리·다시 삼 2번" % y, P.p_exit, {"how": "vwap", "y": y}, out)
    show("평균가 1.0%% 아래 정리·다시 안 삼", P.p_exit, {"how": "vwap", "y": 1.0, "reent": 0}, out)
    for k in (0.3, 0.5, 0.8):
        show("고점에서 %.1f×폭 밀리면 정리" % k, P.p_exit, {"how": "trail", "k": k}, out)
    for k in (0.3, 0.5, 0.75, 1.0):
        show("산 값 −%.2f×폭 손절" % k, P.p_exit, {"how": "stop", "k": k}, out)
    for T in (1100, 1300, 1430):
        show("%d에 평균가 아래면 정리" % T, P.p_exit, {"how": "weakT", "T": T, "y": 0.0}, out)


def branch_R(out):
    show("(비교) 하는 날만", P.p_rest, {"how": "near", "pmin": 9, "gmin": 99}, out)
    for T in (930, 1000, 1030, 1100):
        for k in (0.2, 0.4):
            show("쉬는 날 %d 시가+%.1f×폭·평균가 위" % (T, k), P.p_rest, {"how": "mom", "T": T, "k": k}, out)
    for T in (1000,):
        for pmin in (0.45, 0.50):
            show("쉬는 날 %d 시가+0.2×폭 + pup2≥%.2f" % (T, pmin), P.p_rest, {"how": "mom", "T": T, "k": 0.2, "pmin": pmin}, out)
        show("쉬는 날 %d 시가+0.2×폭 + 코스닥 지수 시가 위" % T, P.p_rest, {"how": "mom", "T": T, "k": 0.2, "idx": "101"}, out)
    for pmin, gmin in ((0.55, 99), (0.52, 99), (0.50, 99), (9, 0.3), (0.52, 0.3)):
        show("아까운 날 pup2≥%.2f 또는 간격비≥%.1f 절반" % (pmin, gmin), P.p_rest, {"how": "near", "pmin": pmin, "gmin": gmin, "half": 0.5}, out)
    for pmin, gmin in ((0.50, 0.3),):
        show("아까운 날 + 10시 시가+0.1×폭·평균가 위", P.p_rest, {"how": "near_mom", "pmin": pmin, "gmin": gmin, "T": 1000, "k": 0.1}, out)
    for T in (930, 1000):
        show("쉬는 날 %d까지 고가 돌파·평균가 위" % T, P.p_rest, {"how": "orb", "T": T}, out)
    for pmin in (0.0, 0.45):
        show("쉬는 날 RSI70·거래량2.5배 pup2≥%.2f" % pmin, P.p_rest, {"how": "ride", "pmin": pmin}, out)


if __name__ == "__main__":
    out = []
    for b in sys.argv[1:]:
        print("==== 갈래 %s" % b, flush=True)
        globals()["branch_" + b](out)
        json.dump(out, open(os.path.join(OUT, "%s.json" % "_".join(sys.argv[1:])), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("변형 %d개" % COUNT["n"])
