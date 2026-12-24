#!/usr/bin/env python3
"""로직 다시 고민(§4-39): 후보 규칙을 '해마다 그 앞의 해들로만' 매개변수를 골라 2021 ~ 2026년에 대 본다.

  python -m sim.rethink            표를 찍고 collect/data/rethink.json을 쓴다(먼저 python -m sim.recal로 collect/data/long/을 받아 둔다)

계기: 코스닥150레버리지 2026-12-07(−5.6%) · 12-10(−3.3%)이 크게 잃었고, 들어가는 날이 1년에 40일쯤으로 적다.
두 날은 밤사이 크게 올라 시작한(+2.8% · +5.3%) 날이었다. 그러나 8년으로 보면 크게 올라 시작한 날은 장중에도 더 오르는 쪽이었다(§4-39).

재료(모두 그 시각에 알 수 있는 값)
  낮(시가 → 종가, 9시 1분에 산다고 보고 늦게 사는 비용 · 수수료를 뺌)
    pup2       그날 아침의 낮에 오를 가능성(sim/study_dayup.py, 해마다 앞의 해로만 배움)
    gz         밤사이 간격 ÷ 직전 5일 평균 하루 폭(코스닥150레버리지 기준). 크게 올라 시작했는지
  밤(종가 → 다음 날 시가, 종가 동시호가에 사서 시가 동시호가에 판다. 수수료만 뺌)
    코스닥 지수 종가가 n일 평균 위인지(그날 종가 무렵에 안다)
  넣는 돈(출렁임에 맞춤): min(1, 그 종목의 앞 2년 하루 폭 가운데 값 ÷ 직전 5일 하루 폭). 크게 출렁이는 때에 덜 넣는다. 매개변수를 고르지 않는다.

후보 규칙(괄호 안의 값은 해마다 앞의 해들로 고른다. 목표: 코스닥 · 반도체 다섯(RC.BASKET)의 평균 손익 합)
  A 지금      오를 가능성 ≥ (a)
  B 크게 오름  오를 가능성 ≥ (a) 또는 간격 ≥ (g) × 하루 폭
  C B + 밤     B에 더해, 코스닥 지수가 (n)일 평균 위인 밤은 종가에 사서 다음 날 시가에 판다((n)이 '안 함'일 수도 있다)
  …V           위에 출렁임에 맞춘 돈을 더한 것
"""
import copy
import datetime
import json
import math
import os
import statistics as stt

from sim import recal as RC

DATA = RC.DATA
# 사용자가 못박은 해의 기준(§4-59 · §4-60). 해마다 고른 값을 이 값으로 덮어쓴다. 비어 있으면 고른 값 그대로다.
#   예: PIN = {"2027": {"a": 0.58}}   ← 2027년의 오를 가능성 기준을 0.58로(간격 기준 g는 고른 값 그대로)
# 그해의 첫 장이 열리기 전에만 정한다(이미 지나간 날이 있는 해를 못박으면 과거 성적이 바뀐다). 정한 사람 · 날 · 까닭을 이 줄 옆에 적는다.
# rethink.json의 "params"에는 덮어쓴 값이, "picked"에는 고른 값이 남는다(sim.verify V2b는 고른 값을 다시 확인한다).
PIN = {}
SHOW = RC.BASKET + ["122630", "069500"]
GRID_A = RC.GRID + (1.01,)                          # 1.01 = 오를 가능성은 쓰지 않음
GRID_G = (0.4, 0.5, 0.6, 0.8, 1.0, 99.0)            # 99 = 크게 오름은 쓰지 않음
GRID_N = (0, 20, 60, 120, -1)                       # 0 = 밤마다, -1 = 밤에는 들지 않음
FEE2 = RC.FEE2


def tstat(a):
    return stt.mean(a) / (stt.stdev(a) / math.sqrt(len(a))) if len(a) > 2 and stt.stdev(a) > 0 else 0.0


def material():
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    D = {c: RC.load(c) for c in SHOW}
    day = RC.day_returns(SHOW, real=True)
    night, vol5 = {}, {}
    for c in SHOW:
        ds = sorted(D[c])
        night[c] = {ds[i]: (D[c][ds[i]][0] / D[c][ds[i - 1]][3] - 1) * 100 - FEE2 for i in range(1, len(ds))}     # 그날 시가에 끝나는 밤
        vol5[c] = {ds[j]: stt.mean((D[c][q][1] - D[c][q][2]) / D[c][q][0] * 100 for q in ds[j - 5:j]) for j in range(5, len(ds))}
    K = RC.load("KOSDAQ")
    kd = sorted(K)
    above = {n: {} for n in (20, 60, 120)}
    for i in range(1, len(kd)):                     # kd[i]의 시가에 끝나는 밤: 그 앞날(kd[i-1]) 종가에 정한다
        for n in above:
            if i - 1 >= n - 1:
                above[n][kd[i]] = K[kd[i - 1]][3] > stt.mean(K[q][3] for q in kd[i - n:i])
    days = [d for d in sorted(P) if P[d].get("pup2") is not None and all(d in day[c] for c in ("233740", "229200"))]
    gz = {d: P[d]["gap"] / P[d]["vol5"] if P[d].get("vol5") else 0.0 for d in days}
    return P, days, gz, day, night, vol5, above


