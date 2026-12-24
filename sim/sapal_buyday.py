#!/usr/bin/env python3
"""사는 날에만 사팔사팔(§4-63, 주문 없음). 날 고르기 규칙(sim/rethink.py의 새 기본: 오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭)이
'산다'라고 한 날에만 사팔사팔을 돌리면 남는지 본다. 사는 날의 판정은 9시 시가 뒤에 나오고, 시험대의 첫 매수는 9시 1분 봉이 끝난 뒤다.

  python3 -m sim.sapal_buyday            1분봉 시험대(sim/sapal_min.py, 2025-12-01 ~): 처음 규칙의 신호 × 익절 칸 수 24가지 + 최종 후보 네 크기
  python3 -m sim.sapal_buyday --ticks    실제 틱 시험대(sim/sapal_eval.py, 2026-11-19 ~)로 처음 규칙만 맞대 본다
  python3 -m sim.sapal_buyday --exits    파는 법만 바꿔 본다(§4-64, sim/sapal_strats/x_exit.py): 따라가며 팔기 · 손절 · 시간 정리 · 본전 지키기
  python3 -m sim.sapal_buyday --json F   표의 숫자를 파일로
  python3 -m sim.sapal_buyday --new 20261225   그 날짜부터의 새 날만 날마다(판정 · 처음 규칙 · 최종 후보). daily.sh가 부른다. 규칙을 고치면 이 날짜를 옮긴다

고르는 법: 설정은 찾는 기간(~ 2026-06-30)의 사는 날로만 고르고, 그 뒤(2026-07-01 ~)의 사는 날로 채점한다. 뒤 기간은 다른 시험에서 이미 열어 본 날이다.

결과(2026-12-25, 1분봉 262일 · 사는 날 64일, 계좌 대비 날마다 손익의 합, 보수적 체결 · 수수료):
  KODEX 코스닥150레버리지  처음 규칙(3칸 · +5칸) 사는 날 −9.8% · 쉬는 날 −56.1% | 같은 64일을 규칙대로 들고 있기 +26.7%
  24가지 가운데 사는 날 합이 0을 넘은 것은 신호 1칸 · 익절 30칸 하나(+0.04%)뿐이고(익절을 멀리 둘수록 0에 가까워진다), 찾는 기간에는 24가지 모두 마이너스,
  거기서 가장 덜 잃은 설정(5칸 · 5칸)도 뒤 기간에 −0.27%였다. 실제 틱 26일: 사는 7일 −0.31% · 쉬는 19일 −12.27%(같은 7일 들고 있기 +7.10%).
"""
import json
import os
import sys
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sim import sapal_min as B  # noqa: E402
from sim import rethink as RT  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
STR = os.path.join(ROOT, "sim", "sapal_strats")
NAME = {"233740": "KODEX 코스닥150레버리지", "233160": "TIGER 코스닥150 레버리지", "122630": "KODEX 레버리지"}
UPS, GS, SIZES = (1, 3, 5), (1, 2, 3, 5, 8, 12, 20, 30), (1, 5, 10, 20)
FIND_UNTIL = "20260630"


def go_days():
    """{날짜: 그날 날 고르기 규칙이 '산다'였는가}. 판단 값은 collect/data/pup_233740.json, 기준은 rethink.json(그림자 매매가 쓰는 값)."""
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    plan = RT.load_plan(DATA)
    return {d: bool(RT.go_b(p, plan.get(d[:4]))) for d, p in P.items()}


def hold_days():
    """{날짜: 규칙대로 9시 1분쯤 사서 종가에 판 손익 %(넣는 돈은 출렁임에 맞춤, 비용 포함)} — 수익 시뮬레이터의 자료. 없으면 빈 것."""
    p = os.path.join(DATA, "simpage", "stocks_raw.json")
    if not os.path.exists(p):
        return {}
    raw = json.load(open(p, encoding="utf-8"))
    return dict(zip(raw["days"], raw["res"]["233740"]["gen_base"]))


