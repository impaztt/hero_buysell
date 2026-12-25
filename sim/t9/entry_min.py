"""팀 9 · entry: 1분봉(2025-12-01 ~ 2026-06-30)으로 산 날의 '사는 법'을 견준다. H1 · H2 · H4 ~ H7과 다리별(H3), 재기 C1 · C2.

  python3 -m sim.t9.entry_min            # 표 + collect/data/team9/entry/min_results.json + days/<규칙>__<종목>.csv

주문 없음. 판정 · 넣는 돈 · 종가 매도는 그대로. 통계는 날마다 종목 평균을 낸 뒤 날 단위로 t를 낸다(종목끼리 같은 날 같이 움직인다).
"""
import json
import os
import sys

from sim.t9 import entry_lib as L


def main():
    L.lock("min")
    days = {c: L.load_min(c) for c in L.PANEL}
    pen = L.load_min("229200", 0.7, "pen")
    RL = L.rules_min()
    all_d = sorted({D.d for c in L.PANEL for D in days[c]})
    leg = L.legs_of(all_d)
    print("찾는 기간 1분봉: %s ~ %s · 산 날 %d일 · 다리 %s" % (all_d[0], all_d[-1], len(all_d), {k: sum(1 for d in all_d if leg[d] == k) for k in ("P", "G", "PG", "?")}))
    for c in L.PANEL:
        print("  %s %d일 · 기준 A 합 %+.2f%% · 기준 B 합 %+.2f%% · 분봉 ÷ 일봉 시가 비율 %.4f ~ %.4f" % (
            c, len(days[c]), sum(D.base for D in days[c]), sum(D.baseB for D in days[c]), min(D.f for D in days[c]), max(D.f for D in days[c])))

    res = {"days": all_d, "legs": leg, "rules": {}, "n_tests": 0}

    # ---- C1 실제 9시 1분 값 대 모델 값, C2 첫 30분의 길
    print("\n[C1] 산 날의 (첫 1분봉 종가 + 한 칸) ÷ 시가 − 1 (%) 대 모델(0.027 × vol5 + 반 칸)")
    res["C1"] = {}
    for c in L.PANEL:
        act = [((D.p1 + D.tk) / D.o - 1) * 100 for D in days[c]]
        mod = [(D.px / D.o - 1) * 100 for D in days[c]]
        diff = [a - m for a, m in zip(act, mod)]
        res["C1"][c] = {"n": len(act), "act": sum(act) / len(act), "model": sum(mod) / len(mod), "t_diff": L.tstat(diff),
                        "by_leg": {k: [sum(a for a, D in zip(act, days[c]) if leg[D.d] == k) / max(1, sum(1 for D in days[c] if leg[D.d] == k)),
                                       sum(m for m, D in zip(mod, days[c]) if leg[D.d] == k) / max(1, sum(1 for D in days[c] if leg[D.d] == k))] for k in ("P", "G", "PG")}}
        r = res["C1"][c]
        print("  %s %2d일 · 실제 %+.3f%% · 모델 %+.3f%% · 차이의 t %+.1f · 다리별 실제/모델 %s" % (
            c, r["n"], r["act"], r["model"], r["t_diff"], " ".join("%s %+.2f/%+.2f" % (k, v[0], v[1]) for k, v in r["by_leg"].items())))
    print("\n[C2] 산 날 첫 30분의 길(시가 대비 %, 평균) · 그때까지 저가가 시가 − 한 칸 아래로 간 날(9:01 뒤) · 233740")
    res["C2"] = {}
    for c in ("233740", "229200", "122630"):
        rows = []
        for m in (1, 2, 3, 5, 10, 15, 30, 60, 120, 180, 380):
            xs = [(D.last(m) / D.o - 1) * 100 for D in days[c]]
            below = sum(1 for D in days[c] if any(b[3] <= D.o - D.tk for b in D.bars if b[0] <= m))
            fin = [(D.c / D.last(m) - 1) * 100 for D in days[c]]
            rows.append({"m": m, "mean": sum(xs) / len(xs), "t": L.tstat(xs), "below_open": below, "to_close": sum(fin) / len(fin), "t_close": L.tstat(fin)})
        res["C2"][c] = rows
        print("  " + c + " " + " | ".join("%d분 %+.2f(t%+.1f) 시가아래 %d일 →종가 %+.2f(t%+.1f)" % (r["m"], r["mean"], r["t"], r["below_open"], r["to_close"], r["t_close"]) for r in rows))
        for k in ("P", "G", "PG"):
            sub = [D for D in days[c] if leg[D.d] == k]
            if sub:
                print("     다리 %-2s %2d일: " % (k, len(sub)) + " ".join("%d분 %+.2f" % (m, sum((D.last(m) / D.o - 1) * 100 for D in sub) / len(sub)) for m in (1, 5, 10, 30, 60, 180))
                      + " · 종가 %+.2f" % (sum((D.c / D.o - 1) * 100 for D in sub) / len(sub)))

    # ---- 규칙
    os.makedirs(os.path.join(L.OUT, "days"), exist_ok=True)
    hdr = "  %-58s | 233740: 합 · A대비(t) · B대비(t) · 산 날/몫 · 포기한 날의 A평균 | 229200(70%%): A대비 · B대비 | 패널8: A대비/날(t) · B대비/날(t)"
    last_h = None
    for hyp, rid, name, fn, p in RL:
        if hyp != last_h:
            print("\n[%s]" % hyp)
            print(hdr % "규칙")
            last_h = hyp
        R = {"hyp": hyp, "name": name, "p": {k: v for k, v in p.items()}, "codes": {}}
        perday_A, perday_B = {}, {}
        for c in L.PANEL + ("229200pen",):
            DS = pen if c == "229200pen" else days[c]
            vals = [L.apply(D, fn, p) for D in DS]
            cand = [v[0] for v in vals]
            dA = [x - D.base for x, D in zip(cand, DS)]
            dB = [x - D.baseB for x, D in zip(cand, DS)]
            skipped = [D.base for v, D in zip(vals, DS) if v[1] < 1e-9]
            R["codes"][c] = {"n": len(DS), "sum": sum(cand), "base": sum(D.base for D in DS), "baseB": sum(D.baseB for D in DS), "dA": sum(dA), "tA": L.tstat(dA), "dB": sum(dB), "tB": L.tstat(dB),
                             "bought": sum(1 for v in vals if v[1] > 1e-9), "share": sum(v[1] for v in vals) / len(vals), "skip_base_mean": sum(skipped) / len(skipped) if skipped else None,
                             "worst": min(cand), "by_leg": {k: [sum(1 for D in DS if leg[D.d] == k), sum(x for x, D in zip(dA, DS) if leg[D.d] == k), sum(x for x, D in zip(dB, DS) if leg[D.d] == k),
                                                                L.tstat([x for x, D in zip(dB, DS) if leg[D.d] == k])] for k in ("P", "G", "PG")}}
            res["n_tests"] += 1
            if c != "229200pen":
                for D, a_, b_ in zip(DS, dA, dB):
                    perday_A.setdefault(D.d, []).append(a_)
                    perday_B.setdefault(D.d, []).append(b_)
            L.write_days("days/%s__%s" % (rid, c), [(D.d, D.base, x) for D, x in zip(DS, cand)])
        pa = [sum(v) / len(v) for d, v in sorted(perday_A.items())]
        pb = [sum(v) / len(v) for d, v in sorted(perday_B.items())]
        R["panel"] = {"n": len(pa), "dA_mean": sum(pa) / len(pa), "tA": L.tstat(pa), "dB_mean": sum(pb) / len(pb), "tB": L.tstat(pb), "dA_sum": sum(pa), "dB_sum": sum(pb),
                      "by_leg": {k: [sum(1 for d in sorted(perday_B) if leg[d] == k), sum(x for x, d in zip(pb, sorted(perday_B)) if leg[d] == k),
                                     L.tstat([x for x, d in zip(pb, sorted(perday_B)) if leg[d] == k])] for k in ("P", "G", "PG")}}
        res["rules"][rid] = R
        a, q, P = R["codes"]["233740"], R["codes"]["229200pen"], R["panel"]
        print("  %-58s | %+7.2f %+6.2f(%+4.1f) %+6.2f(%+4.1f) %2d/%.2f %s | %+5.2f %+5.2f | %+.3f(%+4.1f) %+.3f(%+4.1f)" % (
            (rid + " " + name)[:58], a["sum"], a["dA"], a["tA"], a["dB"], a["tB"], a["bought"], a["share"],
            ("%+.2f" % a["skip_base_mean"]) if a["skip_base_mean"] is not None else "  -  ", q["dA"], q["dB"], P["dA_mean"], P["tA"], P["dB_mean"], P["tB"]))

    # ---- H3 다리별: 시가 기준 지정가(H1) 9가지
    print("\n[H3] 다리별(패널 8종목 날 평균, 기준 B 대비 합 %p · 날 수 · t): 시가 기준 지정가 → 안 되면 시장가")
    for k in (0.0, 0.1, 0.2):
        for T in ("0910", "0930", "1000"):
            rid = "h1_lim_o_k%03d_%s_mkt" % (round(k * 100), T)
            P = res["rules"][rid]["panel"]["by_leg"]
            a = res["rules"][rid]["codes"]["233740"]["by_leg"]
            print("  %-28s 패널 " % rid + " ".join("%s %+.2f(%d일,t%+.1f)" % (g, P[g][1], P[g][0], P[g][2]) for g in ("P", "G", "PG")) + "  | 233740 " + " ".join("%s %+.2f(t%+.1f)" % (g, a[g][2], a[g][3]) for g in ("P", "G", "PG")))
            res["n_tests"] += 3
    with open(os.path.join(L.OUT, "min_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    print("\n돌린 시험(규칙 × 값 × 종목): %d · 저장 %s" % (res["n_tests"], os.path.join(L.OUT, "min_results.json")))


if __name__ == "__main__":
    sys.exit(main())
