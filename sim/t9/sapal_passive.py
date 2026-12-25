#!/usr/bin/env python3
"""팀 9 · sapal S1 · S2: 지정가(줄 서기)로 사면 정말 한 칸을 아끼는가 — 채워짐 · 역선택 · 양쪽 지정가 왕복. 주문 없음.

  python3 -m sim.t9.sapal_passive s1      # 매 분 정각에 매수 1호가에 줄 서기 대 같은 순간 시장가
  python3 -m sim.t9.sapal_passive s2      # 줄 서서 사고 k칸 위에 줄 서서 팔기(왕복)

자료: 키움 실제 틱(collect/data/kiwoom_ticks_<종목>_<날>.csv: 시각 · 값 · 수량). 종목마다 날짜순 앞 60%(틱 시험대 sim/sapal_eval.py의 찾는 날)만 읽는다.
호가는 자료에 없다. 한 칸이 큰 종목(233740 · 233160)은 호가 간격이 거의 늘 한 칸이라, 값의 움직임으로 체결 방향을 짐작한다(sim/rules.py의 줄 서기와 같다):
  직전과 다른 값보다 높게 찍혔으면 매수 체결(= 매도 1호가에서), 낮으면 매도 체결(= 매수 1호가에서).
  매수 1호가 = 마지막 체결이 매도 체결이면 그 값, 매수 체결이면 그 값 − 1칸. 매도 1호가 = 매수 1호가 + 1칸.
줄 서기 체결(내 앞의 줄 Q주): 건 뒤 2초부터 살아 있다.
  매수: 내 값보다 낮게 찍히면 바로 그 값에 체결. 내 값에 매도 체결로 찍힌 수량이 Q를 넘으면 체결. Q = 0이면 '내 값에 한 번만 찍혀도'(낙관).
  매도: 거울(내 값보다 높게 찍히거나, 내 값에 매수 체결로 찍힌 수량이 Q를 넘으면).
시장가: 그 순간의 매도 1호가(매수) · 매수 1호가(매도), 그 뒤 1초 안에 더 불리한 값이 찍혔으면 그 값.
수수료 한쪽 0.015%. 122630은 한 칸이 0.01%이고 호가 간격이 여러 칸이라 이 짐작이 거칠다(견줌으로만).
"""
import bisect
import json
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import ticks as T  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "sapal")
FEE = 0.00015
TRAIN_FRAC = 0.6
LAT = 2


def tick_of(p):
    return 5 if p >= 2000 else 1


def load(code):
    """찾는 날만: [(날, 한 칸 원, 초[], 칸[], 수량[], 방향[])] — 같은 초 · 같은 값의 체결은 하나로 합친다."""
    raw = [(d, rows) for d, (_, rows) in T.load_days(DATA, code).items() if rows and not T.broken(rows)]
    k = round(len(raw) * TRAIN_FRAC)
    out = []
    for d, rows in raw[:k]:
        tk = tick_of(rows[0][1])
        S, P, Q, SD = [], [], [], []
        cur, prev = 1, None
        for t, p, q in rows:
            if p % tk:
                continue
            s = t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100
            lv = p // tk
            if prev is not None and lv != prev:
                cur = 1 if lv > prev else -1
            if S and S[-1] == s and prev == lv:
                Q[-1] += q
            else:
                S.append(s); P.append(lv); Q.append(q); SD.append(cur)
            prev = lv
        out.append((d, tk, S, P, Q, SD))
    return out, [d for d, _ in raw[k:]]


def bid_at(P, SD, j):
    return P[j] if SD[j] < 0 else P[j] - 1


def mkt_buy(S, P, SD, t):
    """t초에 시장가 매수: 매도 1호가, 그 뒤 1초 안에 더 높게 찍혔으면 그 값."""
    i = bisect.bisect_right(S, t)
    a = bid_at(P, SD, i - 1) + 1
    while i < len(S) and S[i] <= t + 1:
        if P[i] > a:
            a = P[i]
        i += 1
    return a


