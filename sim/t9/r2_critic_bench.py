"""팀 9 둘째 바퀴 · critic: 시험대 · 자료 문제의 확인에 쓴 계산과, 주장 2의 대조(쉬는 날에도 같은가). 주문 없음 · 읽기만.

  python3 -m sim.t9.r2_critic_bench

① 233160 · 233740: 일봉 저가가 9시 1분 뒤의 1분봉 저가보다 낮은 날(일봉 저가로 지정가 체결을 판정하면 부풀려지는가)
② 얇은 종목의 9시 1분 한 봉 거래대금(232080 · 244580 · 139260 대 233740 · 229200)
③ 주장 2의 대조: 첫 한 시간에 눌린 날의 10시 → 종가가 '산 날'에만 있는가, 쉬는 날에도 있는가(1시간봉 ~ 2025-12-31)
④ 주장 1의 해마다: 9시 1분 → 10시의 몫이 해마다 같은가(주장 1에서 이미 찍음) + 산 날 수를 반으로 갈라
⑤ 돌린 시험 수로 본 t 문턱(sim/t9/judge.py의 t_needed와 같은 식)
⑥ 10시 · 11시에 산 것이 기준의 몇 %인가, 해마다  ⑦ 일봉 저가 대 1분봉 길의 지정가 체결(맞춤 / 안 맞춤)
"""
import json
import os

from sim.t9 import r2_critic_lib as C
from sim.t9.judge import t_needed

mean, tstat, ms = C.mean, C.tstat, C.ms
OUT = {}


def b1():
    for code in ("233740", "233160", "122630", "229200"):
        E = C.Etf(code, C.LOCK_M)
        M = C.min_bars(code)
        G = C.buy_days(E, 1.0, "20251201", C.LOCK_M)
        n = bad = bad_tk = 0
        gap = []
        for g in G:
            B = M.get(g["d"])
            if not B or len(B) < 300:
                continue
            k = g["o"] / B[0][1]
            reg = [b for b in B if "0901" <= b[0] <= "1519"]
            lo = min(b[3] for b in reg) * k
            n += 1
            if g["l"] < lo - 1e-6:
                bad += 1
                gap.append((lo / g["l"] - 1) * 100)
                first_lo = B[0][3] * k
                bad_tk += abs(first_lo - g["l"]) < g["tk"] * 0.6
        OUT["b1_" + code] = {"days": n, "daily_low_below": bad, "of_which_first_minute": bad_tk, "mean_gap": mean(gap)}
        print("① %s 산 날 %d일: 일봉 저가 < 9시 1분 뒤 1분봉 저가인 날 %d일(그 가운데 첫 1분봉의 저가와 같은 날 %d일), 그런 날 평균 %.2f%% 낮다" % (code, n, bad, bad_tk, mean(gap)))


def b2():
    for code in ("233740", "229200", "232080", "244580", "139260", "091160", "122630"):
        M = C.min_bars(code)
        E = C.Etf(code, C.LOCK_M)
        G = {g["d"] for g in C.buy_days(E, 1.0, "20251201", C.LOCK_M, need_amt=False)}
        v = sorted(b[4] * b[5] / 1e8 for d, B in M.items() for b in B if b[0] == "0901")
        vg = sorted(b[4] * b[5] / 1e8 for d, B in M.items() if d in G for b in B if b[0] == "0901")
        if not v:
            print("② %s 1분봉 없음" % code)
            continue
        q = lambda a, p: a[int(p * (len(a) - 1))] if a else float("nan")
        OUT["b2_" + code] = {"days": len(v), "med": q(v, 0.5), "p10": q(v, 0.1), "buy_med": q(vg, 0.5), "buy_p10": q(vg, 0.1)}
        print("② %s 09:01 한 봉의 거래대금(억 원, 1분봉 %d일 ~ 2026-06): 가운데 %.1f · 아래 10%% %.2f | 사는 날 %d일 가운데 %.1f · 아래 10%% %.2f" % (code, len(v), q(v, 0.5), q(v, 0.1), len(vg), q(vg, 0.5), q(vg, 0.1)))


