"""팀 9 · pension · P3 ~ P6: 일봉 시험대(sim/day_eval.py, 퇴직연금 계좌)로 미리 넣는 주문 · 살 종목 · 늘 두는 30% · 쉬는 묶음이 길 때만 옮겨 두기를 잰다. 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.pension_bench            # 탐색자는 반드시 잠금을 건다(2025-07 뒤는 검증자의 몫)
묶음 A(낮 층만, CD 없음, 거래대금 기준 10억 그대로): 기준 = 229200 70% × vw, 9시 1분 → 종가.   P3(미리 넣는 주문) · P4(살 종목)
묶음 B(낮 층 + 늘 두는 30%, 거래대금 기준 0.1억: CD ETF(357870)의 2022년 거래대금이 하루 0.5억 안팎이라 10억 · 1억 기준이면 2022-01 ~ 04에 사지 못한다): 기준 = 229200 70% + CD(357870) 30%.   P5 · P6
결과: collect/data/team9/pension/<후보 id>.csv(d,base,cand — 계좌 대비 %, base는 그 묶음의 기준) · bench.json
"""
import csv
import json
import math
import multiprocessing as mp
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "collect", "data", "team9", "pension")
STRAT = os.path.join(ROOT, "sim", "day_strats", "t9_pension_core.py")
P4_CODES = ("229200", "232080", "091160", "091230", "305720", "305540", "364980", "396500", "139260", "244580", "261070", "069500")
SEG = (("2022", "20220101", "20221231"), ("2023", "20230101", "20231231"), ("2024", "20240101", "20241231"), ("2025상", "20250101", "20250630"))
_G = {}


def configs():
    C = [("A0_base", "A", {"keep": 0.0})]
    C.append(("p3_stale", "A", {"keep": 0.0, "judge": "pre_stale"}))
    for k in (0.5, 1.0, 1.5, 2.0):
        C.append(("p3_nq_k%s" % k, "A", {"keep": 0.0, "judge": "pre_nq", "k": k}))
    C.append(("p3_nq_pup", "A", {"keep": 0.0, "judge": "pre_nq_pup", "da": 0.03}))
    for c in P4_CODES[1:]:
        C.append(("p4_%s" % c, "A", {"keep": 0.0, "codes": [[c, 0.7]]}))
    C.append(("p4_mix_229200_091160", "A", {"keep": 0.0, "codes": [["229200", 0.35], ["091160", 0.35]]}))
    C.append(("p4_mix_229200_305720", "A", {"keep": 0.0, "codes": [["229200", 0.35], ["305720", 0.35]]}))
    C.append(("B0_base", "B", {}))
    C.append(("p5_none", "B", {"keep": 0.0}))
    for c in ("157450", "153130", "114260", "148070", "273130"):
        C.append(("p5_keep_%s" % c, "B", {"keep_code": c}))
    for pk in ("357870", "157450", "360750", "411060"):
        for n in (1, 2, 3, 5, 10):
            C.append(("p6_park_%s_n%d" % (pk, n), "B", {"park": pk, "park_n": n}))
    return C


def _run(job):
    cid, grp, prm, costx = job
    from sim import day_eval as DE
    m = DE.load_strat(STRAT)
    rows, legs, cnt = DE.run(m.make(prm), _G["D"], account="pen", a="20220101", costx=costx, min_amt=(0.1 if grp == "B" else DE.MIN_AMT))
    return cid, costx, rows, legs, cnt


def paired(c, b):
    d = [x - y for x, y in zip(c, b)]
    n = len(d)
    m = sum(d) / n
    v = sum((x - m) ** 2 for x in d) / (n - 1)
    return m, (m / math.sqrt(v / n) if v > 0 else 0.0)


