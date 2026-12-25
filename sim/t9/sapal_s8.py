#!/usr/bin/env python3
"""팀 9 · sapal S8 · S7(a): 1분봉 시험대(sim/sapal_min.py)로
  S8   하루 0 ~ n번 깊은 눌림에서만 사서 종가까지(sim/sapal_strats/t9_sapal_dipclose.py)를 사는 날 · 쉬는 날로 갈라 base와 견준다
  S7a  깊은 과매도 바구니(k_final.py)를 쉬는 날에만
찾는 기간만: SAPAL_MIN_LOCK=20260630, 산 날의 넣는 돈(w)은 DAY_EVAL_LOCK=20260630으로 끊은 sim/exit_study.buy_days. 주문 없음.

  SAPAL_MIN_LOCK=20260630 DAY_EVAL_LOCK=20260630 python3 -m sim.t9.sapal_s8
"""
import csv
import json
import math
import os
import statistics as st
import sys

os.environ.setdefault("SAPAL_MIN_LOCK", "20260630")
os.environ.setdefault("DAY_EVAL_LOCK", "20260630")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import sapal_min as B  # noqa: E402
from sim import sapal_buyday as BD  # noqa: E402
from sim import exit_study as X  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "sapal")
STR = os.path.join(ROOT, "sim", "sapal_strats")
CODES = ["233740", "233160", "122630"]


def tstat(v):
    if len(v) < 3:
        return 0.0
    s = st.pstdev(v) * math.sqrt(len(v) / (len(v) - 1))
    return st.mean(v) / (s / math.sqrt(len(v))) if s > 0 else 0.0


def run(code, fname, prm):
    m = B.load_strategy(os.path.join(STR, fname))
    p = dict(getattr(m, "PARAMS", {}), **prm)
    res = B.evaluate(lambda: m.make(p), [code])[code]
    # (날, 계좌 대비 %, 매매 수, 넣은 몫(묶음 합 ÷ 100, 그날 산 것 모두))
    return [(d, pnl, len(tr), sum(t[4] for t in tr) / B.MAX_LOTS) for d, pnl, tr in res]