def variants():
    v = [("b_%d_%d" % (u, g), "m_base.py", {"up": u, "g": g}) for u in UPS for g in GS]
    return v + [("k_%d" % z, "k_final.py", {"size": z}) for z in SIZES]


def run(a):
    code, f, prm = a
    m = B.load_strategy(os.path.join(STR, f))
    p = dict(getattr(m, "PARAMS", {}), **prm)
    D = B.load_code(code)
    rows = []
    for d in sorted(D):
        if d >= "20251201":
            pnl, tr = B.run_day(m.make(p), B.Day(code, d, D[d]), D)
            eod = [t for t in tr if t[5] == "eod"]
            rows.append((d, pnl, len(tr), sum(t[6] > 0 for t in tr), len(eod), sum(t[6] for t in eod), sum(t[6] * B.MAX_LOTS / t[4] for t in tr)))
    return rows


def stat(rows):
    v = [r[1] for r in rows]
    n = sum(r[2] for r in rows)
    if not v:
        return {"days": 0}
    return {"days": len(v), "sum": sum(v), "mean": sum(v) / len(v), "win_days": sum(x > 1e-9 for x in v), "lose_days": sum(x < -1e-9 for x in v), "worst": min(v),
            "lots": n, "lot_win": 100 * sum(r[3] for r in rows) / n if n else 0, "lot_eod": 100 * sum(r[4] for r in rows) / n if n else 0,
            "eod_sum": sum(r[5] for r in rows), "per_lot": sum(r[6] for r in rows) / n if n else 0}


def line(lab, s):
    if not s.get("days"):
        return "  %-12s 0일" % lab
    return "  %-12s %3d일 · 합 %+7.2f%% · 하루 %+.3f%% · 이익 %3d일 · 손실 %3d일 · 가장 나쁜 날 %+.2f%% · 묶음 %6d개(익절 %5.1f%% · 장 끝까지 물림 %4.1f%% · 묶음 하나 %+.3f%%) · 물린 묶음의 손익 합 %+.2f%%" % (
        lab, s["days"], s["sum"], s["mean"], s["win_days"], s["lose_days"], s["worst"], s["lots"], s["lot_win"], s["lot_eod"], s["per_lot"], s["eod_sum"])