def main():
    sys.path.insert(0, ROOT)
    from sim import day_eval as DE
    if not DE.LOCK:
        print("주의: DAY_EVAL_LOCK이 없다. 탐색자는 20250630을 건다.")
    os.makedirs(OUT, exist_ok=True)
    _G["D"] = DE.load_data()
    C = configs()
    jobs = [(cid, grp, prm, x) for cid, grp, prm in C for x in (1.0, 2.0)]
    with mp.get_context("fork").Pool(3) as pool:
        res = pool.map(_run, jobs)
    R = {(cid, x): (rows, legs, cnt) for cid, x, rows, legs, cnt in res}
    J = {}
    grp_of = {cid: grp for cid, grp, _ in C}
    for cid, grp, prm in C:
        rows, legs, cnt = R[(cid, 1.0)]
        brow = R[("A0_base" if grp == "A" else "B0_base", 1.0)][0]
        S, S2 = DE.summary(rows, legs), DE.summary(*R[(cid, 2.0)][:2])
        bS, bS2 = DE.summary(brow, []), DE.summary(R[("A0_base" if grp == "A" else "B0_base", 2.0)][0], [])
        seg = {}
        for nm, a, b in SEG:
            rr = [r for r in rows if a <= r[0] <= b]
            bb = [r for r in brow if a <= r[0] <= b]
            seg[nm] = (DE.summary(rr, [])["ret"], DE.summary(bb, [])["ret"])
        dm, dt = paired([r[1] for r in rows], [r[1] for r in brow])
        day_legs = [x for x in legs if x["tag"] == "day"]
        order_days = len({x["d0"] for x in legs} | {x["d1"] for x in legs})
        months = len({r[0][:6] for r in rows})
        h = len(rows) // 2
        J[cid] = {"grp": grp, "params": prm, "ret": S["ret"], "cagr": S["cagr"], "mdd": S["mdd"], "worst": S["worst"], "t": S["t"], "no_top10": S["no_top10"],
                  "ret_cost2": S2["ret"], "base_ret": bS["ret"], "base_cost2": bS2["ret"], "base_mdd": bS["mdd"], "diff_mean": dm, "diff_t": dt,
                  "seg": seg, "day_legs": len(day_legs), "day_win": sum(1 for x in day_legs if x["ret"] > 0), "day_avg": (sum(x["ret"] for x in day_legs) / len(day_legs)) if day_legs else 0.0,
                  "order_days_per_month": order_days / months, "day_w": (sum(x["w"] for x in day_legs) / len(day_legs)) if day_legs else 0.0, "legs": len(legs), "cnt": cnt,
                  "half": (DE.summary(rows[:h], [])["ret"], DE.summary(rows[h:], [])["ret"]), "base_half": (DE.summary(brow[:h], [])["ret"], DE.summary(brow[h:], [])["ret"]),
                  "first": rows[0][0], "last": rows[-1][0], "n": len(rows)}
        with open(os.path.join(OUT, cid + ".csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            bm = {r[0]: r[1] for r in brow}
            for r in rows:
                w.writerow([r[0], "%.5f" % bm.get(r[0], 0.0), "%.5f" % r[1]])
    # 참고선(후보 아님): 그날의 판정을 9시 전에 알아 시가 단일가에 샀다면 — 9시 1분 비용이 가져가는 몫(단순 합)
    D = _G["D"]
    legs = [x for x in R[("A0_base", 1.0)][1] if x["tag"] == "day"]
    cost = 0.0
    for x in legs:
        i = D.pos[x["d0"]]
        o, c = D.o["229200"][i], D.c["229200"][i]
        gross = (c * (1 - DE.FEE / 100) / (o * (1 + DE.FEE / 100)) - 1) * 100
        cost += x["w"] * (gross - x["ret"])
    J["_ceiling"] = {"note": "오늘의 판정을 9시 전에 알았다면(미래를 쓴 참고선, 후보 아님)", "legs": len(legs), "add_sum_pct": cost, "per_day": cost / len(legs)}
    J["_tests"] = len(C) - 2
    with open(os.path.join(OUT, "bench.json"), "w", encoding="utf-8") as f:
        json.dump(J, f, ensure_ascii=False, indent=1)
    print("기간 %s ~ %s (%d일), 퇴직연금 계좌, 복리 합 %%" % (J["A0_base"]["first"], J["A0_base"]["last"], J["A0_base"]["n"]))
    for cid, grp, prm in C:
        s = J[cid]
        print("%-26s %s 합 %+6.1f(기준 %+6.1f) 비용×2 %+6.1f(기준 %+6.1f) 폭 %5.1f 최악일 %5.1f 10일 빼면 %+6.1f | 낮 %3d번 이익 %2.0f%% 평균 %+.2f | 구간 %s | 반 %+.1f/%+.1f | 차 t %+.1f | 주문 날 %.1f/월 · 낮 몫 평균 %.2f | %s" % (
            cid, grp, s["ret"], s["base_ret"], s["ret_cost2"], s["base_cost2"], s["mdd"], s["worst"], s["no_top10"], s["day_legs"],
            (s["day_win"] / s["day_legs"] * 100) if s["day_legs"] else 0, s["day_avg"],
            " ".join("%s %+.1f(%+.1f)" % (k, v[0], v[1]) for k, v in s["seg"].items()), s["half"][0], s["half"][1], s["diff_t"], s["order_days_per_month"], s["day_w"],
            json.dumps(s["cnt"], ensure_ascii=False)))
    print("참고선: 판정을 9시 전에 알아 시가 단일가에 샀다면 낮 %d번에 단순 합 +%.2f%%p(하루 +%.3f%%)" % (J["_ceiling"]["legs"], J["_ceiling"]["add_sum_pct"], J["_ceiling"]["per_day"]))
    print("시험 수 %d (비용 두 배는 따로 세지 않음)" % J["_tests"])


if __name__ == "__main__":
    main()