def mkt_sell(S, P, SD, t):
    i = bisect.bisect_right(S, t)
    b = bid_at(P, SD, i - 1)
    while i < len(S) and S[i] <= t + 1:
        if P[i] < b:
            b = P[i]
        i += 1
    return b


def px_at(S, P, t):
    i = bisect.bisect_right(S, t) - 1
    return P[max(i, 0)]


def passive_buy(S, P, Q, SD, t0, life, queue):
    """t0에 매수 1호가에 줄을 선다 → (건 값, 채워진 초 또는 None)."""
    j = bisect.bisect_right(S, t0) - 1
    b = bid_at(P, SD, j)
    q = queue
    i = bisect.bisect_left(S, t0 + LAT)
    end = t0 + life
    n = len(S)
    while i < n and S[i] <= end:
        p = P[i]
        if p < b:
            return b, S[i]
        if p == b and SD[i] < 0:
            q -= Q[i]
            if q < 0 or queue == 0:
                return b, S[i]
        i += 1
    return b, None


def s1(codes=("233740", "233160", "122630")):
    res = {}
    for code in codes:
        days, held = load(code)
        res[code] = {"days": [d[0] for d in days], "held_out_days": held, "cells": {}}
        print("\n#### %s · 찾는 날 %d일(%s ~ %s) · 남겨 둔 날 %d일" % (code, len(days), days[0][0], days[-1][0], len(held)))
        tk0 = days[0][1]
        pct = tk0 / (days[0][3][0] * tk0) * 100
        print("한 칸 = %.3f%%" % pct)
        print("  Q(앞줄)  수명  주문    채워짐   채워질 때까지(초, 가운데)  시장가보다 싸게 산 폭(칸): 모두 / 채워진 것 / 못 채운 것   채워진 뒤 값 − 산 값(칸) 1분 · 5분 · 30분   같은 때 아무 때나의 흐름(칸) 5분 · 30분")
        for queue in (0, 50000, 100000, 200000):
            for life in (60, 300):
                n = fill = 0
                adv_all, adv_f, adv_u, ttf = [], [], [], []
                mo = {60: [], 300: [], 1800: []}
                un = {300: [], 1800: []}
                per_day = []
                for d, tk, S, P, Q, SD in days:
                    t0, tend = S[0] + 60, S[-1] - 1800
                    t0 = (t0 // 60) * 60
                    da = []
                    t = t0
                    while t <= tend:
                        m = mkt_buy(S, P, SD, t)
                        b, tf = passive_buy(S, P, Q, SD, t, life, queue)
                        n += 1
                        ref = px_at(S, P, t)
                        for h in un:
                            un[h].append(px_at(S, P, t + h) - ref)
                        if tf is None:
                            c = mkt_buy(S, P, SD, t + life)
                            adv_u.append(m - c)
                        else:
                            fill += 1
                            c = b
                            adv_f.append(m - c)
                            ttf.append(tf - t)
                            for h in mo:
                                mo[h].append(px_at(S, P, tf + h) - b)
                        adv_all.append(m - c)
                        da.append(m - c)
                        t += 60
                    per_day.append((d, st.mean(da)))
                mean = lambda v: st.mean(v) if v else float("nan")
                cell = {"orders": n, "fill": fill / n, "ttf_med": st.median(ttf) if ttf else None, "adv_all": mean(adv_all), "adv_fill": mean(adv_f), "adv_unfilled": mean(adv_u),
                        "mo60": mean(mo[60]), "mo300": mean(mo[300]), "mo1800": mean(mo[1800]), "drift300": mean(un[300]), "drift1800": mean(un[1800]),
                        "tick_pct": pct, "adv_all_pct": mean(adv_all) * pct, "days_pos": sum(x > 0 for _, x in per_day), "per_day": per_day}
                res[code]["cells"]["q%d_l%d" % (queue, life)] = cell
                print("  %6d  %4d  %5d   %5.1f%%   %6s   %+6.3f / %+6.3f / %+6.3f   %+6.3f · %+6.3f · %+6.3f   %+6.3f · %+6.3f   (날마다 플러스 %d/%d, %+.4f%%)" % (
                    queue, life, n, 100 * fill / n, "%.0f" % cell["ttf_med"] if ttf else "-", cell["adv_all"], cell["adv_fill"], cell["adv_unfilled"],
                    cell["mo60"], cell["mo300"], cell["mo1800"], cell["drift300"], cell["drift1800"], cell["days_pos"], len(per_day), cell["adv_all_pct"]))
    json.dump(res, open(os.path.join(OUT, "s1_passive.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return res


def round_trips(day, k, stop, queue, life=300):
    """하루: 줄 서서 사고(수명 life, 매 분 정각에 다시 건다) → 산 값 + k칸에 줄 서서 판다. stop칸 밀리면 시장가. → [(산 초, 산 칸, 판 초, 판 칸, 까닭)]"""
    d, tk, S, P, Q, SD = day
    n = len(S)
    tend = S[-1] - 60
    out = []
    t = ((S[0] + 60) // 60) * 60
    while t < tend - 600:
        b, tf = passive_buy(S, P, Q, SD, t, min(life, tend - t), queue)
        if tf is None:
            t += life
            continue
        tgt = b + k
        q = queue
        i = bisect.bisect_left(S, tf + LAT)
        sold = None
        while i < n and S[i] <= tend:
            p = P[i]
            if p > tgt:
                sold = (S[i], tgt, "limit"); break
            if p == tgt and SD[i] > 0:
                q -= Q[i]
                if q < 0 or queue == 0:
                    sold = (S[i], tgt, "limit"); break
            if stop and p <= b - stop:
                sold = (S[i], min(p - 1, mkt_sell(S, P, SD, S[i])), "stop"); break
            i += 1
        if sold is None:
            sold = (tend, P[-1] - 1, "eod")
        out.append((tf, b, sold[0], sold[1], sold[2]))
        t = ((sold[0] + 60) // 60) * 60
    return out


def s2(codes=("233740", "233160")):
    res = {}
    for code in codes:
        days, held = load(code)
        res[code] = {}
        print("\n#### %s · 찾는 날 %d일(%s ~ %s)" % (code, len(days), days[0][0], days[-1][0]))
        print("  Q(앞줄)  k칸  손절   왕복   하루   지정가로 팔림  손절  장 끝   왕복 하나 평균 %(수수료 뒤)   하루 합 %(왕복마다 계좌의 10%)  가장 나쁜 날   플러스인 날")
        for queue in (0, 50000, 100000, 200000):
            for k in (1, 2, 3):
                for stop in (2, 4, 0):
                    rets, why, daily = [], {"limit": 0, "stop": 0, "eod": 0}, []
                    for day in days:
                        tk = day[1]
                        tr = round_trips(day, k, stop, queue)
                        rr = [((s * (1 - FEE) - b * (1 + FEE)) / b) * 100 for (_, b, _, s, _) in tr]
                        for x in tr:
                            why[x[4]] += 1
                        rets += rr
                        daily.append((day[0], sum(rr) * 0.10))
                    n = len(rets)
                    cell = {"trips": n, "mean": st.mean(rets) if rets else 0, "limit": why["limit"], "stop": why["stop"], "eod": why["eod"],
                            "day_sum": sum(x for _, x in daily), "worst": min(x for _, x in daily), "pos_days": sum(x > 0 for _, x in daily), "days": len(daily), "daily": daily}
                    res[code]["q%d_k%d_s%d" % (queue, k, stop)] = cell
                    print("  %6d   %d    %s   %5d  %5.1f   %5.1f%%  %5.1f%%  %4.1f%%   %+8.4f   %+8.3f   %+7.3f   %d/%d" % (
                        queue, k, ("%d칸" % stop) if stop else "없음", n, n / len(days), 100 * why["limit"] / max(n, 1), 100 * why["stop"] / max(n, 1), 100 * why["eod"] / max(n, 1),
                        cell["mean"], cell["day_sum"], cell["worst"], cell["pos_days"], len(daily)))
    json.dump(res, open(os.path.join(OUT, "s2_roundtrip.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return res


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    (s1 if (sys.argv[1:] or ["s1"])[0] == "s1" else s2)()
