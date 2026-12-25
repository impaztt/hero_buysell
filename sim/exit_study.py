"""매도 규칙 비교(docs/handoff.md §4-64): 날 고르기 규칙이 '산다'라고 한 날, 9시 1분쯤 산 뒤 언제 · 어떻게 파는 것이 나은가.

지금 규칙은 무조건 종가(15:30 단일가)에 판다. 여기서는 **사는 날 · 사는 값 · 넣는 돈은 그대로 두고 파는 법만** 바꿔 같은 비용으로 잰다.
주문 없음. 사는 날과 넣는 돈은 sim/day_eval.py로 지금 규칙(sim/day_strats/base_cal2.py)을 돌려 얻는다(그래서 '종가에 팔기'는 그 값과 같다).

자료 셋(길수록 거칠다):
  일봉    2021 ~           고가 · 저가로 '고정 손절 · 고정 익절'만 볼 수 있다(같은 날 둘 다 닿으면 손절 먼저)
  1시간봉 2023-12-21 ~     야후(collect/data/newinfo/hour). 시각 매도 · 안 되면 정리 · 손절 · 따라가는 손절 · 익절 · 이익 잠그기
  1분봉   2025-12-01 ~     키움. 같은 규칙을 1분 단위로 + 평균가 규칙. 날이 적어(약 64일) 고르는 데 쓰지 않고 확인에만 쓴다

찾는 날 / 채점 날(1시간봉): ~ 2025-12-31 / 2026-01-01 ~ . 규칙은 찾는 날에서 고르고 채점 날 값으로 판단한다.
일봉의 손절 · 익절은 해마다 앞의 해들로만 거리를 골라(walk-forward) 그해에 대 본다.

그 밖에: 첫 30분 · 첫 한 시간의 저점을 깨면 팔기, 1분봉 지표로 팔기(RSI 과열 · 거래량이 실린 하락 봉 · 60 / 120분 평균 아래),
종가 대신 다음 날 시가에 팔기(overnight). 하루의 모양(가장 좋았던 때 · 나빴던 때, 시각별 평균 손익, 그 시각의 손익 → 남은 하루).

결과(2026-12-25, 233740 · 229200 · 233160 · 122630 · 091160): 종가에 파는 것을 찾는 날 · 채점 날 모두에서 이긴 규칙은 73가지 가운데
0 · 1 · 0 · 2 · 0가지이고 이긴 것도 차이가 +0.0 ~ +1.4%p(t 1.0 이하)다. 손절은 가장 나쁜 하루만 줄이고 합을 깎으며 줄어든 폭은 더 깊어진다.

파는 값(불리하게):
  손절 · 따라가는 손절   선에 닿은 봉에서 min(선, 그 봉의 시가) − 한 칸.  따라가는 선은 앞 봉까지의 고가로 정한다
  시각 매도 · 정리       그 시각 값 − 한 칸
  익절(지정가)           고가가 목표 + 한 칸 이상이어야 목표 값에 팔린 것으로 친다
  종가                   종가 단일가 그대로
  한 봉에서 손절과 익절이 같이 닿으면 손절로 친다. 수수료 한쪽 0.015%.
거리는 모두 '직전 5일 하루 폭(vol5, %)의 몇 배'로 적는다(이 규칙이 넣는 돈을 정할 때 쓰는 것과 같은 자).

  python3 -m sim.exit_study                 # 233740(일반) · 229200(퇴직연금 70%)
  python3 -m sim.exit_study --codes 233740,122630 --json out.json
"""
import argparse
import csv
import json
import math
import os
import sys

from sim import day_eval as DE

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "collect", "data")
FIND_UNTIL = "20251231"          # 1시간봉: 이 날까지 찾는 날, 그 뒤 채점 날
FEE = DE.FEE / 100.0
HOURS = ("1000", "1100", "1200", "1300", "1400")


# ---------------------------------------------------------------- 사는 날
def buy_days(code, frac=1.0, account="gen", a="20210101", b="99999999"):
    """지금 규칙이 산 날들: [{d, o, h, l, c, v5, px(산 값), w(넣은 비율), base(종가에 판 손익 %)}]"""
    D = DE.load_data()
    m = DE.load_strat(os.path.join(HERE, "day_strats", "base_cal2.py"))
    _, legs, _ = DE.run(m.make(dict(m.PARAMS, code=code, frac=frac)), D, account=account, a=a, b=b)
    out = []
    for g in legs:
        i = D.pos[g["d0"]]
        o, h, l, c = D.o[code][i], D.h[code][i], D.l[code][i], D.c[code][i]
        v5 = D.vol5[code][i]
        v5 = v5 if v5 == v5 else 3.0
        px = o * (1 + (DE.SLIP_K * v5 + DE.half_tick(o)) / 100)
        out.append({"d": g["d0"], "o": o, "h": h, "l": l, "c": c, "v5": v5, "px": px, "w": g["w"], "base": g["ret"], "tk": DE.tick(o)})
    return out