def vol_weights(days, daily, live_open=None):
    """날짜별 넣는 돈의 비율(0 ~ 1, 출렁임에 맞춤): min(1, 그 종목의 앞 2년(그해 앞의 두 해) 하루 폭 가운데 값 ÷ 직전 5일 평균 하루 폭).
    daily: {날짜: (시, 고, 저, 종, …)}. 앞 2년 자료가 60일 안 되면 1. 자료가 없는 날은 None. 마지막 날이 일봉에 없고 live_open이 있으면(오늘) 어제까지의 5일로."""
    ds = sorted(daily)
    pos = {d: i for i, d in enumerate(ds)}
    v5 = {ds[j]: stt.mean((daily[q][1] - daily[q][2]) / daily[q][0] * 100 for q in ds[j - 5:j]) for j in range(5, len(ds))}
    ref = {}
    out = []
    for n, d in enumerate(days):
        y = d[:4]
        if y not in ref:
            v = [x for q, x in v5.items() if str(int(y) - 2) <= q[:4] < y]
            ref[y] = stt.median(v) if len(v) >= 60 else None
        if d in pos:
            cur = v5.get(d)
        elif live_open and n == len(days) - 1 and len(ds) >= 5 and d > ds[-1]:
            cur = stt.mean((daily[q][1] - daily[q][2]) / daily[q][0] * 100 for q in ds[-5:])
        else:
            out.append(None)
            continue
        out.append(1.0 if not ref[y] or not cur else min(1.0, ref[y] / cur))
    return out


def pinned(prm, pin=None):
    """고른 매개변수 {규칙: {해: {"a", "g", …}}}에 못박은 값을 덮어쓴 것과, 바뀐 곳 {해: {칸: [고른 값, 못박은 값]}}(규칙 B 기준)."""
    pin = PIN if pin is None else pin
    out, changed = copy.deepcopy(prm), {}
    for y, fix in pin.items():
        y = str(y)                                   # 2027로 적어도 "2027"로 읽는다
        for rule in out:
            if y not in out[rule]:
                continue
            for k, v in fix.items():
                if k == "g" and rule == "A":         # A는 '크게 오른 시작을 쓰지 않는' 비교용 규칙이다(g 99). 못박은 간격 기준은 B · C에만 넣는다
                    continue
                if k in out[rule][y] and out[rule][y][k] != v:
                    if rule == "B":
                        changed.setdefault(y, {})[k] = [out[rule][y][k], v]
                    out[rule][y][k] = v
    return out, changed


def pin_unused(prm, pin=None):
    """못박았는데 어디에도 들어가지 않는 것 [(해, 칸)]: 해가 고른 해에 없거나 칸 이름이 a · g가 아닐 때. 조용히 넘어가지 않게 sim.rethink가 알린다.
    (실시간 길의 load_plan은 예외를 내지 않는다 — 잘못 적은 한 줄로 그림자 매매가 죽지 않게.)"""
    pin = PIN if pin is None else pin
    bad = []
    for y, fix in pin.items():
        rows = [r[str(y)] for r in prm.values() if str(y) in r]
        bad += [(y, k) for k in fix if k not in ("a", "g") or not any(k in r for r in rows)]
    return bad


def load_plan(data=DATA):
    """새 기본 규칙(B)의 해마다의 매개변수 {해: {"a", "g"}}. collect/data/rethink.json이 없으면 그 자리에서 고른다. 못박은 값(PIN)이 있으면 덮어쓴다."""
    path = os.path.join(data, "rethink.json")
    if os.path.exists(path):
        B = {y: {"a": v["a"], "g": v["g"]} for y, v in json.load(open(path, encoding="utf-8"))["params"]["B"].items()}
    else:
        P, days, gz, day, night, vol5, above = material()
        B = {y: {"a": v["a"], "g": v["g"]} for y, v in plan(P, days, gz, day, night, above)["B"].items()}
    return pinned({"B": B})[0]["B"]


def go_b(p, prm):
    """새 기본 규칙(B)으로 그날 사는가. p: 그날의 판단 값(pup2 · gap · vol5), prm: {해: {"a", "g"}}의 그해 값."""
    if prm is None or p.get("pup2") is None:
        return False
    gz = p["gap"] / p["vol5"] if p.get("vol5") else 0.0
    return p["pup2"] >= prm["a"] or gz >= prm["g"]