def minute():
    GO, H = go_days(), hold_days()
    V = variants()
    jobs = [(c, f, p) for c in NAME for (_, f, p) in V]
    with Pool(max(2, (os.cpu_count() or 4) - 2)) as pool:
        R = pool.map(run, jobs, chunksize=1)
    res = {c: {V[j][0]: R[i * len(V) + j] for j in range(len(V))} for i, c in enumerate(NAME)}
    out = {"find_until": FIND_UNTIL, "codes": {}}
    for c in NAME:
        days = [r[0] for r in res[c]["b_3_5"]]
        miss = [d for d in days if d not in GO]
        go = {d for d in days if GO.get(d)}
        split = lambda rows, a="0", z="9": ([r for r in rows if r[0] in go and a <= r[0] <= z], [r for r in rows if r[0] not in go and a <= r[0] <= z])
        print("\n#### %s · %s ~ %s %d일(사는 날 %d · 쉬는 날 %d%s)" % (NAME[c], days[0], days[-1], len(days), len(go), len(days) - len(go), " · 판단 값이 없는 날 %d" % len(miss) if miss else ""))
        o = out["codes"][c] = {"days": len(days), "go": len(go), "grid": {}, "k": {}}
        for key, lab in (("b_3_5", "처음 규칙(신호 3칸 · 익절 5칸 · 묶음 1%)"), ("k_20", "최종 후보(묶음 20%)")):
            g, r = split(res[c][key])
            print(lab); print(line("사는 날에만", stat(g))); print(line("쉬는 날에만", stat(r)))
            o[key] = {"go": stat(g), "rest": stat(r)}
        if H:
            hv = [H.get(d, 0.0) for d in sorted(go)]
            print("같은 사는 날을 규칙대로 들고 있기(233740 · 9시 1분쯤 → 종가): 합 %+.2f%% · 이익 %d일 · 손실 %d일 · 가장 나쁜 날 %+.2f%%" % (sum(hv), sum(x > 0 for x in hv), sum(x < 0 for x in hv), min(hv)))
            o["hold"] = {"sum": sum(hv), "win_days": sum(x > 0 for x in hv), "lose_days": sum(x < 0 for x in hv), "worst": min(hv)}
            o["hold_find"] = sum(H.get(d, 0.0) for d in go if d <= FIND_UNTIL); o["hold_after"] = sum(H.get(d, 0.0) for d in go if d > FIND_UNTIL)
        print("처음 규칙의 신호(세로) × 익절 칸 수(가로): 사는 날 합 % | 쉬는 날 합 %")
        print("        " + "".join("%8d" % g for g in GS) + "   |" + "".join("%8d" % g for g in GS))
        for u in UPS:
            a, b = [], []
            for g in GS:
                x, y = split(res[c]["b_%d_%d" % (u, g)])
                sx, sy = stat(x), stat(y)
                a.append(sx["sum"]); b.append(sy["sum"])
                f1, f2 = split(res[c]["b_%d_%d" % (u, g)], z=FIND_UNTIL)[0], split(res[c]["b_%d_%d" % (u, g)], a=str(int(FIND_UNTIL) + 1))[0]
                o["grid"]["%d_%d" % (u, g)] = {"go": sx["sum"], "rest": sy["sum"], "go_worst": sx["worst"], "go_find": sum(r[1] for r in f1), "go_after": sum(r[1] for r in f2),
                                               "lot_win": sx["lot_win"], "lot_eod": sx["lot_eod"], "lots": sx["lots"]}
            print("  %d칸  " % u + "".join("%+8.1f" % x for x in a) + "   |" + "".join("%+8.1f" % x for x in b))
        G = o["grid"]
        best = max(G, key=lambda k: G[k]["go_find"])
        nf, na = sum(v["go_find"] > 0 for v in G.values()), sum(v["go_after"] > 0 for v in G.values())
        n1, n2 = len([d for d in go if d <= FIND_UNTIL]), len([d for d in go if d > FIND_UNTIL])
        print("찾는 기간(~ %s, 사는 날 %d일)에 가장 좋았던 설정: 신호 %s칸 · 익절 %s칸 → 찾는 기간 %+.2f%% · 그 뒤(사는 날 %d일) %+.2f%%" % (
            FIND_UNTIL, n1, best.split("_")[0], best.split("_")[1], G[best]["go_find"], n2, G[best]["go_after"]))
        print("24가지 가운데 사는 날 합이 플러스: 찾는 기간 %d가지 · 그 뒤 %d가지 · 두 기간 모두 %d가지" % (nf, na, sum(v["go_find"] > 0 and v["go_after"] > 0 for v in G.values())))
        if H:
            print("같은 날 들고 있기: 찾는 기간 %+.2f%% · 그 뒤 %+.2f%%" % (o["hold_find"], o["hold_after"]))
        o["pick"] = {"key": best, "find": G[best]["go_find"], "after": G[best]["go_after"], "n_find": n1, "n_after": n2, "pos_find": nf, "pos_after": na,
                     "pos_both": sum(v["go_find"] > 0 and v["go_after"] > 0 for v in G.values())}
        for z in SIZES:
            g, r = split(res[c]["k_%d" % z])
            o["k"][str(z)] = {"go": stat(g), "rest": stat(r)}
    return out


