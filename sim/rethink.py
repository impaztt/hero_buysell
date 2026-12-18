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
import json
import math
import os
import statistics as stt

from sim import recal as RC

DATA = RC.DATA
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
    days = [d for d in sorted(P) if P[d].get("pup2") is not None and all(d in day[c] for c in ("233740", "229200")) and d <= "20261217"]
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


def load_plan(data=DATA):
    """새 기본 규칙(B)의 해마다의 매개변수 {해: {"a", "g"}}. collect/data/rethink.json이 없으면 그 자리에서 고른다."""
    path = os.path.join(data, "rethink.json")
    if os.path.exists(path):
        return {y: {"a": v["a"], "g": v["g"]} for y, v in json.load(open(path, encoding="utf-8"))["params"]["B"].items()}
    P, days, gz, day, night, vol5, above = material()
    return {y: {"a": v["a"], "g": v["g"]} for y, v in plan(P, days, gz, day, night, above)["B"].items()}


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
        ag = max(((a, g) for a in GRID_A for g in GRID_G),
                 key=lambda q: (round(sum(mean_day[d] for d in tr if P[d]["pup2"] >= q[0] or gz[d] >= q[1]), 9), -q[0], -q[1]))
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
    prm = plan(P, days, gz, day, night, above)
    print("해마다 앞의 해들로 고른 매개변수")
    for k, nm in (("A", "A 지금"), ("B", "B 크게 오름"), ("C", "C B + 밤")):
        print("   %-10s %s" % (nm, " · ".join("%s a%.2f%s%s" % (y[2:], v["a"], "" if v["g"] >= 99 else " g%.1f" % v["g"], "" if k != "C" else (" 밤 안 함" if v["n"] == -1 else " 밤마다" if v["n"] == 0 else " 밤 %d일 평균 위" % v["n"])) for y, v in prm[k].items())))
    rules = [("A 지금", "A", False), ("A + 출렁임에 맞춘 돈", "A", True), ("B 크게 오름도 산다", "B", False), ("B + 출렁임에 맞춘 돈", "B", True), ("C B + 밤에도 든다", "C", False), ("C + 출렁임에 맞춘 돈", "C", True)]
    out = {"made": "2026-12-18", "params": prm, "rules": {}}
    for c, f, label in (("233740", 1.0, "KODEX 코스닥150레버리지 · 넣는 비율 100%"), ("229200", 0.7, "KODEX 코스닥150 · 70%"), ("091160", 0.7, "KODEX 반도체 · 70%"),
                        ("232080", 0.7, "TIGER 코스닥150 · 70%"), ("122630", 1.0, "KODEX 레버리지 · 100%"), ("069500", 0.7, "KODEX 200 · 70%")):
        print("\n%s — 2022-01 ~ 2026-12, 1,000만 원 복리, 9시 1분에 산다고 보고 비용 뺌" % label)
        print("   %-22s %9s %8s %8s %9s %10s %7s %7s %9s %9s | 해마다" % ("규칙", "합", "1년", "줄어든 폭", "가장 나쁜 날", "1년에 든 날", "−3%↓ 날", "12개월+", "가장 나쁜 12개월", "좋은 10일 빼면"))
        for nm, key, vt in rules:
            s = summary(run(c, f, days, P, gz, day, night, vol5, above, prm[key], vt))
            out["rules"].setdefault(c, {})[nm] = s
            print("   %-22s %+8.1f%% %+7.1f%% %7.1f%% %8.1f%% %5.0f(낮 %3.0f · 밤 %3.0f) %5d %6.0f%% %8.1f%% %+8.1f%% | %s" % (
                nm, s["ret"], s["cagr"], s["mdd"], s["worst"], s["in_n"], s["day_n"], s["night_n"], s["big_loss"], s["pos12"], s["worst12"], s["no10"], " ".join("%s %+5.1f" % (y[2:], v) for y, v in s["yearly"].items())))
    json.dump(out, open(os.path.join(DATA, "rethink.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n→ " + os.path.join(DATA, "rethink.json"))


if __name__ == "__main__":
    main()