def b3():
    for code in ("233740", "229200", "122630"):
        E = C.Etf(code, C.LOCK_H)
        H = C.hour_bars(code)
        G = {g["d"]: g for g in C.buy_days(E, 1.0, "20231221", C.LOCK_H)}
        S = {"buy": ([], []), "rest": ([], [])}
        for d in E.d:
            if d < "20231221" or d not in H or len(H[d]) < 6 or H[d][0][0] != "0900" or d not in E.v5:
                continue
            o, h, l, c, v = E.B[d]
            B = C.scale(H[d], o / H[d][0][1])
            r = (c / (B[0][4] + C.tick(o)) - 1) * 100
            S["buy" if d in G else "rest"][0 if B[0][3] < o * (1 - 0.2 * E.v5[d] / 100) - 1e-9 else 1].append(r)
        OUT["b3_" + code] = {k: {"press": [len(v[0]), mean(v[0]), tstat(v[0])], "no": [len(v[1]), mean(v[1]), tstat(v[1])]} for k, v in S.items()}
        print("③ %s 10시 → 종가(%%): 산 날 · 눌린 %s / 안 눌린 %s  ||  쉬는 날 · 눌린 %s / 안 눌린 %s" % (code, ms(S["buy"][0]), ms(S["buy"][1]), ms(S["rest"][0]), ms(S["rest"][1])))
        a, b = S["buy"][0], S["rest"][0]
        import statistics as st, math
        se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
        print("     눌린 날끼리 산 날 − 쉬는 날: %+.3f%%p (t %+.1f)" % (mean(a) - mean(b), (mean(a) - mean(b)) / se))
        OUT["b3_" + code]["buy_minus_rest_press"] = [mean(a) - mean(b), (mean(a) - mean(b)) / se]


def b4():
    """④ 9시 1분의 실제 값(첫 1분봉 종가 + 한 칸) 대 모델 값으로 산 것의 계좌 합(1분봉 산 날 ~ 2026-06-30), 다리별."""
    for code, frac in (("233740", 1.0), ("229200", 0.7), ("122630", 1.0)):
        E = C.Etf(code, C.LOCK_M)
        M = C.min_bars(code)
        G = C.buy_days(E, frac, "20251201", C.LOCK_M)
        rows = []
        for g in G:
            B = M.get(g["d"])
            if not B or len(B) < 300:
                continue
            p1 = B[0][4] * g["o"] / B[0][1]
            rows.append((g, g["w"] * g["base"], g["w"] * C.ret(p1 + g["tk"], g["c"]), (p1 + g["tk"]) / g["o"] * 100 - 100, g["px"] / g["o"] * 100 - 100))
        df = [r[2] - r[1] for r in rows]
        by = {k: [sum(1 for r in rows if r[0]["leg"] == k), sum(r[2] - r[1] for r in rows if r[0]["leg"] == k)] for k in ("P", "G", "PG")}
        OUT["b4_" + code] = {"n": len(rows), "model": sum(r[1] for r in rows), "actual": sum(r[2] for r in rows), "diff": sum(df), "t": tstat(df), "slip_actual": mean([r[3] for r in rows]), "slip_model": mean([r[4] for r in rows]), "by_leg": by}
        print("④ %s × %.1f 산 날 %d일: 모델 값으로 산 합 %+.2f%% 대 실제 9시 1분(첫 1분봉 종가 + 한 칸) %+.2f%% → 차이 %+.2f%%p (t %+.1f) · 시가 대비 산 값 실제 %+.3f%% 대 모델 %+.3f%% · 다리별 차이 %s" % (
            code, frac, len(rows), sum(r[1] for r in rows), sum(r[2] for r in rows), sum(df), tstat(df), mean([r[3] for r in rows]), mean([r[4] for r in rows]),
            " · ".join("%s %d일 %+.2f" % (k, v[0], v[1]) for k, v in by.items())))