EXITS = [("지금: 익절 5칸 지정가", {"g": 5}),
         ("익절 12칸", {"g": 12}), ("익절 30칸", {"g": 30}), ("안 판다(장 끝에만)", {"g": None})] + \
        [("고점에서 %d칸 내려오면" % k, {"g": None, "trail": k}) for k in (3, 5, 8, 12, 20, 40)] + \
        [("%d칸 오른 뒤 고점에서 %d칸" % (a, k), {"g": None, "trail": k, "arm": a}) for a in (5, 12) for k in (3, 5, 8, 12)] + \
        [("익절 5칸 + 손절 %d칸" % k, {"g": 5, "stop": k}) for k in (5, 10, 20, 40)] + \
        [("익절 5칸 + %d분 지나면 정리" % n, {"g": 5, "tmax": n}) for n in (10, 30, 60, 120)] + \
        [("고점에서 %d칸 + 손절 %d칸" % (k, s), {"g": None, "trail": k, "stop": s}) for k in (8, 20) for s in (10, 20)] + \
        [("익절 %d칸 + %d칸 오르면 본전 지키기" % (g, b), {"g": g, "be": b}) for g, b in ((12, 5), (30, 5), (30, 12))] + \
        [("고점에서 %d칸 + %d분 지나면 정리" % (k, n), {"g": None, "trail": k, "tmax": n}) for k, n in ((8, 60), (20, 120))]


def run_exit(a):
    code, prm = a
    return run((code, "x_exit.py", dict(prm, inner_params={"up": 3})))


def exits():
    """파는 법만 바꿔 본다(§4-64): 사는 것은 처음 규칙(신호 3칸 · 묶음 하나 = 계좌의 1/100) 그대로, 파는 법은 EXITS. 사는 날 / 쉬는 날, 찾는 기간 / 그 뒤."""
    GO, H = go_days(), hold_days()
    jobs = [(c, p) for c in NAME for (_, p) in EXITS]
    with Pool(max(2, (os.cpu_count() or 4) - 2)) as pool:
        R = pool.map(run_exit, jobs, chunksize=1)
    out = {"find_until": FIND_UNTIL, "codes": {}}
    for i, c in enumerate(NAME):
        rows0 = R[i * len(EXITS)]
        go = {r[0] for r in rows0 if GO.get(r[0])}
        n1, n2 = len([d for d in go if d <= FIND_UNTIL]), len([d for d in go if d > FIND_UNTIL])
        print("\n#### %s · 사는 날 %d일(찾는 기간 %d · 그 뒤 %d) · 쉬는 날 %d일 — 계좌 대비 합 %%" % (NAME[c], len(go), n1, n2, len(rows0) - len(go)))
        print("  %-34s %8s %8s %8s %9s %8s %7s %7s %9s" % ("파는 법", "사는 날", "찾는기간", "그 뒤", "가장나쁜날", "쉬는 날", "묶음 수", "이익%", "묶음하나%"))
        o = out["codes"][c] = {"go": len(go), "n_find": n1, "n_after": n2, "rows": []}
        for j, (name, prm) in enumerate(EXITS):
            rows = R[i * len(EXITS) + j]
            g, r = [x for x in rows if x[0] in go], [x for x in rows if x[0] not in go]
            sg, sr = stat(g), stat(r)
            f1, f2 = sum(x[1] for x in g if x[0] <= FIND_UNTIL), sum(x[1] for x in g if x[0] > FIND_UNTIL)
            o["rows"].append({"name": name, "prm": prm, "go": sg["sum"], "find": f1, "after": f2, "worst": sg["worst"], "rest": sr["sum"], "lots": sg["lots"],
                              "lot_win": sg["lot_win"], "per_lot": sg["per_lot"], "win_days": sg["win_days"], "lose_days": sg["lose_days"]})
            print("  %-34s %+8.2f %+8.2f %+8.2f %+9.2f %+8.1f %7d %7.1f %+9.3f" % (name, sg["sum"], f1, f2, sg["worst"], sr["sum"], sg["lots"], sg["lot_win"], sg["per_lot"]))
        rr = o["rows"]
        best = max(rr, key=lambda x: x["find"])
        o["pick"] = {"name": best["name"], "find": best["find"], "after": best["after"]}
        o["pos_both"] = [x["name"] for x in rr if x["find"] > 0 and x["after"] > 0]
        print("찾는 기간에 가장 좋았던 파는 법: %s → 찾는 기간 %+.2f%% · 그 뒤 %+.2f%%  |  두 기간 모두 플러스: %d / %d가지" % (best["name"], best["find"], best["after"], len(o["pos_both"]), len(rr)))
        if H:
            o["hold_find"] = sum(H.get(d, 0.0) for d in go if d <= FIND_UNTIL); o["hold_after"] = sum(H.get(d, 0.0) for d in go if d > FIND_UNTIL)
            print("같은 사는 날을 규칙대로 들고 있기(233740): 찾는 기간 %+.2f%% · 그 뒤 %+.2f%%" % (o["hold_find"], o["hold_after"]))
    return out


