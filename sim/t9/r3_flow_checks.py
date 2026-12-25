"""팀 9 셋째 바퀴 · flow 묶음 검증자의 곁 확인(선 3 · 4 · 5 · 6과 '깨진 것'의 조건을 재는 데 쓸 값). 주문 없음 · 읽기만.

내 재계산(sim/t9/r3_flow_flow.py)만 부른다. 얼린 스크립트 · 그 갈래의 lib은 부르지 않는다.
값을 바꿔 '되게' 만들려는 것이 아니다. 흔들기는 부호가 같은지를 보려는 것이고 전부 찍는다.

  python3 -m sim.t9.r3_flow_checks            # 잠근 기간 2025-07-01 ~ 2026-12-24
"""
import os
import random
import statistics as st
import sys

from sim.t9 import r3_flow_flow as M

A, B = "20250701", "20261224"
FA, FB = "20210101", "20250630"
OUT = os.path.join(M.DATA, "team9", "r3")


def one(tag, rows):
    s = M.summary(rows)
    print("  %-26s %s" % (tag, M.fmt(s)))
    return s


def main():
    W = M.World(B, "233740", 60)
    print("[0] 본 시험 — 잠근 기간 %s ~ %s, 233740 × 1.0" % (A, B))
    rows = M.run(W, A, B)
    s0 = M.report(rows)

    print("[0b] 반 해씩(기준 → 후보, 줄인 날)")
    for (x, y, nm) in (("20250701", "20251231", "2025 하반기"), ("20260101", "20260630", "2026 상반기"), ("20260701", "20261224", "2026 하반기")):
        rr = [r for r in rows if x <= r["d"] <= y]
        s = M.summary(rr)
        cut = [r for r in rr if r["cut"]]
        print("  %s: %d일 · 산 날 %d · 줄인 날 %d · 기준 %+.2f → 후보 %+.2f (차이 %+.2f) · 폭 %.2f → %.2f · 줄인 날의 base 합 %+.2f"
              % (nm, s["n"], s["buy"], s["cut"], s["base"], s["cand"], s["diff"], s["mdd_b"], s["mdd_c"], sum(r["base"] for r in cut)))

    print("[0c] 줄인 날의 다리(P · G · PG)와 날마다 차이")
    for r in rows:
        if r["cut"]:
            print("    %s %-2s fz %+.3f base %+7.3f → cand %+7.3f (차이 %+.3f)" % (r["d"], r["leg"], r["fz"], r["base"], r["cand"], r["cand"] - r["base"]))

    print("[3] 비용 두 배(수수료 · 늦게 사는 비용 · 호가 모두 × 2)")
    rc = M.run(W, A, B, cost2=True)
    one("비용 두 배", rc)
    M.write_csv(os.path.join(OUT, "flow_lock_cost2.csv"), rc)

    print("[5] 값 흔들기 — 잠근 기간의 부호(전부 찍는다. 얼린 값: 경계 −0.5 · 배수 0.5 · 창 60 · 현물 + 선물 평균)")
    for thr in (-1.0, -0.75, -0.5, -0.25, 0.0):
        one("경계 %+.2f" % thr, M.run(W, A, B, thr=thr))
    for mult in (0.0, 0.25, 0.5, 0.75):
        one("배수 %.2f" % mult, M.run(W, A, B, mult=mult))
    for win in (20, 40, 60, 80, 120):
        W.set_win(win)
        one("창 %d" % win, M.run(W, A, B))
    W.set_win(60)
    for mix in ("avg", "spot", "fut"):
        one("섞기 %s" % mix, M.run(W, A, B, mix=mix))

    print("[5b] fz에 잡음(표준편차 0.17)을 넣어 1,000번 — 잠근 기간")
    rnd = random.Random(11)
    ds, ms, ns = [], [], []
    for _ in range(1000):
        s = M.summary(M.run(W, A, B, noise=0.17, rnd=rnd))
        ds.append(s["diff"]); ms.append(s["mdd_c"]); ns.append(s["cut"])
    ds.sort()
    print("  합 차이 가운데 %+.2f (5%% %+.2f ~ 95%% %+.2f) · 차이 > 0인 비율 %.0f%% · 폭 평균 %.2f(기준 %.2f) · 줄인 날 평균 %.1f"
          % (ds[500], ds[50], ds[949], 100.0 * sum(d > 0 for d in ds) / 1000, sum(ms) / 1000, s0["mdd_b"], sum(ns) / 1000))

    print("[6] 다른 종목(같은 판정 · 같은 fz, 그 종목의 값과 vol5) — 잠근 기간")
    for code, frac in (("229200", 0.7), ("233160", 1.0), ("122630", 1.0), ("069500", 0.7), ("091160", 0.7)):
        try:
            Wc = M.World(B, code, 60)
        except Exception as e:                                   # 파일이 없으면 넘어간다
            print("  %s 읽지 못함: %s" % (code, e))
            continue
        rr = M.run(Wc, A, B, frac=frac)
        print("  %s × %.1f" % (code, frac))
        M.report(rr)
        M.write_csv(os.path.join(OUT, "flow_lock_%s.csv" % code), rr)

    print("[6b] 옛 기간 2019 ~ 2020(2021년 기준을 씀) — 얼린 쪽이 이미 본 기간이다")
    Wo = M.World("20201231", "233740", 60)
    one("2019 ~ 2020", M.run(Wo, "20190101", "20201231", old_ok=True))

    print("[8] 설명이 틀렸다면 보였을 것: fz < −0.5가 '산 날 안에서만' 가르는가, 날 전체를 가르는가 — 233740의 시가 → 종가(비용 없음, 넣는 돈 무시)")
    for (x, y, nm) in ((FA, FB, "찾는 기간"), (A, B, "잠근 기간")):
        buy = {r["d"] for r in M.run(W, x, y) if r["buy"]}
        grp = {"산 날 · A": [], "산 날 · 그 밖": [], "쉰 날 · A": [], "쉰 날 · 그 밖": []}
        for d in W.td:
            if not (x <= d <= y):
                continue
            fz = W.fz(d)
            if fz is None:
                continue
            o, h, l, c = W.tB[d]
            grp[("산 날" if d in buy else "쉰 날") + (" · A" if fz < -0.5 else " · 그 밖")].append((c / o - 1) * 100.0)
        print("  " + nm + ": " + " | ".join("%s %d일 %+.3f%%(t %+.1f)" % (k, len(v), sum(v) / len(v) if v else 0.0, M.tstat(v)) for k, v in grp.items()))
        for kind in ("산 날", "쉰 날"):
            xa, xr = grp[kind + " · A"], grp[kind + " · 그 밖"]
            if len(xa) > 2 and len(xr) > 2:
                se = (st.variance(xa) / len(xa) + st.variance(xr) / len(xr)) ** 0.5
                print("    %s: A − 그 밖 %+.3f%%p (웰치 t %+.2f)" % (kind, sum(xa) / len(xa) - sum(xr) / len(xr), (sum(xa) / len(xa) - sum(xr) / len(xr)) / se))

    print("[4] 합친 기간(찾는 기간 + 잠근 기간)의 날마다 값 → flow_all.csv (공통 채점기로 따로 잰다)")
    allrows = M.run(W, FA, B)
    one("2021-01 ~ 2026-12", allrows)
    M.write_csv(os.path.join(OUT, "flow_all.csv"), allrows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
