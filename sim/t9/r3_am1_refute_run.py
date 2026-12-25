"""팀 9 셋째 바퀴 · am1 묶음 반박자: r2_legsexit_am1(사는 날 9:05에 사서 10:00에 파는 한 번짜리)을 깨 보는 계산. 주문 없음 · 읽기만.

  python3 -m sim.t9.r3_am1_refute_run check     (가) 검증자 · 시험대 · 틱과 맞대기, 손으로 두 날
  python3 -m sim.t9.r3_am1_refute_run lines     (나) 비용 두 배 · 흔들기 · 다른 종목 · 옛 기간(1시간봉)
  python3 -m sim.t9.r3_am1_refute_run chance    (다) 아무 날 2,000번 · 쉬는 날 · 깃발 밀기 · 시각 밀기
  python3 -m sim.t9.r3_am1_refute_run why       (라) 까닭이 틀렸다면 보였을 것
  python3 -m sim.t9.r3_am1_refute_run ops       (마) 멈춘 값 · 틱으로 본 체결 · 늦게 열리는 날
읽는 법은 collect/data/team9/r3/am1_refute_prereg.txt에 먼저 적었다. 값은 바꾸지 않는다(흔들기는 전부 낸다).
"""
import csv
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim.t9 import r3_am1_refute_lib as L  # noqa: E402

CODE = "233740"
PERIODS = (("찾는 기간", L.FIND), ("잠근 기간", L.LOCK))


def col(R, k):
    return [r[k] for r in R]


def head(R, name=""):
    b, c, s = L.brief(col(R, "base")), L.brief(col(R, "cand")), L.brief(col(R, "same"))
    print(L.fmt("지금 규칙(9시 1분 px → 종가)", b))
    print(L.fmt("후보(9:05 + 칸 → 10:00 − 칸)", c))
    print(L.fmt("같은 돈(9시 1분 px → 10:00)", s))
    d = [y - x for x, y in zip(col(R, "base"), col(R, "cand"))]
    print("  차이 %+.2f%%p(날 단위 t %+.2f) · 합의 비율 %s · 90%% 선 %s · 사는 시각의 몫 %+.2f · 파는 시각의 몫 %+.2f" % (
        sum(d), L.tval(d), L.ratio_txt(c["sum"], b["sum"]), "채움" if L.line90(c["sum"], b["sum"]) else "못 채움",
        c["sum"] - s["sum"], s["sum"] - b["sum"]))
    return b, c, s