def new_days(a):
    """a(YYYYMMDD)부터의 날만 날마다: 그날의 판정과 처음 규칙(묶음 1%) · 최종 후보(묶음 1% · 20%)의 손익(계좌 대비 %)."""
    GO = go_days()
    V = [("b", "m_base.py", {"up": 3, "g": 5}), ("k1", "k_final.py", {"size": 1}), ("k20", "k_final.py", {"size": 20})]
    for c in NAME:
        R = {k: {r[0]: r[1] for r in run((c, f, p)) if r[0] >= a} for k, f, p in V}
        days = sorted(R["b"])
        if not days:
            print("%s: %s부터의 1분봉이 아직 없음" % (NAME[c], a)); continue
        print("%s · %s ~ %s %d일" % (NAME[c], days[0], days[-1], len(days)))
        for d in days:
            print("  %s %s  처음 규칙 %+.2f%% · 최종 후보 %+.2f%%(묶음 20%%면 %+.2f%%)" % (d, "산다" if GO.get(d) else "쉰다" if d in GO else "판정 없음", R["b"][d], R["k1"][d], R["k20"][d]))
        for lab, ds in (("사는 날", [d for d in days if GO.get(d)]), ("쉬는 날", [d for d in days if not GO.get(d)])):
            print("  %s %d일 합: 처음 규칙 %+.2f%% · 최종 후보 %+.2f%%(묶음 20%%면 %+.2f%%)" % (lab, len(ds), sum(R["b"][d] for d in ds), sum(R["k1"][d] for d in ds), sum(R["k20"][d] for d in ds)))


def ticks():
    """실제 틱(2026-11-19 ~)으로 처음 규칙을 맞대 본다. 틱 시험대의 손익은 100묶음 대비 %다."""
    from sim import sapal_eval as E
    GO = go_days()
    m = E.load_strategy(os.path.join(STR, "base.py"))
    data = E.load(list(NAME), split="all")
    out = {}
    for c, days in data.items():
        rows = []
        for D in days:
            pct, tr = E.run_day(m.make(dict(m.PARAMS)), D)
            rows.append((D.d, pct, len(tr), sum(1 for x in tr if x[3] > x[1])))
        g, r = [x for x in rows if GO.get(x[0])], [x for x in rows if not GO.get(x[0])]
        print("\n#### 실제 틱 · %s · %s ~ %s %d일 · 처음 규칙(%s)" % (NAME[c], rows[0][0], rows[-1][0], len(rows), json.dumps(m.PARAMS)))
        o = out[c] = {}
        for lab, x, k in (("사는 날에만", g, "go"), ("쉬는 날에만", r, "rest")):
            v = [q[1] for q in x]; n = sum(q[2] for q in x)
            if v:
                print("  %s %2d일 · 합 %+7.2f%% · 하루 %+.3f%% · 이익 %d일 · 가장 나쁜 날 %+.2f%% · 묶음 %d개(익절 %.1f%%)" % (lab, len(v), sum(v), sum(v) / len(v), sum(q > 0 for q in v), min(v), n, 100 * sum(q[3] for q in x) / max(1, n)))
                o[k] = {"days": len(v), "sum": sum(v), "mean": sum(v) / len(v), "win_days": sum(q > 0 for q in v), "worst": min(v), "lots": n, "lot_win": 100 * sum(q[3] for q in x) / max(1, n),
                        "list": [(q[0], round(q[1], 3)) for q in x]}
    return out


def main():
    if "--new" in sys.argv:
        return new_days(sys.argv[sys.argv.index("--new") + 1])
    out = {"ticks": ticks()} if "--ticks" in sys.argv else exits() if "--exits" in sys.argv else minute()
    if "--json" in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