def ret(px, sell):
    return (sell * (1 - FEE)) / (px * (1 + FEE)) * 100 - 100


# ---------------------------------------------------------------- 하루의 길
def hour_paths(code):
    """{날: [(끝나는 시각, 시, 고, 저, 종)]} — 9시 봉은 '1000'에 끝난다. 마지막 봉은 14:00 ~ 15:00('1500')이다.
    15:00 ~ 15:20은 이 자료에 없다(1분봉이 있는 261일 가운데 241일에서 14시 봉 = 14:00 ~ 14:59로 확인). 그 20분의 손절 · 익절은 못 본다.
    값은 실제 값이다. 분배금으로 고친 일봉과 섞어 쓰기 전에 align()으로 그날 시가에 맞춘다."""
    p = os.path.join(DATA, "newinfo", "hour", code + ".csv")
    if not os.path.exists(p):
        return {}
    R = {}
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["time"] >= "1500":                             # 종가 뒤에 붙는 한 줄(값이 종가 하나뿐)
                continue
            R.setdefault(r["date"], []).append((r["time"], float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    out = {}
    for d, B in R.items():
        B.sort()
        out[d] = [("%02d00" % (int(t[:2]) + 1), o, h, l, c) for (t, o, h, l, c) in B]
    return out


def min_paths(code):
    """{날: (첫 봉, [(끝나는 시각, 시, 고, 저, 종, 량)])} — 산 뒤(첫 1분 다음)부터 종가 단일가 앞(15:19)까지. 첫 봉은 평균가 계산에만 쓴다."""
    p = os.path.join(DATA, "kiwoom_min_%s.csv" % code)
    if not os.path.exists(p):
        return {}
    R = {}
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            R.setdefault(r["tm"][:8], []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    out = {}
    for d, B in R.items():
        if len(B) < 300:
            continue
        cut = "1620" if any(b[0] == "1630" for b in B) else "1520"
        reg = [b for b in B if b[0] < cut]
        nxt = lambda t: "%02d%02d" % divmod(int(t[:2]) * 60 + int(t[2:]) + 1, 60)
        out[d] = (reg[0], [(nxt(t), o, h, l, c, v) for (t, o, h, l, c, v) in reg[1:]])
    return out


def align(paths, G):
    """하루의 길(실제 값)을 그날 일봉 시가(분배금으로 고친 값)에 맞춘다: 봉마다 × (일봉 시가 ÷ 그날 첫 값).
    분배금을 주는 ETF는 둘이 0.2 ~ 5.5% 어긋난다(229200 · 233160 · 091160 · 069500. 233740 · 122630은 같다).
    안 맞추면 산 값(일봉)과 장중 값(실제)의 비가 그만큼 틀려서 시각 매도 · 손절 · 익절이 모두 한쪽으로 치우친다.
    paths: hour_paths의 {날: [봉]} 또는 min_paths의 {날: (첫 봉, [봉])}. G에 없는 날은 그대로 둔다."""
    O = {g["d"]: g["o"] for g in G}
    sc = lambda b, k: (b[0], b[1] * k, b[2] * k, b[3] * k, b[4] * k) + tuple(b[5:])
    out = {}
    for d, v in paths.items():
        if d not in O:
            out[d] = v
            continue
        if isinstance(v, tuple):                                 # (첫 봉, [봉])
            k = O[d] / v[0][1] if v[0][1] > 0 else 1.0
            out[d] = (sc(v[0], k), [sc(b, k) for b in v[1]])
        else:
            k = O[d] / v[0][1] if v and v[0][1] > 0 else 1.0
            out[d] = [sc(b, k) for b in v]
    return out


def rsi_series(closes, n=14):
    """와일더 RSI. 앞의 n개는 None."""
    out, ag, al = [None] * len(closes), None, None
    for k in range(1, len(closes)):
        ch = closes[k] - closes[k - 1]
        up, dn = max(ch, 0.0), max(-ch, 0.0)
        if k <= n:
            ag, al = (ag or 0.0) + up / n, (al or 0.0) + dn / n
            if k < n:
                continue
        else:
            ag, al = (ag * (n - 1) + up) / n, (al * (n - 1) + dn) / n
        out[k] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def with_ind(first, bars):
    """산 뒤의 1분봉마다 그 분까지의 지표를 붙인다: (끝 시각, 시, 고, 저, 종, 량, {rsi1, rsi5, vwap, ma60, ma120, vr})."""
    allb = [first] + [(None,) + tuple(b[1:6]) for b in bars]
    cl = [b[4] for b in allb]
    r1 = rsi_series(cl)
    c5 = [cl[k] for k in range(4, len(cl), 5)]
    r5s = rsi_series(c5)
    out, pv, vv = [], 0.0, 0.0
    for k, b in enumerate(allb):
        pv += (b[2] + b[3] + b[4]) / 3 * b[5]
        vv += b[5]
        if k == 0:
            continue
        j = (k + 1) // 5 - 1                                     # 이 분까지 끝난 5분봉의 번호
        prev = [x[5] for x in allb[max(0, k - 20):k]]
        ind = {"rsi1": r1[k], "rsi5": r5s[j] if j >= 0 else None, "vwap": pv / vv if vv else b[4],
               "ma60": sum(cl[k - 59:k + 1]) / 60 if k >= 59 else None, "ma120": sum(cl[k - 119:k + 1]) / 120 if k >= 119 else None,
               "vr": b[5] / (sum(prev) / len(prev)) if prev and sum(prev) > 0 else 0.0}
        out.append(tuple(bars[k - 1][:6]) + (ind,))
    return out


def clip(bars, lo, hi):
    """일봉의 저가 ~ 고가 밖으로 나간 값(튄 값)을 잘라 낸다."""
    f = lambda x: min(hi, max(lo, x))
    return [(b[0], f(b[1]), f(b[2]), f(b[3]), f(b[4])) + tuple(b[5:]) for b in bars]


# ---------------------------------------------------------------- 파는 규칙
def sim_exit(rule, px, v5, tk, bars, close):
    """→ (판 값, 까닭, 시각).  rule의 거리는 vol5의 배수.
    stop 고정 손절 · trail 따라가는 손절(trail_after: 그만큼 오른 뒤부터) · take 익절 · lock 그만큼 오르면 손절선을 lock_to(기본 본전)로
    at 그 시각에 무조건 · cut_at 그 시각에 산 값 대비 cut_below(배수)보다 아래면 정리"""
    u = v5 / 100.0
    stop = px * (1 - rule["stop"] * u) if rule.get("stop") else None
    take = px * (1 + rule["take"] * u) if rule.get("take") else None
    hi, locked, orb = px, None, None
    for b in bars:
        t, o, h, l, c = b[0], b[1], b[2], b[3], b[4]
        ind = b[6] if len(b) > 6 else None
        s = stop
        if rule.get("orb") and t != "close" and t <= rule["orb"]:   # 첫 구간의 저점을 모은다(그 시각까지)
            orb = l if orb is None else min(orb, l)
        elif rule.get("orb") and orb is not None:
            s = max(s or 0.0, orb - tk)
        if rule.get("trail") and hi >= px * (1 + rule.get("trail_after", 0.0) * u):
            s = max(s or 0.0, hi * (1 - rule["trail"] * u))
        if locked is not None:
            s = max(s or 0.0, locked)
        if s and l <= s:
            return min(s, o) - tk, "stop", t
        if take and h >= take + tk:
            return take, "take", t
        hi = max(hi, h)
        if rule.get("lock") and locked is None and hi >= px * (1 + rule["lock"] * u):
            locked = px * (1 + rule.get("lock_to", 0.0) * u)
        if t != "close":
            if rule.get("at") == t:
                return c - tk, "time", t
            if rule.get("cut_at") == t and c < px * (1 + rule.get("cut_below", 0.0) * u):
                return c - tk, "cut", t
            if ind is not None:                                  # 지표로 파는 규칙(1분봉만): 그 분 종가 − 한 칸
                if rule.get("rsi1") and ind["rsi1"] is not None and ind["rsi1"] >= rule["rsi1"] and c > px:
                    return c - tk, "rsi", t
                if rule.get("rsi5") and ind["rsi5"] is not None and ind["rsi5"] >= rule["rsi5"] and c > px:
                    return c - tk, "rsi", t
                if rule.get("volsell") and ind["vr"] >= rule["volsell"] and c < o and c < ind["vwap"]:
                    return c - tk, "vol", t
                if rule.get("ma") and t >= "1000" and ind["ma%d" % rule["ma"]] is not None and c < ind["ma%d" % rule["ma"]]:
                    return c - tk, "ma", t
    return close, "close", "close"


def sim_vwap(rule, px, tk, first, bars, close):
    """평균가 규칙(1분봉만): 09:30 뒤 1분봉 종가가 그날 평균가보다 x% 아래면 다음 봉 시가 − 한 칸에 팔고,
    re > 0이면 평균가 위로 오면 다음 봉 시가 + 한 칸에 다시 산다(장 끝 30분 전까지, re번까지). → (손익 %, 판 횟수)"""
    x, re_max, t0 = rule["vwap"], rule.get("re", 0), rule.get("from", "0930")
    pv = (first[2] + first[3] + first[4]) / 3 * first[5]
    vv = first[5]
    tot, pos, bp, pend, re, n = 0.0, True, px, None, 0, 0
    for k, b in enumerate(bars):
        t, o, h, l, c, v = b[:6]
        if pend == "sell":
            tot += ret(bp, o - tk)
            pos, n = False, n + 1
        elif pend == "buy":
            bp, pos, re = o + tk, True, re + 1
        pend = None
        pv += (h + l + c) / 3 * v
        vv += v
        vw = pv / vv if vv else c
        if pos:
            if t >= t0 and k < len(bars) - 1 and c < vw * (1 - x / 100.0):
                pend = "sell"
        elif re < re_max and k < len(bars) - 30 and c > vw:
            pend = "buy"
    if pos:
        tot += ret(bp, close)
    return tot, n


def rules(minute=False):
    """[(갈래, 이름, 규칙)]. 거리는 vol5의 배수."""
    R = [("기준", "종가에 판다(지금)", {})]
    for t in (("0930",) if minute else ()) + HOURS + (("1430", "1500", "1519") if minute else ()):
        R.append(("시각", "%s:%s에 판다" % (t[:2], t[2:]), {"at": t}))
    for t in HOURS:
        for x in (-0.5, -0.25, -0.1, 0.0, 0.1):
            R.append(("안 되면 정리", "%s시에 산 값 %s 아래면 정리" % (t[:2], "%+.2f폭" % x if x else "±0"), {"cut_at": t, "cut_below": x}))
    for k in (0.15, 0.25, 0.35, 0.5, 0.75, 1.0, 1.5):
        R.append(("손절", "손절 −%.2f폭" % k, {"stop": k}))
    for k in (0.25, 0.35, 0.5, 0.75, 1.0, 1.5):
        R.append(("따라가는 손절", "고점에서 −%.2f폭" % k, {"trail": k}))
    for a in (0.5, 1.0):
        for k in (0.35, 0.5, 0.75):
            R.append(("오른 뒤 따라가기", "+%.1f폭 오른 뒤 고점에서 −%.2f폭" % (a, k), {"trail": k, "trail_after": a}))
    for k in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
        R.append(("익절", "익절 +%.2f폭" % k, {"take": k}))
    for k in (0.25, 0.5, 0.75, 1.0, 1.5):
        R.append(("절반 익절", "절반은 +%.2f폭에, 절반은 종가" % k, {"mix": [(0.5, {"take": k}), (0.5, {})]}))
    for k in (0.25, 0.5, 0.75, 1.0):
        R.append(("이익 잠그기", "+%.2f폭 오르면 손절선을 본전으로" % k, {"lock": k}))
        R.append(("이익 잠그기", "+%.2f폭 오르면 손절선을 +%.2f폭으로" % (k, k / 2), {"lock": k, "lock_to": k / 2}))
    for s in (0.5, 0.75):
        for k in (1.0, 1.5):
            R.append(("손절 + 익절", "손절 −%.2f폭 · 익절 +%.2f폭" % (s, k), {"stop": s, "take": k}))
    R.append(("첫 구간 저점", "첫 한 시간(~ 10:00)의 저점을 깨면 판다", {"orb": "1000"}))
    if minute:
        R.append(("첫 구간 저점", "첫 30분(~ 09:30)의 저점을 깨면 판다", {"orb": "0930"}))
        for x in (80, 85, 90):
            R.append(("RSI 과열", "1분봉 RSI %d 이상이면 판다(이익일 때)" % x, {"rsi1": x}))
        for x in (70, 75, 80, 85):
            R.append(("RSI 과열", "5분봉 RSI %d 이상이면 판다(이익일 때)" % x, {"rsi5": x}))
        for x in (75, 80):
            R.append(("RSI 과열", "절반은 5분봉 RSI %d에, 절반은 종가" % x, {"mix": [(0.5, {"rsi5": x}), (0.5, {})]}))
        for k in (3, 5, 8):
            R.append(("거래량 실린 하락", "거래량 %d배 음봉(평균가 아래)이면 판다" % k, {"volsell": k}))
        for n in (60, 120):
            R.append(("이동평균", "10시 뒤 %d분 평균 아래면 판다" % n, {"ma": n}))
        for x in (0.5, 1.0, 1.5):
            R.append(("평균가", "평균가보다 %.1f%% 아래면 판다" % x, {"vwap": x}))
            R.append(("평균가", "평균가보다 %.1f%% 아래면 팔고 위로 오면 다시 삼(2번까지)" % x, {"vwap": x, "re": 2}))
    return R


def day_ret(rule, g, path, first=None):
    """그 날 그 규칙의 손익 %(넣은 돈 대비)와 까닭."""
    if "mix" in rule:
        rs = [(w, day_ret(r, g, path, first)) for w, r in rule["mix"]]
        return sum(w * r[0] for w, r in rs), rs[0][1][1], rs[0][1][2]
    if "vwap" in rule:
        r, n = sim_vwap(rule, g["px"], g["tk"], first, path, g["c"])
        return r, "vwap" if n else "close", ""
    sell, why, t = sim_exit(rule, g["px"], g["v5"], g["tk"], path, g["c"])
    return ret(g["px"], sell), why, t


# ---------------------------------------------------------------- 셈
def stat(xs):
    n = len(xs)
    if not n:
        return {"n": 0, "sum": 0.0, "mean": 0.0, "worst": 0.0, "win": 0, "mdd": 0.0}
    cum = peak = dd = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    return {"n": n, "sum": sum(xs), "mean": sum(xs) / n, "worst": min(xs), "win": sum(x > 0 for x in xs), "mdd": dd}


def paired(a, b):
    """a − b의 평균과 t(날마다 짝지어)."""
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    if n < 3:
        return 0.0, 0.0
    m = sum(d) / n
    v = sum((x - m) ** 2 for x in d) / (n - 1)
    return m, (m / math.sqrt(v / n) if v > 0 else 0.0)


def evaluate(G, paths, RL, firsts=None):
    """→ {이름: {"fam", "rule", "days": [(날, 계좌 대비 %, 까닭, 시각)]}}. paths에 없는 날은 뺀다."""
    out, P = {}, {}
    for g in G:
        if g["d"] in paths:
            P[g["d"]] = clip(paths[g["d"]], g["l"], g["h"])
            if firsts:
                P[g["d"]] = with_ind(firsts[g["d"]], P[g["d"]])
    for fam, name, rule in RL:
        rows = []
        for g in G:
            if g["d"] not in paths:
                continue
            p = P[g["d"]]
            r, why, t = day_ret(rule, g, p, firsts.get(g["d"]) if firsts else None)
            rows.append((g["d"], g["w"] * r, why, t))
        out[name] = {"fam": fam, "rule": rule, "days": rows}
    return out


def table(E, split=None, base="종가에 판다(지금)"):
    """규칙마다 찾는 날 · 채점 날의 합 · 기준과의 차이. split이 없으면 한 구간."""
    B = E[base]["days"]
    rows = []
    for name, e in E.items():
        r = {"fam": e["fam"], "name": name}
        for key, ok in (("find", lambda d: split is None or d <= split), ("test", lambda d: split is not None and d > split)):
            xs = [x[1] for x in e["days"] if ok(x[0])]
            bs = [x[1] for x in B if ok(x[0])]
            s = stat(xs)
            m, t = paired(xs, bs)
            s.update({"d_sum": s["sum"] - sum(bs), "d_t": t, "early": sum(x[2] != "close" for x in e["days"] if ok(x[0]))})
            r[key] = s
        rows.append(r)
    return rows


def best_by_family(T):
    """갈래마다 찾는 날 합이 가장 큰 규칙 하나."""
    best = {}
    for r in T:
        if r["fam"] == "기준":
            continue
        if r["fam"] not in best or r["find"]["sum"] > best[r["fam"]]["find"]["sum"]:
            best[r["fam"]] = r
    return list(best.values())


# ---------------------------------------------------------------- 일봉: 손절 · 익절을 해마다 앞의 해들로 골라
def daily_wf(G, fam_rules, test_years):
    """fam_rules: [(이름, 규칙)] 가운데 그해 앞의 해들 합이 가장 큰 것을 골라 그해에 쓴다. → (해마다 [고른 이름, 기준 합, 고른 것 합], 날마다 (기준, 고른 것))"""
    def r1(rule, g):
        return g["w"] * day_ret(rule, g, [("close", g["o"], g["h"], g["l"], g["c"])])[0]
    per, pairs = [], []
    for y in test_years:
        tr = [g for g in G if g["d"][:4] < y]
        te = [g for g in G if g["d"][:4] == y]
        if len(tr) < 20 or not te:
            continue
        name, rule = max(fam_rules, key=lambda nr: sum(r1(nr[1], g) for g in tr))
        b, x = [r1({}, g) for g in te], [r1(rule, g) for g in te]
        per.append([y, name, sum(b), sum(x), len(te)])
        pairs += list(zip(b, x))
    return per, pairs


# ---------------------------------------------------------------- 하루의 모양: 얼마나 올랐다 내려오는가, 지금 손익이 남은 하루를 말해 주는가
def shape(G, paths):
    """산 날마다 가장 좋았던 때(MFE) · 가장 나빴던 때(MAE) · 종가(산 값 대비 %, 비용 전)와 고점 · 저점이 난 시각."""
    out = []
    for g in G:
        if g["d"] not in paths:
            continue
        p = clip(paths[g["d"]], g["l"], g["h"])
        hi = max(p, key=lambda b: b[2])
        lo = min(p, key=lambda b: b[3])
        out.append({"d": g["d"], "v5": g["v5"], "mfe": (hi[2] / g["px"] - 1) * 100, "mae": (lo[3] / g["px"] - 1) * 100, "fin": (g["c"] / g["px"] - 1) * 100,
                    "t_hi": hi[0], "t_lo": lo[0], "w": g["w"]})
    return out


BINS = [(-9, -0.5), (-0.5, -0.2), (-0.2, 0.0), (0.0, 0.2), (0.2, 0.5), (0.5, 9)]


def outlook(G, paths, times=HOURS):
    """그 시각에 산 값 대비 손익(vol5의 배수)이 어느 칸인가 → 그때부터 종가까지의 평균(%, 비용 전)과 t. '지금 손익이 남은 하루를 말해 주는가'."""
    out = []
    for t in times:
        cells = {b: [] for b in BINS}
        for g in G:
            p = paths.get(g["d"])
            if not p:
                continue
            c = next((b[4] for b in p if b[0] == t), None)
            if c is None:
                continue
            z = (c / g["px"] - 1) * 100 / g["v5"]
            for b in BINS:
                if b[0] <= z < b[1]:
                    cells[b].append((g["c"] / c - 1) * 100)
        row = {"t": t, "cells": []}
        for b in BINS:
            xs = cells[b]
            n = len(xs)
            m = sum(xs) / n if n else 0.0
            v = sum((x - m) ** 2 for x in xs) / (n - 1) if n > 1 else 0.0
            row["cells"].append({"lo": b[0], "hi": b[1], "n": n, "mean": m, "t": m / math.sqrt(v / n) if v > 0 else 0.0, "up": sum(x > 0 for x in xs)})
        out.append(row)
    return out


def profile(G, paths, times=HOURS):
    """그 시각의 손익(산 값 대비 %, 비용 전)의 평균: 모든 산 날 / 이익으로 끝난 날 / 손실로 끝난 날."""
    out = []
    for t in times + ("close",):
        row = {"t": t}
        for key, pick in (("all", lambda g: True), ("win", lambda g: g["c"] > g["px"]), ("lose", lambda g: g["c"] <= g["px"])):
            xs = []
            for g in G:
                p = paths.get(g["d"])
                if not p or not pick(g):
                    continue
                c = g["c"] if t == "close" else next((b[4] for b in p if b[0] == t), None)
                if c is not None:
                    xs.append((c / g["px"] - 1) * 100)
            row[key] = sum(xs) / len(xs) if xs else 0.0
            row["n_" + key] = len(xs)
        out.append(row)
    return out


def overnight(code, G):
    """종가에 팔지 않고 다음 날 시가(단일가)에 판다면: 산 날 종가 → 다음 날 시가의 %(파는 수수료는 어느 쪽이든 같아 뺀다)."""
    D = DE.load_data()
    rows = []
    for g in G:
        i = D.pos[g["d"]]
        if i + 1 >= len(D.days) or D.o[code][i + 1] != D.o[code][i + 1]:
            continue
        rng = g["h"] - g["l"]
        rows.append({"d": g["d"], "r": (D.o[code][i + 1] / g["c"] - 1) * 100, "day": (g["c"] / g["px"] - 1) * 100, "pos": (g["c"] - g["l"]) / rng if rng > 0 else 0.5})
    anyn = [(D.o[code][i + 1] / D.c[code][i] - 1) * 100 for i in range(len(D.days) - 1)
            if D.days[i] >= G[0]["d"] and D.c[code][i] == D.c[code][i] and D.o[code][i + 1] == D.o[code][i + 1]]

    def one(name, xs):
        if len(xs) < 5:
            return None
        m = sum(xs) / len(xs)
        sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))
        return {"name": name, "n": len(xs), "mean": m, "t": m / (sd / math.sqrt(len(xs))) if sd > 0 else 0.0, "up": sum(x > 0 for x in xs), "worst": min(xs), "sum": sum(xs)}
    out = [one("산 날 전부", [r["r"] for r in rows]), one("이익으로 끝난 날", [r["r"] for r in rows if r["day"] > 0]), one("손실로 끝난 날", [r["r"] for r in rows if r["day"] <= 0]),
           one("종가가 그날 범위의 위쪽 20%", [r["r"] for r in rows if r["pos"] >= 0.8]), one("종가가 그날 범위의 아래쪽 20%", [r["r"] for r in rows if r["pos"] <= 0.2])]
    out += [one(y + "년", [r["r"] for r in rows if r["d"][:4] == y]) for y in sorted({r["d"][:4] for r in rows})]
    out.append(one("견줌: 같은 기간의 모든 밤", anyn))
    return [o for o in out if o]


# ---------------------------------------------------------------- 찍기
def f(x, w=7, p=2):
    return ("%+*.*f" % (w, p, x)).replace("-", "−")


def show(T, title, two=True, top=None):
    print("\n" + title)
    print("  %-46s %s%s" % ("규칙", "찾는 날: 합 · 기준 대비(t) · 가장 나쁜 날 · 일찍 판 날" if two else "합 · 기준 대비(t) · 가장 나쁜 날 · 줄어든 폭 · 일찍 판 날", "   |  채점 날: 같은 순서" if two else ""))
    rows = T if top is None else top
    for r in rows:
        a = r["find"]
        s = "  %-46s %s%% %s(%s) %s%% %3d" % (r["name"][:46], f(a["sum"]), f(a["d_sum"]), f(a["d_t"], 5, 1), f(a["worst"], 6), a["early"])
        if two:
            b = r["test"]
            s += "   |  %s%% %s(%s) %s%% %3d" % (f(b["sum"]), f(b["d_sum"]), f(b["d_t"], 5, 1), f(b["worst"], 6), b["early"])
        else:
            s = "  %-46s %s%% %s(%s) %s%% %s%% %3d" % (r["name"][:46], f(a["sum"]), f(a["d_sum"]), f(a["d_t"], 5, 1), f(a["worst"], 6), f(a["mdd"], 6), a["early"])
        print(s)


def study(code, frac=1.0, account="gen", quiet=False):
    G = buy_days(code, frac, account)
    res = {"code": code, "frac": frac, "n_days": len(G), "from": G[0]["d"], "to": G[-1]["d"]}
    say = (lambda *a: None) if quiet else print
    say("\n" + "=" * 110)
    say("%s · 넣는 비율 %.0f%% · 산 날 %d일(%s ~ %s) · 종가에 팔기 합 %s%%" % (code, frac * 100, len(G), G[0]["d"], G[-1]["d"], f(sum(g["w"] * g["base"] for g in G))))

    # 1) 일봉: 손절 · 익절 · 둘 다 (해마다 앞의 해들로 고름)
    ys = sorted({g["d"][:4] for g in G})[1:]
    fams = {"손절": [(n, r) for fa, n, r in rules() if fa == "손절"], "익절": [(n, r) for fa, n, r in rules() if fa == "익절"],
            "절반 익절": [(n, r) for fa, n, r in rules() if fa == "절반 익절"], "손절 + 익절": [(n, r) for fa, n, r in rules() if fa == "손절 + 익절"]}
    res["daily"] = {}
    say("\n[일봉 %s ~ ] 거리를 해마다 앞의 해들로 골라 그해에 썼을 때(기준 = 종가에 팔기)" % ys[0])
    for fam, fr in fams.items():
        per, pairs = daily_wf(G, fr, ys)
        b, x = [p[0] for p in pairs], [p[1] for p in pairs]
        m, t = paired(x, b)
        res["daily"][fam] = {"per": per, "base": stat(b), "rule": stat(x), "d_t": t}
        say("  %-10s 기준 %s%% → %s%% (차이 %s, t %s) · 가장 나쁜 날 %s → %s%% · 줄어든 폭 %s → %s%%   %s" % (
            fam, f(sum(b)), f(sum(x)), f(sum(x) - sum(b)), f(t, 5, 1), f(min(b), 6), f(min(x), 6), f(stat(b)["mdd"], 6), f(stat(x)["mdd"], 6),
            " ".join("%s:%s" % (p[0], p[1].replace("손절 ", "").replace("익절 ", "").replace("절반은 ", "½")[:14]) for p in per)))
    # 고정 값으로 본 전체 표(고르지 않고 그대로)
    Ed = {}
    for fam, name, rule in rules():
        if fam in ("기준", "손절", "익절", "절반 익절", "손절 + 익절"):
            Ed[name] = {"fam": fam, "rule": rule, "days": [(g["d"], g["w"] * day_ret(rule, g, [("close", g["o"], g["h"], g["l"], g["c"])])[0],
                                                             day_ret(rule, g, [("close", g["o"], g["h"], g["l"], g["c"])])[1], "") for g in G]}
    Td = table(Ed)
    res["daily_fixed"] = Td
    if not quiet:
        show(Td, "[일봉 %s ~ %s, %d일] 고정 값 그대로(고르지 않음)" % (G[0]["d"][:4], G[-1]["d"][:4], len(G)), two=False)

    res["overnight"] = overnight(code, G)
    say("\n[일봉] 종가에 팔지 않고 다음 날 시가에 판다면(산 날 종가 → 다음 날 시가 %)")
    for o in res["overnight"]:
        say("  %-26s %4d밤 · 평균 %s%% (t %s) · 오른 밤 %2.0f%% · 가장 나쁜 밤 %s%% · 합 %s%%" % (o["name"], o["n"], f(o["mean"], 6, 3), f(o["t"], 4, 1), 100 * o["up"] / o["n"], f(o["worst"], 6), f(o["sum"], 6, 1)))

    # 2) 1시간봉
    HP = align(hour_paths(code), G)
    Gh = [g for g in G if g["d"] in HP]
    if Gh:
        E = evaluate(Gh, HP, rules())
        T = table(E, FIND_UNTIL)
        res["hour"] = {"n_find": T[0]["find"]["n"], "n_test": T[0]["test"]["n"], "from": Gh[0]["d"], "table": T, "best": best_by_family(T),
                       "both": [r["name"] for r in T if r["fam"] != "기준" and r["find"]["d_sum"] > 0 and r["test"]["d_sum"] > 0],
                       "days": {n: e["days"] for n, e in E.items()}}
        if not quiet:
            show(T, "[1시간봉 %s ~ ] 찾는 날 %d일(~ %s) · 채점 날 %d일" % (Gh[0]["d"], T[0]["find"]["n"], FIND_UNTIL, T[0]["test"]["n"]))
            show(T, "[1시간봉] 갈래마다 찾는 날에 가장 좋았던 규칙 → 채점 날", top=[T[0]] + res["hour"]["best"])
            print("  찾는 날 · 채점 날 모두 기준보다 나은 규칙: %d / %d" % (len(res["hour"]["both"]), len(T) - 1))
        res["shape_hour"] = shape(Gh, HP)
        res["outlook_hour"] = outlook(Gh, HP)
        res["profile_hour"] = profile(Gh, HP)
        if not quiet:
            S = res["shape_hour"]
            for nm, pick in (("모든 산 날", lambda s: True), ("이익으로 끝난 날", lambda s: s["fin"] > 0), ("손실로 끝난 날", lambda s: s["fin"] <= 0)):
                xs = [s for s in S if pick(s)]
                if xs:
                    av = lambda k: sum(s[k] for s in xs) / len(xs)
                    print("  %-12s %3d일 · 가장 좋았던 때 %s%% · 가장 나빴던 때 %s%% · 종가 %s%% · 고점에서 내준 것 %s%%p" % (nm, len(xs), f(av("mfe"), 6), f(av("mae"), 6), f(av("fin"), 6), f(av("mfe") - av("fin"), 6)))
            print("  시각별 평균 손익(산 값 대비 %): " + " · ".join("%s %s" % (r["t"], f(r["all"], 5)) for r in res["profile_hour"])
                  + "  |  이익 날: " + " ".join(f(r["win"], 5) for r in res["profile_hour"]) + "  |  손실 날: " + " ".join(f(r["lose"], 5) for r in res["profile_hour"]))
            print("\n[1시간봉] 그 시각의 손익(하루 폭의 배수) 칸마다, 그때부터 종가까지의 평균 %(비용 전) · 날 수 · t")
            print("  시각   " + "  ".join("%13s" % ("%+.1f ~ %+.1f" % b if abs(b[0]) < 9 and abs(b[1]) < 9 else ("%+.1f 아래" % b[1] if b[0] < -8 else "%+.1f 위" % b[0])) for b in BINS))
            for row in res["outlook_hour"]:
                print("  %s  " % row["t"] + "  ".join("%s(%2d,%s)" % (f(c["mean"], 6), c["n"], f(c["t"], 4, 1)) for c in row["cells"]))

    # 3) 1분봉
    MP = align(min_paths(code), G)
    Gm = [g for g in G if g["d"] in MP]
    if Gm:
        paths = {d: v[1] for d, v in MP.items()}
        firsts = {d: v[0] for d, v in MP.items()}
        E = evaluate(Gm, paths, rules(minute=True), firsts)
        T = table(E)
        res["minute"] = {"n": len(Gm), "from": Gm[0]["d"], "table": T, "days": {n: e["days"] for n, e in E.items()}}
        res["shape_min"] = shape(Gm, paths)
        if not quiet:
            show(T, "[1분봉 %s ~ , %d일] 같은 규칙을 1분 단위로(확인용, 고르는 데 쓰지 않음)" % (Gm[0]["d"], len(Gm)), two=False)
            a = [(g["c"] / paths[g["d"]][-1][4] - 1) * 100 for g in Gm]
            print("  15:19 → 종가 단일가: 평균 %s%% · 오른 날 %d / %d" % (f(sum(a) / len(a), 6, 3), sum(x > 0 for x in a), len(a)))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="233740,229200")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {}
    for c in a.codes.split(","):
        pen = c == "229200"
        out[c] = study(c, frac=0.7 if pen else 1.0, account="pen" if pen else "gen")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fo:
            json.dump(out, fo, ensure_ascii=False)
        print("\n저장:", a.json)


if __name__ == "__main__":
    sys.exit(main())