def plan(P, days, gz, day, night, above):
    """해마다 앞의 해들로 고른 매개변수 → {해: {"a", "g", "n"}}. A는 a만, B는 a · g, C는 a · g · n."""
    mean_day = {d: stt.mean([day[c][d] for c in RC.BASKET if d in day[c]]) for d in days}
    mean_night = {d: stt.mean([night[c][d] for c in RC.BASKET if d in night[c]]) for d in days}
    years = sorted({d[:4] for d in days})
    out = {"A": {}, "B": {}, "C": {}}
    for y in years + [str(int(years[-1]) + 1)]:
        prev = [q for q in years if q < y]
        if len(prev) < RC.MIN_YEARS:
            continue
        tr = [d for d in days if d[:4] in prev]
        a = max(RC.GRID, key=lambda a: (round(sum(mean_day[d] for d in tr if P[d]["pup2"] >= a), 9), -a))
        out["A"][y] = {"a": a, "g": 99.0, "n": -1}
        # 점수 하나의 꼭대기가 아니라 이웃(앞뒤 한 칸씩, 3 × 3)의 평균이 가장 높은 곳을 고른다(고원의 가운데).
        # 2026-12-21 검증: 모델 난수만 바꿔도 꼭대기가 0.55 · 0.58 · 0.60으로 옮겨 다녔고, 이렇게 고르면 두 난수 묶음이 해마다 같은 값을 골랐다(§4-49).
        S = {(a, g): sum(mean_day[d] for d in tr if P[d]["pup2"] >= a or gz[d] >= g) for a in GRID_A for g in GRID_G}

        def smooth(i, j):
            v = [S[(GRID_A[ii], GRID_G[jj])] for ii in (i - 1, i, i + 1) for jj in (j - 1, j, j + 1) if 0 <= ii < len(GRID_A) and 0 <= jj < len(GRID_G)]
            return sum(v) / len(v)
        bi, bj = max(((i, j) for i in range(len(GRID_A)) for j in range(len(GRID_G))), key=lambda q: (round(smooth(*q), 9), -GRID_A[q[0]], -GRID_G[q[1]]))
        ag = (GRID_A[bi], GRID_G[bj])
        out["B"][y] = {"a": ag[0], "g": ag[1], "n": -1}
        def nsum(n):
            return sum(mean_night[d] for d in tr if (n == 0 or (n > 0 and above[n].get(d))))
        n = max(GRID_N, key=lambda n: (round(nsum(n), 9) if n != -1 else 0.0, n == -1))
        out["C"][y] = {"a": ag[0], "g": ag[1], "n": n}
    return out


def run(c, f, days, P, gz, day, night, vol5, above, prm, vt=False, a="20220101", b="20261231"):
    """한 종목을 넣는 비율 f로 복리. → 날짜별 [날, 그날 %, 낮에 들었나, 밤에 들었나]."""
    ds = [d for d in days if a <= d <= b and d in day[c]]
    W = dict(zip(ds, vol_weights(ds, RC.load(c)))) if vt else {}
    rows = []
    for d in ds:
        p = prm.get(d[:4])
        if p is None:
            continue
        w = (W.get(d) or 1.0) if vt else 1.0
        go_n = p["n"] != -1 and (p["n"] == 0 or bool(above[p["n"]].get(d))) and d in night[c]
        go_d = P[d]["pup2"] >= p["a"] or gz[d] >= p["g"]
        r = (1 + f * w * night[c][d] / 100 if go_n else 1.0) * (1 + f * w * day[c][d] / 100 if go_d else 1.0) - 1
        rows.append((d, r * 100, go_d, go_n))
    return rows


def summary(rows):
    E, pk, mdd = 1.0, 1.0, 0.0
    for _, r, _, _ in rows:
        E *= 1 + r / 100
        pk = max(pk, E)
        mdd = min(mdd, (E / pk - 1) * 100)
    yrs = (len(rows) / 245.0) or 1
    months = sorted({d[:6] for d, *_ in rows})
    first = {}
    for k, (d, *_) in enumerate(rows):
        first.setdefault(d[:6], k)
    eq, e = [], 1.0
    for _, r, _, _ in rows:
        e *= 1 + r / 100
        eq.append(e)
    win = []
    for k in range(len(months) - 11):
        i0 = first[months[k]]
        i1 = (first[months[k + 12]] if k + 12 < len(months) else len(rows)) - 1
        win.append(eq[i1] / (eq[i0 - 1] if i0 else 1.0) - 1)
    top = sorted((r for _, r, *_ in rows), reverse=True)[:10]
    e10 = E
    for r in top:
        e10 /= 1 + r / 100
    yearly = {}
    for d, r, _, _ in rows:
        yearly[d[:4]] = yearly.get(d[:4], 1.0) * (1 + r / 100)
    return {"ret": (E - 1) * 100, "cagr": (E ** (1 / yrs) - 1) * 100, "mdd": mdd, "worst": min(r for _, r, *_ in rows), "worst_d": min(rows, key=lambda x: x[1])[0],
            "day_n": sum(g for _, _, g, _ in rows) / yrs, "night_n": sum(n for *_, n in rows) / yrs, "in_n": sum(1 for _, _, g, n in rows if g or n) / yrs,
            "pos12": sum(w > 0 for w in win) / len(win) * 100 if win else 0, "worst12": min(win) * 100 if win else 0, "no10": (e10 - 1) * 100,
            "big_loss": sum(1 for _, r, *_ in rows if r <= -3), "yearly": {y: round((v - 1) * 100, 1) for y, v in yearly.items()}}