def main():
    os.makedirs(OUT, exist_ok=True)
    GO = BD.go_days()
    out = {}
    for code in CODES:
        W = {g["d"]: g for g in X.buy_days(code, 1.0, "gen", b="20260630")}
        base_rows = run(code, "t9_sapal_dipclose.py", {"only_go": False, "z": 99})        # 날 목록만(아무것도 안 삼)
        days = [r[0] for r in base_rows]
        go = [d for d in days if GO.get(d)]
        rest = [d for d in days if not GO.get(d)]
        bw = {d: W[d]["w"] * W[d]["base"] for d in go if d in W}                         # base: 출렁임에 맞춘 돈
        bf = {d: W[d]["base"] for d in go if d in W}                                      # base: 늘 전부
        print("\n#### %s · %s ~ %s %d일(사는 날 %d · 쉬는 날 %d) · base 사는 날 합: 출렁임 맞춤 %+.2f%% · 늘 전부 %+.2f%% (가장 나쁜 날 %+.2f%%)" % (
            code, days[0], days[-1], len(days), len(go), len(rest), sum(bw.values()), sum(bf.values()), min(bf.values()) if bf else 0))
        o = out[code] = {"days": len(days), "go": len(go), "rest": len(rest), "base_w": sum(bw.values()), "base_full": sum(bf.values()), "s8": {}, "k": {}}
        print("  S8 깊은 눌림 → 종가      | 사는 날: 합(늘 전부 크기)  base(늘 전부)와의 차이(t)  산 날  가장 나쁜 날  넣은 몫  1원당 %  · 출렁임 맞춤 합 | 쉬는 날: 합  산 날  가장 나쁜 날  1원당 %")
        for ex in ("close", "limit"):
            for z in (0.2, 0.4, 0.6):
                for n in (1, 2, 3):
                    rows = run(code, "t9_sapal_dipclose.py", {"only_go": False, "z": z, "n": n, "exit": ex})
                    R = {r[0]: r for r in rows}
                    g = [R[d] for d in go]
                    r_ = [R[d] for d in rest]
                    diff = [R[d][1] - bf.get(d, 0.0) for d in go]
                    capg, capr = sum(x[3] for x in g), sum(x[3] for x in r_)
                    sw = sum(R[d][1] * W[d]["w"] for d in go if d in W)
                    half = len(g) // 2
                    cell = {"go_sum": sum(x[1] for x in g), "go_diff": sum(diff), "go_t": tstat(diff), "go_in": sum(x[2] > 0 for x in g), "go_worst": min(x[1] for x in g),
                            "go_cap": capg / len(g), "go_per_cap": sum(x[1] for x in g) / capg if capg else 0, "go_sum_w": sw,
                            "go_first": sum(x[1] for x in g[:half]), "go_second": sum(x[1] for x in g[half:]),
                            "rest_sum": sum(x[1] for x in r_), "rest_in": sum(x[2] > 0 for x in r_), "rest_worst": min(x[1] for x in r_), "rest_t": tstat([x[1] for x in r_]),
                            "rest_per_cap": sum(x[1] for x in r_) / capr if capr else 0, "trades": sum(x[2] for x in rows)}
                    o["s8"]["%s_z%.1f_n%d" % (ex, z, n)] = cell
                    print("  %-5s z%.1f n%d            | %+7.2f   %+7.2f(%+4.1f)   %2d/%2d   %+6.2f   %4.2f  %+5.2f  · %+7.2f | %+7.2f  %3d/%3d  %+6.2f  %+5.2f" % (
                        ex, z, n, cell["go_sum"], cell["go_diff"], cell["go_t"], cell["go_in"], len(g), cell["go_worst"], cell["go_cap"], cell["go_per_cap"], sw,
                        cell["rest_sum"], cell["rest_in"], len(r_), cell["rest_worst"], cell["rest_per_cap"]))
                    if ex == "close" and z == 0.4 and n == 2:                      # 돌리기 전에 정한 가운데 값
                        with open(os.path.join(OUT, "S8_%s.csv" % code), "w", encoding="utf-8", newline="") as f:
                            w = csv.writer(f)
                            w.writerow(["d", "base", "cand"])
                            for d in days:
                                wd = W[d]["w"] if d in W else 1.0
                                w.writerow([d, "%.4f" % (bw.get(d, 0.0)), "%.4f" % ((R[d][1] * wd) if d in go else 0.0)])
        print("  base 1원당(사는 날, 늘 전부): %+.2f%%" % (sum(bf.values()) / len(bf) if bf else 0))
        print("  S7a 깊은 과매도 바구니(k_final) | 사는 날: 합  한 날  가장 나쁜 날 | 쉬는 날: 합  하루 평균(t)  한 날  가장 나쁜 날  앞 절반 · 뒤 절반")
        for size in (1, 5, 20):
            rows = run(code, "k_final.py", {"size": size})
            R = {r[0]: r for r in rows}
            g, r_ = [R[d] for d in go], [R[d] for d in rest]
            v = [x[1] for x in r_]
            half = len(v) // 2
            cell = {"go_sum": sum(x[1] for x in g), "go_in": sum(x[2] > 0 for x in g), "go_worst": min(x[1] for x in g), "rest_sum": sum(v), "rest_mean": st.mean(v), "rest_t": tstat(v),
                    "rest_in": sum(x[2] > 0 for x in r_), "rest_worst": min(v), "rest_first": sum(v[:half]), "rest_second": sum(v[half:])}
            o["k"][str(size)] = cell
            print("  묶음 %2d%%                  | %+6.2f  %2d/%2d  %+6.2f | %+6.2f  %+.4f(%+4.1f)  %3d/%3d  %+6.2f  %+6.2f · %+6.2f" % (
                size, cell["go_sum"], cell["go_in"], len(g), cell["go_worst"], cell["rest_sum"], cell["rest_mean"], cell["rest_t"], cell["rest_in"], len(r_), cell["rest_worst"], cell["rest_first"], cell["rest_second"]))
            if size == 20:
                with open(os.path.join(OUT, "S7a_%s.csv" % code), "w", encoding="utf-8", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["d", "base", "cand"])
                    for d in rest:
                        w.writerow([d, "0.0000", "%.4f" % R[d][1]])
    json.dump(out, open(os.path.join(OUT, "s8_dipclose.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