def b6():
    """⑥ 10시에 산 것이 기준의 몇 %인가, 해마다(1시간봉 ~ 2025-12-31). '늦으면 안 산 것과 같다'가 해마다 같은가."""
    for code, frac in (("233740", 1.0), ("229200", 0.7)):
        E = C.Etf(code, C.LOCK_H)
        H = C.hour_bars(code)
        G = C.buy_days(E, frac, "20231221", C.LOCK_H)
        Y = {}
        for g in G:
            B = H.get(g["d"])
            if not B or len(B) < 6:
                continue
            k = g["o"] / B[0][1]
            e = Y.setdefault(g["d"][:4], [0, 0.0, 0.0, 0.0])
            e[0] += 1
            e[1] += g["w"] * g["base"]
            e[2] += g["w"] * C.ret(B[0][4] * k + g["tk"], g["c"])
            e[3] += g["w"] * C.ret(B[1][4] * k + g["tk"], g["c"])
        OUT["b6_" + code] = Y
        print("⑥ %s × %.1f: " % (code, frac) + " · ".join("%s %d일 기준 %+.2f → 10시에 사면 %+.2f(%.0f%%) · 11시 %+.2f(%.0f%%)" % (y, e[0], e[1], e[2], 100 * e[2] / e[1] if e[1] else 0, e[3], 100 * e[3] / e[1] if e[1] else 0) for y, e in sorted(Y.items())))


def b7():
    """⑦ 일봉 저가로 본 눌림 지정가 체결 대 1분봉 길(9시 1분 뒤)의 체결 — 맞춤 / 안 맞춤. 233160의 어긋남이 값 맞춤 탓인가."""
    import math
    for code in ("233160", "233740", "122630"):
        E = C.Etf(code, C.LOCK_M)
        M = C.min_bars(code)
        G = C.buy_days(E, 1.0, "20251201", C.LOCK_M)
        for k in (0.25, 0.5):
            for al in (True, False):
                a = b = 0
                only = []
                for g in G:
                    B = M.get(g["d"])
                    if not B or len(B) < 300:
                        continue
                    f = g["o"] / B[0][1] if al else 1.0
                    L = math.floor(g["px"] * (1 - k * g["v5"] / 100) / g["tk"] + 1e-9) * g["tk"]
                    xd = g["l"] <= L - g["tk"]
                    xm = any(min(g["h"], max(g["l"], x[3] * f)) <= L - g["tk"] for x in B if "0901" <= x[0] <= "1519")
                    a += xd
                    b += xm
                    if xd and not xm:
                        only.append(g["d"])
                OUT["b7_%s_k%.2f_%s" % (code, k, "al" if al else "raw")] = {"daily": a, "minute": b, "daily_only": only}
                print("⑦ %s 눌림 %.2f폭 %s: 일봉 저가로는 체결 %d일 · 1분봉 길로는 %d일 · 일봉에만 %d일 %s" % (code, k, "맞춤 " if al else "안 맞춤", a, b, len(only), only))


def b5():
    T = {"entry": 1597, "scale": 692, "exit": 224, "pick": 63, "day": 529, "pension": 161, "sapal": 448, "첫 바퀴 전체": 3714}
    OUT["t_needed"] = {k: t_needed(n) for k, n in T.items()}
    print("⑤ 시험 수로 본 t 문턱(한쪽 5% ÷ 시험 수): " + " · ".join("%s %d번 → %.2f" % (k, n, t_needed(n)) for k, n in T.items()))


def main():
    b1(); print(); b2(); print(); b3(); print(); b4(); print(); b6(); print(); b7(); print(); b5()
    json.dump(OUT, open(os.path.join(C.OUT, "bench.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