def main():
    P, days, gz, day, night, vol5, above = material()
    picked = plan(P, days, gz, day, night, above)
    prm, changed = pinned(picked)
    print("해마다 앞의 해들로 고른 매개변수")
    for k, nm in (("A", "A 지금"), ("B", "B 크게 오름"), ("C", "C B + 밤")):
        print("   %-10s %s" % (nm, " · ".join("%s a%.2f%s%s" % (y[2:], v["a"], "" if v["g"] >= 99 else " g%.1f" % v["g"], "" if k != "C" else (" 밤 안 함" if v["n"] == -1 else " 밤마다" if v["n"] == 0 else " 밤 %d일 평균 위" % v["n"])) for y, v in prm[k].items())))
    rules = [("A 지금", "A", False), ("A + 출렁임에 맞춘 돈", "A", True), ("B 크게 오름도 산다", "B", False), ("B + 출렁임에 맞춘 돈", "B", True), ("C B + 밤에도 든다", "C", False), ("C + 출렁임에 맞춘 돈", "C", True)]
    for y, ch in sorted(changed.items()):
        print("   못박은 기준(사용자가 정함): %s년 %s%s" % (y, " · ".join("%s %s → %s" % (k, a, b) for k, (a, b) in ch.items()),
                                                  "" if y > days[-1][:4] else "  !! 이미 지나간 날이 있는 해다. 과거 성적이 바뀐다"))
    for y, k in pin_unused(picked):
        print("   !! 못박은 값이 적용되지 않았다: PIN[%r][%r] — 해는 \"2027\"처럼 고른 해 가운데 하나, 칸은 a · g만 적는다" % (y, k))
    out = {"made": datetime.date.today().isoformat(), "params": prm, "rules": {}}
    if changed:
        out["picked"], out["pinned"] = picked, changed
    for c, f, label in (("233740", 1.0, "KODEX 코스닥150레버리지 · 넣는 비율 100%"), ("229200", 0.7, "KODEX 코스닥150 · 70%"), ("091160", 0.7, "KODEX 반도체 · 70%"),
                        ("232080", 0.7, "TIGER 코스닥150 · 70%"), ("122630", 1.0, "KODEX 레버리지 · 100%"), ("069500", 0.7, "KODEX 200 · 70%")):
        print("\n%s — 2022-01 ~ 2026-12, 1,000만 원 복리, 9시 1분에 산다고 보고 비용 뺌" % label)
        print("   %-22s %9s %8s %8s %9s %10s %7s %7s %9s %9s | 해마다" % ("규칙", "합", "1년", "줄어든 폭", "가장 나쁜 날", "1년에 든 날", "−3%↓ 날", "12개월+", "가장 나쁜 12개월", "좋은 10일 빼면"))
        for nm, key, vt in rules:
            s = summary(run(c, f, days, P, gz, day, night, vol5, above, prm[key], vt))
            out["rules"].setdefault(c, {})[nm] = s
            print("   %-22s %+8.1f%% %+7.1f%% %7.1f%% %8.1f%% %5.0f(낮 %3.0f · 밤 %3.0f) %5d %6.0f%% %8.1f%% %+8.1f%% | %s" % (
                nm, s["ret"], s["cagr"], s["mdd"], s["worst"], s["in_n"], s["day_n"], s["night_n"], s["big_loss"], s["pos12"], s["worst12"], s["no10"], " ".join("%s %+5.1f" % (y[2:], v) for y, v in s["yearly"].items())))
    tmp = os.path.join(DATA, "rethink.json.tmp")     # 반쯤 쓴 파일을 남기지 않는다(그림자 매매 · 웹이 이 파일을 읽는다)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(DATA, "rethink.json"))
    print("\n→ " + os.path.join(DATA, "rethink.json"))


if __name__ == "__main__":
    main()