# ================================================================ (가)
def part_check():
    print("== (가) 검증자의 계산 점검 ==")
    for nm, (lo, hi), path in (("찾는 기간", L.FIND, "r2_legsexit_am1_find.csv"), ("잠근 기간", L.LOCK, "r2_legsexit_am1_lock.csv")):
        R = L.run(CODE, lo, hi)
        V = {}
        with open(os.path.join(L.OUT, path), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                V[r["d"]] = (float(r["base"]), float(r["cand"]))
        mine = {r["d"]: (r["base"], r["cand"]) for r in R}
        both = sorted(set(V) & set(mine))
        print("[%s] 내 쪽 %d일 · 검증자 %d일 · 겹침 %d일 · 한쪽에만 %s · 가장 큰 차이 base %.6f%%p cand %.6f%%p · 합 내 쪽 %+.2f / %+.2f" % (
            nm, len(mine), len(V), len(both), sorted(set(V) ^ set(mine)),
            max(abs(V[d][0] - mine[d][0]) for d in both), max(abs(V[d][1] - mine[d][1]) for d in both),
            sum(v[0] for v in mine.values()), sum(v[1] for v in mine.values())))
        if nm == "잠근 기간":
            p = L.save_csv("am1_refute_lock.csv", R)
            print("  쓴 파일:", p)
        else:
            L.save_csv("am1_refute_find.csv", R)
    A = L.run(CODE, L.FIND[0], L.LOCK[1])
    L.save_csv("am1_refute_all.csv", A)

    # 기준선이 정말 지금 규칙인가: 시험대(day_eval + base_cal2 + rethink.json)와 맞댄다(읽기만)
    print("\n[기준선 = 지금 규칙인가] 시험대 sim.exit_study.buy_days(= day_eval · base_cal2 · rethink.json)와 맞대기")
    try:
        from sim import exit_study as X
        for code in (CODE, "233160", "229200", "122630"):
            G = {g["d"]: g for g in X.buy_days(code, 1.0, "gen", a=L.LOCK[0], b=L.LOCK[1])}
            T = {g["d"]: g for g in L.day_table(code, *L.LOCK) if g["go"]}
            both = sorted(set(G) & set(T))
            print("  %s 잠근 기간: 시험대 %d일 · 내 쪽 %d일 · 겹침 %d일 · 한쪽에만 %s · w 차이 %.2e · px 차이 %.2e · 손익(계좌 대비) 차이 %.2e%%p · 시험대 합 %+.2f%%" % (
                code, len(G), len(T), len(both), sorted(set(G) ^ set(T)),
                max(abs(G[d]["w"] - T[d]["w"]) for d in both), max(abs(G[d]["px"] - T[d]["px"]) for d in both),
                max(abs(G[d]["w"] * G[d]["base"] - T[d]["w"] * L.pnl(T[d]["px"], T[d]["c"])) for d in both),
                sum(G[d]["w"] * G[d]["base"] for d in both)))
    except Exception as e:                                   # 시험대가 안 돌아도 나머지는 낸다
        print("  시험대와 맞대지 못함:", repr(e))

    # 잠근 기간의 범위와 날 수
    T = L.day_table(CODE, *L.LOCK)
    M = L.minute_bars(CODE, *L.LOCK)
    go = [g for g in T if g["go"]]
    print("\n[잠근 기간의 범위] 일봉 %s ~ %s %d일 · 1분봉 있는 날 %d일 · 사는 날(일봉 기준) %d일 · 그 가운데 1분봉 없는 날 %s" % (
        T[0]["d"], T[-1]["d"], len(T), len(M), len(go), [g["d"] for g in go if g["d"] not in M]))
    print("  12-22 ~ 12-24의 판정:", " · ".join("%s %s(pup2 %.4f, 간격÷폭 %.2f)" % (g["d"][4:], "산다" if g["go"] else "쉰다", g["pup2"], g["gz"]) for g in T if g["d"] >= "20261222"))
    th = L.thresholds()["2026"]
    near = [g for g in T if g["pup2"] is not None and (abs(g["pup2"] - th["a"]) < 0.01 or abs(g["gz"] - th["g"]) < 0.05)]
    print("  기준(a %.2f · g %.1f)에서 a ± 0.01 또는 g ± 0.05 안인 날 %d일: %s" % (
        th["a"], th["g"], len(near), " ".join("%s%s" % (g["d"][4:], "○" if g["go"] else "×") for g in near)))

    # 일봉 종가 = 1530 봉의 값인가, 일봉 시가 = 첫 봉 시가인가
    bad_c, bad_o = [], []
    for g in go:
        B = M.get(g["d"])
        if not B:
            continue
        late_close = any(b[0] == "1630" for b in B)              # 수능일 등: 종가 단일가 봉이 1630
        cl = [b for b in B if b[0] == ("1630" if late_close else "1530")]
        if not cl or abs(cl[0][4] - g["c"]) > 1e-6:
            bad_c.append(g["d"])
        if abs(B[0][1] - g["o"]) > 1e-6:
            bad_o.append(g["d"])
    print("  사는 날에서 일봉 종가 ≠ 종가 단일가 봉(1530 · 수능일 1630)의 값인 날 %s · 일봉 시가 ≠ 첫 봉 시가인 날 %s" % (bad_c, bad_o))

    # 손으로 두 날
    print("\n[손으로 두 날]")
    for d in ("20261127", "20261221"):
        g = next(x for x in T if x["d"] == d)
        B = M[d]
        near = [b for b in B if b[0] in ("0900", "0901", "0903", "0904", "0905", "0958", "0959", "1000", "1530")]
        print("  %s 일봉 시 %.0f 고 %.0f 저 %.0f 종 %.0f · vol5 %.3f · w %.4f · px %.2f · pup2 %.4f · 간격÷폭 %.2f · 다리 %s" % (
            d, g["o"], g["h"], g["l"], g["c"], g["v5"], g["w"], g["px"], g["pup2"], g["gz"], g["leg"]))
        print("    봉:", " | ".join("%s 시 %.0f 종 %.0f" % (b[0], b[1], b[4]) for b in near))
        b04, b59 = L.before(B, "0905"), L.before(B, "1000")
        buy, sell = b04[4] + 5, b59[4] - 5
        raw = (sell * (1 - 0.00015) / (buy * (1 + 0.00015)) - 1) * 100
        rb = (g["c"] * (1 - 0.00015) / (g["px"] * (1 + 0.00015)) - 1) * 100
        print("    후보: %s 봉 종가 %.0f + 5 = %.0f 에 사서 %s 봉 종가 %.0f − 5 = %.0f 에 팖 → 넣은 돈 대비 %+.4f%% × w = %+.4f%%  |  지금 규칙: %.2f → %.0f = %+.4f%% × w = %+.4f%%" % (
            b04[0], b04[4], buy, b59[0], b59[4], sell, raw, g["w"] * raw, g["px"], g["c"], rb, g["w"] * rb))

    # 틱으로 봉의 시각을 확인
    print("\n[1분봉의 시각 = 시작 분인가] 틱으로 다시 만든 0904 · 0959 봉의 종가(그 분의 마지막 체결) 대 1분봉 파일")
    for d in ("20261124", "20261127", "20261207", "20261210", "20261215", "20261221"):
        p = os.path.join(L.DATA, "kiwoom_ticks_%s_%s.csv" % (CODE, d))
        if not os.path.exists(p):
            continue
        last = {}
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                last[r["time"][:4]] = float(r["price"])          # 파일이 시각 순이면 그 분의 마지막 체결
        B = {b[0]: b for b in M[d]}
        print("  %s 0904: 틱 %.0f / 봉 %.0f · 0959: 틱 %.0f / 봉 %.0f · 0900: 틱 %.0f / 봉 %.0f" % (
            d, last.get("0904", 0), B["0904"][4], last.get("0959", 0), B["0959"][4], last.get("0900", 0), B["0900"][4]))

    # 기준선의 사는 값을 실제 값으로 바꿔 보기
    print("\n[기준선의 사는 값: 모델(시가 × (1 + 0.027 × vol5 + 반 칸)) 대 실제(0900 봉 종가 + 한 칸)]")
    for nm, (lo, hi) in PERIODS:
        R = [r for r in L.run(CODE, lo, hi) if "real_base" in r]
        late = [r for r in L.run(CODE, lo, hi) if "real_base" not in r]
        mb, rb, c = sum(col(R, "base")), sum(col(R, "real_base")), sum(col(R, "cand"))
        xb, xc = sum(r["base"] for r in late), sum(r["cand"] for r in late)      # 0900 봉이 없는 날(9:02에 열린 날 · 늦게 여는 날)은 모델 기준선 그대로
        PX = {g["d"]: g["px"] for g in L.day_table(CODE, lo, hi)}
        gap = [(r["p01"] + L.tick_of(r["p01"])) / (PX[r["d"]] / r["k"]) for r in R]
        print("  %s %d일(0900 봉이 있는 날): 모델 기준선 %+.2f · 실제 값 기준선 %+.2f · 후보 %+.2f | 나머지 %d일(%s) 기준선 %+.2f · 후보 %+.2f → 전체: 후보 %+.2f ÷ 실제 값 기준선 %+.2f = %s · 실제 9:01 값(0900 봉 종가 + 칸) ÷ 모델 px 평균 %+.3f%%" % (
            nm, len(R), mb, rb, c, len(late), " ".join(r["d"][4:] for r in late), xb, xc, c + xc, rb + xb, L.ratio_txt(c + xc, rb + xb), (L.avg(gap) - 1) * 100))
        dd = sorted(R + late, key=lambda r: r["d"])
        print("   전체 날의 실제 값 기준선: 폭 %+.2f · 가장 나쁜 날 %+.2f (후보 폭 %+.2f · 가장 나쁜 날 %+.2f)" % (
            L.drawdown([r.get("real_base", r["base"]) for r in dd]), min(r.get("real_base", r["base"]) for r in dd), L.drawdown(col(dd, "cand")), min(col(dd, "cand"))))
        rs = L.brief(col(R, "real_base"))
        print(L.fmt("   실제 9:01 + 칸 → 종가", rs))
        print(L.fmt("   실제 9:01 + 칸 → 10:00", L.brief(col(R, "real_same"))))


# ================================================================ (나)
def part_lines():
    print("== (나) 통과 선 ==")
    print("[3 비용 배수] 수수료 · 9시 1분 비용 · 반 칸 · 후보의 칸 모두")
    for nm, (lo, hi) in PERIODS:
        for cx in (1.0, 1.5, 2.0):
            R = L.run(CODE, lo, hi, cx=cx)
            b, c = L.brief(col(R, "base")), L.brief(col(R, "cand"))
            print("  %s 비용 %.1f배: 후보 %+6.2f(폭 %+.2f, 가장 나쁜 날 %+.2f) 대 지금 %+6.2f(폭 %+.2f, %+.2f) · 차이 %+.2f%%p · 비율 %s · 90%% 선 %s" % (
                nm, cx, c["sum"], c["mdd"], c["worst"], b["sum"], b["mdd"], b["worst"], c["sum"] - b["sum"], L.ratio_txt(c["sum"], b["sum"]),
                "채움" if L.line90(c["sum"], b["sum"]) else "못 채움"))
            if cx == 2.0 and nm == "잠근 기간":
                L.save_csv("am1_refute_lock_cost2.csv", R)
        R0 = L.run(CODE, lo, hi, nt=0.0)
        c0, b0 = sum(col(R0, "cand")), sum(col(R0, "base"))
        print("  %s 후보의 칸 0(그 값에 그대로 사고판다고 봄, 가장 유리한 쪽): 후보 %+.2f 대 지금 %+.2f · 비율 %s · 폭 %+.2f" % (
            nm, c0, b0, L.ratio_txt(c0, b0), L.drawdown(col(R0, "cand"))))

    print("\n[5 값 흔들기 — 잠근 기간, 233740, 전부] 사는 시각 × 파는 시각(값 = 그 앞에 끝난 마지막 봉의 종가, 칸 1)")
    buys, sells = ("0903", "0904", "0905", "0906", "0907", "0910"), ("0950", "0955", "0959", "1000", "1001", "1005", "1010", "1030")
    base_sum = sum(col(L.run(CODE, *L.LOCK), "base"))
    n_ok = n_pos = n_dd = n_worst = n = 0
    base_dd, base_worst = L.drawdown(col(L.run(CODE, *L.LOCK), "base")), min(col(L.run(CODE, *L.LOCK), "base"))
    print("  지금 규칙 %+.2f(폭 %+.2f, 가장 나쁜 날 %+.2f). 칸마다: 후보 합 / 폭 / 가장 나쁜 날 (★ = 90%% 선 채움)" % (base_sum, base_dd, base_worst))
    print("        " + "".join("%-22s" % ("→ %s:%s" % (s[:2], s[2:])) for s in sells))
    lo_d, hi_d = 1e9, -1e9
    for tb in buys:
        cells = []
        for ts in sells:
            R = L.run(CODE, *L.LOCK, tb=tb, ts=ts)
            c = L.brief(col(R, "cand"))
            ok = L.line90(c["sum"], base_sum)
            n += 1; n_ok += ok; n_pos += c["sum"] > base_sum; n_dd += c["mdd"] > base_dd; n_worst += c["worst"] > base_worst
            lo_d, hi_d = min(lo_d, c["sum"] - base_sum), max(hi_d, c["sum"] - base_sum)
            cells.append("%+5.2f/%+5.2f/%+5.2f%s" % (c["sum"], c["mdd"], c["worst"], "★" if ok else " "))
        print("  %s:%s " % (tb[:2], tb[2:]) + "  ".join(cells))
    print("  %d칸 가운데: 90%% 선 채움 %d · 차이 > 0 %d · 폭이 줆 %d · 가장 나쁜 날이 줆 %d · 차이의 범위 %+.2f ~ %+.2f%%p" % (n, n_ok, n_pos, n_dd, n_worst, lo_d, hi_d))

    print("\n  값의 정의 · 칸 수(9:05 → 10:00)")
    for how, hn in (("prev", "그 앞에 끝난 마지막 봉의 종가(얼린 정의)"), ("next", "그 시각에 시작하는 봉의 시가")):
        for nt in (0.0, 1.0, 2.0):
            for nm, (lo, hi) in PERIODS:
                R = L.run(CODE, lo, hi, nt=nt, how=how)
                b, c = L.brief(col(R, "base")), L.brief(col(R, "cand"))
                print("   %s · 칸 %.0f · %s: 후보 %+6.2f(폭 %+.2f, %+.2f) 대 지금 %+6.2f · 비율 %s" % (hn, nt, nm, c["sum"], c["mdd"], c["worst"], b["sum"], L.ratio_txt(c["sum"], b["sum"])))

    print("\n[6 다른 종목 — 잠근 기간 / 찾는 기간]")
    for code, frac in (("233160", 1.0), ("229200", 1.0), ("229200", 0.7), ("122630", 1.0)):
        for nm, (lo, hi) in PERIODS:
            R = L.run(code, lo, hi, frac=frac)
            ks = [r["k"] for r in R]
            print(" %s(%d%%) %s %d일 · 일봉 ÷ 1분봉 %.4f ~ %.4f · 늦게 여는 날 %d" % (code, int(frac * 100), nm, len(R), min(ks), max(ks), sum(r["late"] for r in R)))
            head(R)
            if nm == "잠근 기간":
                R2 = L.run(code, lo, hi, frac=frac, cx=2.0)
                b2, c2 = sum(col(R2, "base")), sum(col(R2, "cand"))
                print("  비용 두 배: 후보 %+.2f 대 지금 %+.2f · 차이 %+.2f%%p · 비율 %s" % (c2, b2, c2 - b2, L.ratio_txt(c2, b2)))
                L.save_csv("am1_refute_lock_%s_%d.csv" % (code, int(frac * 100)), R)

    print("\n[6 옛 기간 — 1시간봉(9시 봉의 종가 = 10:00의 값)] '9시 1분 px → 10:00 − 한 칸' 대 지금 규칙. 9:05 매수는 잴 자료가 없다")
    # 찾는 기간의 사는 시각의 몫(넣은 돈 대비, 날마다): 가장 유리한 가정으로 옛 날에 얹어 본다
    RF = [r for r in L.run(CODE, *L.FIND) if not r["late"]]
    gain = [r["raw"] - r["raw_same"] for r in RF]
    RL = [r for r in L.run(CODE, *L.LOCK) if not r["late"]]
    gain_l = [r["raw"] - r["raw_same"] for r in RL]
    print("  사는 시각의 몫(넣은 돈 대비, 날마다 평균): 찾는 기간 %+.3f%%p(t %+.2f, %d일) · 잠근 기간 %+.3f%%p(t %+.2f, %d일)" % (
        L.avg(gain), L.tval(gain), len(gain), L.avg(gain_l), L.tval(gain_l), len(gain_l)))
    for code in (CODE, "233160", "229200", "122630"):
        for (lo, hi) in (("20231221", "20251231"), ("20260101", "20260630"), ("20260701", "20261224")):
            T = [g for g in L.day_table(code, lo, hi) if g["go"]]
            H = {}
            with open(os.path.join(L.DATA, "newinfo", "hour", code + ".csv"), encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if lo <= r["date"] <= hi and r["time"] < "1500":
                        H.setdefault(r["date"], []).append((r["time"], float(r["open"]), float(r["close"])))
            rows = []
            for g in T:
                B = sorted(H.get(g["d"], []))
                if not B or B[0][0] != "0900":
                    continue
                k = g["o"] / B[0][1]
                p10 = B[0][2]
                rows.append((g["d"], g["w"] * L.pnl(g["px"], g["c"]), g["w"] * L.pnl(g["px"] / k, p10 - L.tick_of(p10)), g["w"]))
            if not rows:
                print("  %s %s ~ %s: 날 없음" % (code, lo, hi))
                continue
            b, s = L.brief([r[1] for r in rows]), L.brief([r[2] for r in rows])
            d = [r[2] - r[1] for r in rows]
            best = s["sum"] + sum(r[3] * L.avg(gain) for r in rows)
            print("  %s %s ~ %s %d일: 지금 %+7.2f(폭 %+.2f, 가장 나쁜 날 %+.2f) · 9시 1분 px → 10:00 %+7.2f(폭 %+.2f, %+.2f) · 파는 시각의 몫 %+.2f%%p(t %+.2f) · 비율 %s"
                  " | 찾는 기간의 사는 시각의 몫을 모든 날에 얹으면 %+.2f(비율 %s · 90%% 선 %s)" % (
                      code, rows[0][0], rows[-1][0], len(rows), b["sum"], b["mdd"], b["worst"], s["sum"], s["mdd"], s["worst"], sum(d), L.tval(d),
                      L.ratio_txt(s["sum"], b["sum"]), best, L.ratio_txt(best, b["sum"]), "채움" if L.line90(best, b["sum"]) else "못 채움"))
    # 1시간봉의 10:00 값이 1분봉과 같은가(겹치는 날)
    T = [g for g in L.day_table(CODE, "20251201", "20261224") if g["go"]]
    M = L.minute_bars(CODE, "20251201", "20261224")
    H = {}
    with open(os.path.join(L.DATA, "newinfo", "hour", CODE + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] >= "20251201" and r["time"] == "0900":
                H[r["date"]] = float(r["close"])
    dif = [abs(H[g["d"]] - L.before(M[g["d"]], "1000")[4]) / 5 for g in T if g["d"] in H and g["d"] in M and L.before(M[g["d"]], "1000")]
    print("  1시간봉 9시 봉의 종가 대 1분봉 0959 봉의 종가(사는 날 %d일): 같은 날 %d · 가장 큰 차이 %.0f칸" % (len(dif), sum(x < 0.5 for x in dif), max(dif) if dif else 0))


# ================================================================ (다)
def part_chance():
    print("== (다) 우연 비교 ==")
    for nm, (lo, hi) in PERIODS:
        A = L.run(CODE, lo, hi, which="all")
        G = [r for r in A if r["go"]]
        N = [r for r in A if not r["go"]]
        k = len(G)
        print("\n[%s] 모든 날 %d일(1분봉 있는 날) · 사는 날 %d일 · 쉬는 날 %d일" % (nm, len(A), k, len(N)))
        print(" 사는 날:"); head(G)
        print(" 쉬는 날에 같은 처리(같은 w 식):"); head(N)
        cg, cn = [r["raw"] for r in G if not r["late"]], [r["raw"] for r in N if not r["late"]]
        print("  9:05 + 칸 → 10:00 − 칸(넣은 돈 대비 %%): 사는 날 %d일 평균 %+.3f(t %+.2f) · 쉬는 날 %d일 평균 %+.3f(t %+.2f) · 차 %+.3f(웰치 t %+.2f)" % (
            len(cg), L.avg(cg), L.tval(cg), len(cn), L.avg(cn), L.tval(cn), L.avg(cg) - L.avg(cn), L.welch(cg, cn)))
        bg, bn = [r["base"] / r["w"] for r in G], [r["base"] / r["w"] for r in N]
        print("  지금 규칙(9시 1분 px → 종가, 넣은 돈 대비 %%): 사는 날 평균 %+.3f(t %+.2f) · 쉬는 날 평균 %+.3f(t %+.2f) · 차 %+.3f(웰치 t %+.2f)" % (
            L.avg(bg), L.tval(bg), L.avg(bn), L.tval(bn), L.avg(bg) - L.avg(bn), L.welch(bg, bn)))
        # 아무 날 k일을 2,000번
        rnd = random.Random(20261225)
        real_c, real_b = sum(col(G, "cand")), sum(col(G, "base"))
        real_dd = L.drawdown(col(G, "cand"))
        sc, sb, sd, n90, sdd = [], [], [], 0, []
        idx = list(range(len(A)))
        for _ in range(2000):
            S = sorted(rnd.sample(idx, k))
            c, b = sum(A[i]["cand"] for i in S), sum(A[i]["base"] for i in S)
            sc.append(c); sb.append(b); sd.append(c - b); n90 += L.line90(c, b)
            sdd.append(L.drawdown([A[i]["cand"] for i in S]))
        q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]
        pct = lambda xs, v: 100.0 * sum(x < v for x in xs) / len(xs)
        print("  아무 날 %d일 × 2,000번: 후보 합 가운데 %+.2f(5%% %+.2f ~ 95%% %+.2f) · 진짜 %+.2f = 아래에서 %.0f%% 자리" % (k, q(sc, .5), q(sc, .05), q(sc, .95), real_c, pct(sc, real_c)))
        print("                         지금 규칙 합 가운데 %+.2f(5%% %+.2f ~ 95%% %+.2f) · 진짜 %+.2f = %.0f%% 자리" % (q(sb, .5), q(sb, .05), q(sb, .95), real_b, pct(sb, real_b)))
        print("                         차이(후보 − 지금) 가운데 %+.2f(5%% %+.2f ~ 95%% %+.2f) · 진짜 %+.2f = %.0f%% 자리 · 90%% 선을 채운 뽑기 %.0f%%" % (
            q(sd, .5), q(sd, .05), q(sd, .95), real_c - real_b, pct(sd, real_c - real_b), 100.0 * n90 / 2000))
        print("                         후보의 폭 가운데 %+.2f(5%% %+.2f ~ 95%% %+.2f) · 진짜 %+.2f = %.0f%% 자리(낮을수록 깊다)" % (q(sdd, .5), q(sdd, .05), q(sdd, .95), real_dd, pct(sdd, real_dd)))
        # 깃발을 하루 밀기
        pos = {r["d"]: i for i, r in enumerate(A)}
        for sh, sn in ((1, "다음 장날"), (-1, "앞 장날"), (2, "이틀 뒤")):
            S = [A[pos[r["d"]] + sh] for r in G if 0 <= pos[r["d"]] + sh < len(A)]
            S2 = [r for r in S if not r["go"]]
            print("  깃발을 %s로 밀면 %d일: 후보 %+.2f · 지금 규칙 %+.2f · 차이 %+.2f | 진짜 사는 날과 겹치는 날을 빼면 %d일: 후보 %+.2f · 지금 %+.2f" % (
                sn, len(S), sum(col(S, "cand")), sum(col(S, "base")), sum(col(S, "cand")) - sum(col(S, "base")),
                len(S2), sum(col(S2, "cand")), sum(col(S2, "base"))))
        # 시각을 한 시간씩 밀기
        print("  시각 밀기(사는 날, 같은 w · 같은 칸): ", end="")
        outs = []
        for tb, ts in (("0905", "1000"), ("1005", "1100"), ("1105", "1200"), ("1205", "1300"), ("1305", "1400"), ("1405", "1500")):
            R = L.run(CODE, lo, hi, tb=tb, ts=ts)
            c = L.brief(col(R, "cand"))
            outs.append("%s→%s %+.2f(t %+.2f, 폭 %+.2f)" % (tb, ts, c["sum"], c["t"], c["mdd"]))
        print(" · ".join(outs))
        print("  시각 밀기(쉬는 날): ", end="")
        outs = []
        for tb, ts in (("0905", "1000"), ("1005", "1100"), ("1105", "1200"), ("1305", "1400"), ("1405", "1500")):
            R = L.run(CODE, lo, hi, tb=tb, ts=ts, which="rest")
            xs = [r["raw"] for r in R if not r["late"]]
            outs.append("%s→%s 평균 %+.3f(t %+.2f)" % (tb, ts, L.avg(xs), L.tval(xs)))
        print(" · ".join(outs))


# ================================================================ (라)
def part_why():
    print("== (라) 까닭이 틀렸다면 보였을 것 ==")
    print("까닭: 사는 날의 첫 1 ~ 5분은 판정 직후의 매수가 몰려 비싸다 → 9:05에 사면 싸다. 사는 날의 일이라면 잠근 기간에서도")
    print("  (i) 사는 날의 9:01 → 9:05 평균 < 0, (ii) 쉬는 날보다 낮다. 틀렸다면: 사는 날 − 쉬는 날 ≥ 0 또는 사는 날 평균 ≥ 0.")
    for nm, (lo, hi) in PERIODS:
        A = [r for r in L.run(CODE, lo, hi, which="all") if not r["late"] and "m_01_b" in r]
        G, N = [r for r in A if r["go"]], [r for r in A if not r["go"]]
        for key, kn in (("m_o_01", "시가 → 9:01"), ("m_01_b", "9:01 → 9:05"), ("m_b_s", "9:05 → 10:00"), ("m_s_c", "10:00 → 종가")):
            g, n = col(G, key), col(N, key)
            print("  %s %-13s 사는 날 %d일 %+.3f%%(t %+.2f, 내린 날 %d) · 쉬는 날 %d일 %+.3f%%(t %+.2f) · 차 %+.3f(웰치 t %+.2f)" % (
                nm, kn, len(g), L.avg(g), L.tval(g), sum(x < 0 for x in g), len(n), L.avg(n), L.tval(n), L.avg(g) - L.avg(n), L.welch(g, n)))
        print("  %s 사는 날 안에서 (시가 → 9:01)과 (9:01 → 9:05)의 상관 %+.2f · 쉬는 날 %+.2f | (9:01 → 9:05)와 (9:05 → 10:00)의 상관 사는 날 %+.2f · 쉬는 날 %+.2f" % (
            nm, L.corr(col(G, "m_o_01"), col(G, "m_01_b")), L.corr(col(N, "m_o_01"), col(N, "m_01_b")),
            L.corr(col(G, "m_01_b"), col(G, "m_b_s")), L.corr(col(N, "m_01_b"), col(N, "m_b_s"))))
        # 오름이 9:40 ~ 10:00에 몰렸는가
        M = L.minute_bars(CODE, lo, hi)
        seg = {"0905→0940": [], "0940→1000": []}
        for r in G:
            B = M[r["d"]]
            a, b, c = L.before(B, "0905"), L.before(B, "0940"), L.before(B, "1000")
            if a and b and c and a[0] < b[0] < c[0]:
                seg["0905→0940"].append((b[4] / a[4] - 1) * 100)
                seg["0940→1000"].append((c[4] / b[4] - 1) * 100)
        print("  %s 사는 날의 오름이 어디에: " % nm + " · ".join("%s %+.3f%%(t %+.2f)" % (k, L.avg(v), L.tval(v)) for k, v in seg.items()))
        # 다리별
        for leg in ("P", "G", "PG"):
            R = [r for r in G if r["leg"] == leg]
            if R:
                print("  %s 다리 %-2s %2d일: 9:01 → 9:05 %+.3f%% · 9:05 → 10:00 %+.3f%% · 10:00 → 종가 %+.3f%%" % (
                    nm, leg, len(R), L.avg(col(R, "m_01_b")), L.avg(col(R, "m_b_s")), L.avg(col(R, "m_s_c"))))


# ================================================================ (마)
def part_ops():
    print("== (마) 지킬 수 있는가 · 숨은 가정 ==")
    for nm, (lo, hi) in PERIODS:
        A = L.run(CODE, lo, hi, which="all")
        M = L.minute_bars(CODE, lo, hi)
        late = [r["d"] for r in A if r["late"]]
        stale = [(r["d"], r["stale_b"], r["stale_s"], r["go"]) for r in A if not r["late"] and (r["stale_b"] > 0 or r["stale_s"] > 0)]
        not0900 = [(r["d"], r["first"], r["go"]) for r in A if r["first"] != "0900"]
        halts = []
        for r in A:
            B = [b for b in M[r["d"]] if b[0] < "1520"]
            gaps = [(a[0], b[0]) for a, b in zip(B, B[1:]) if L.minutes(b[0]) - L.minutes(a[0]) >= 10]
            if gaps:
                halts.append((r["d"], gaps, r["go"]))
        print("[%s] 모든 날 %d일: 9:05까지 끝난 봉이 없는 날 %s" % (nm, len(A), late))
        print("  첫 봉이 0900이 아닌 날 %d일(사는 날 %d일): %s" % (len(not0900), sum(x[2] for x in not0900), " ".join("%s(%s%s)" % (d[4:], f, "·산다" if g else "") for d, f, g in not0900)))
        print("  9:05 · 10:00의 값이 묵은 날(그 시각 앞 마지막 봉이 한 분 넘게 앞) %d일: %s" % (len(stale), " ".join("%s(사는 쪽 %d분·파는 쪽 %d분%s)" % (d[4:], a, b, "·산다" if g else "") for d, a, b, g in stale)))
        print("  10분 넘게 값이 멈춘 날 %d일(사는 날 %d일): %s" % (len(halts), sum(x[2] for x in halts), " ".join("%s%s%s" % (d[4:], g, "·산다" if go else "") for d, g, go in halts)))
    # 틱으로 본 체결: 그 시각 뒤 n초의 가장 불리한 체결값
    print("\n[틱으로 본 체결 — 틱이 있는 사는 날] 9:05:00 뒤 n초의 가장 높은 값에 사고 10:00:00 뒤 n초의 가장 낮은 값에 판다고 보면(칸을 따로 붙이지 않음)")
    T = {g["d"]: g for g in L.day_table(CODE, *L.LOCK) if g["go"]}
    M = L.minute_bars(CODE, *L.LOCK)
    tot = {"가정": 0.0, 0: 0.0, 10: 0.0, 30: 0.0, 60: 0.0}
    nd = 0
    for d in sorted(T):
        p = os.path.join(L.DATA, "kiwoom_ticks_%s_%s.csv" % (CODE, d))
        if not os.path.exists(p):
            continue
        g = T[d]
        r = L.one_day(g, M[d])
        if r["late"]:
            continue
        tk = []
        with open(p, encoding="utf-8") as f:
            for x in csv.DictReader(f):
                t = x["time"]
                tk.append((int(t[:2]) * 3600 + int(t[2:4]) * 60 + int(t[4:6]), float(x["price"])))
        tk.sort(key=lambda z: z[0])
        def win(t0, n, fn):
            v = [pr for (s, pr) in tk if t0 <= s <= t0 + n]
            if not v:
                v = [next(pr for (s, pr) in tk if s >= t0)]
            return fn(v)
        first_b = next(pr for (s, pr) in tk if s >= 9 * 3600 + 300)
        first_s = next(pr for (s, pr) in tk if s >= 10 * 3600)
        line = ["%s w %.2f 가정 %+.3f" % (d, g["w"], r["cand"])]
        tot["가정"] += r["cand"]
        v0 = g["w"] * L.pnl(first_b, first_s)
        tot[0] += v0
        line.append("첫 체결 %+.3f" % v0)
        for n in (10, 30, 60):
            v = g["w"] * L.pnl(win(9 * 3600 + 300, n, max), win(10 * 3600, n, min))
            tot[n] += v
            line.append("%d초 %+.3f" % (n, v))
        nd += 1
        print("  " + " · ".join(line))
    print("  %d일 합: 가정(봉 종가 ± 한 칸) %+.2f · 첫 체결값 %+.2f · 10초 안 가장 불리 %+.2f · 30초 %+.2f · 60초 %+.2f (같은 날 지금 규칙 %+.2f)" % (
        nd, tot["가정"], tot[0], tot[10], tot[30], tot[60],
        sum(T[d]["w"] * L.pnl(T[d]["px"], T[d]["c"]) for d in T if os.path.exists(os.path.join(L.DATA, "kiwoom_ticks_%s_%s.csv" % (CODE, d))) and not L.one_day(T[d], M[d])["late"])))


def main():
    parts = {"check": part_check, "lines": part_lines, "chance": part_chance, "why": part_why, "ops": part_ops}
    what = sys.argv[1:] or list(parts)
    for w in what:
        parts[w]()
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
