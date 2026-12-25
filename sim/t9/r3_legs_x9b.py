"""팀 9 셋째 바퀴 검증 · r2_legsexit_x9b: P만인 산 날이 10시에 이익이면(10:00의 값 ≥ 산 값) 그 값 − 한 칸에 전부 판다.

규칙 글(collect/data/team9/r3/legs_brief.md)만 보고 따로 짠 계산이다. 얼린 스크립트를 부르지 않는다. 주문 없음.
못박은 값: 시각 10:00, 기준 0폭(산 값 이상), 전부, 233740 일반 100%. 값을 바꾸지 않는다(흔들기는 5번 선을 보려는 것이고 전부 찍는다).

  python3 -m sim.t9.r3_legs_x9b find      # 찾는 기간(~ 2025-12-31)만: 얼린 쪽의 날마다 값과 맞댄다. 잠근 기간을 읽지 않는다
  python3 -m sim.t9.r3_legs_x9b lock      # 잠근 기간(2026-01-02 ~ 12-24) 한 번: 날마다 값을 r3/r2_legsexit_x9b_lock.csv로
  python3 -m sim.t9.r3_legs_x9b extra     # 잠근 기간의 비용 두 배 · 값 흔들기 · 다른 종목 · 1분봉으로 본 10시 값
"""
import os
import sys

from sim.t9 import r3_legs_core as C

ID = "r2_legsexit_x9b"
FIND = ("20240101", "20251231")
LOCK = ("20260102", "20261224")
FROZEN = os.path.join(C.DATA, "team9", "r2_legsexit", "F_x9b_233740.csv")


def rule(a, b, **kw):
    p = dict(code="233740", frac=1.0, cost=1.0, legs=("P",), k=0.0, start="0900", part=1.0, src="hour")
    p.update(kw)
    return C.apply(a=a, b=b, **p)


def find():
    rows, hit = rule(*FIND)
    C.write(ID + "_find", rows)
    print("찾는 기간(내 계산):", C.brief(rows))
    T = C.read_csv(FROZEN)
    both, om, ot, db, dc, worst = C.compare(rows, T)
    print("얼린 쪽과: 같이 있는 날 %d · 나만 %d %s · 저쪽만 %d %s · base 최대 차 %.5f%%p · cand 최대 차 %.5f%%p" % (len(both), len(om), om[:5], len(ot), ot[:5], db, dc))
    for (d, m, t) in worst:
        print("   %s 나 %+.5f → %+.5f | 얼린 쪽 %+.5f → %+.5f" % (d, m[0], m[1], t[0], t[1]))
    print("얼린 쪽 합: 기준 %+.2f → 후보 %+.2f" % (sum(v[0] for v in T.values()), sum(v[1] for v in T.values())))


def lock():
    rows, hit = rule(*LOCK)
    p = C.write(ID + "_lock", rows)
    print(p)
    print("잠근 기간:", C.brief(rows))
    for nm, (x, y) in (("상반기", ("20260101", "20260630")), ("하반기", ("20260701", "20261231"))):
        print(" ", nm, C.brief([r for r in rows if x <= r[0] <= y]))
    print("걸린 날(d 다리 산 값 10시 값 → 종가 | 계좌 대비 기준 → 후보):")
    for h in hit:
        print("   %s %-2s px %.1f v %.1f c %.1f w %.3f | %+.3f → %+.3f (%+.3f)" % (h["d"], h["leg"], h["px"], h["v"], h["c"], h["w"], h["base"], h["cand"], h["cand"] - h["base"]))
    legs = {}
    for g in C.bought("233740", 1.0, *LOCK):
        legs[g["leg"]] = legs.get(g["leg"], 0) + 1
    print("다리별 산 날:", legs)


def extra():
    a, b = LOCK
    out = []
    P = lambda nm, rows: (out.append((nm, rows)), print("  %-34s %s" % (nm, C.brief(rows))))
    print("[잠근 기간 · 233740] 못박은 값과 비용 · 값 흔들기")
    P("못박은 값", rule(a, b)[0])
    r2 = rule(a, b, cost=2.0)[0]
    P("비용 두 배", r2)
    C.write(ID + "_lock_cost2", r2)
    P("기준 +0.25폭", rule(a, b, k=0.25)[0])
    P("기준 −0.25폭", rule(a, b, k=-0.25)[0])
    P("11시(기준 0폭)", rule(a, b, start="1000")[0])
    P("10시 절반", rule(a, b, part=0.5)[0])
    P("조건 없이(P 날 모두 10시)", rule(a, b, k=None)[0])
    P("모든 다리(10시에 이익이면)", rule(a, b, legs=("P", "G", "PG"))[0])
    print("[잠근 기간 · 상반기 / 하반기] 흔들기")
    for nm, kw in (("못박은 값", {}), ("비용 두 배", {"cost": 2.0}), ("기준 +0.25폭", {"k": 0.25}), ("기준 −0.25폭", {"k": -0.25}), ("11시", {"start": "1000"})):
        rows = rule(a, b, **kw)[0]
        h1 = [r for r in rows if r[0] <= "20260630"]
        h2 = [r for r in rows if r[0] > "20260630"]
        print("  %-14s 상 %+.2f%%p(바뀐 %d) · 하 %+.2f%%p(바뀐 %d)" % (nm, sum(r[2] - r[1] for r in h1), sum(abs(r[2] - r[1]) > 1e-9 for r in h1),
                                                              sum(r[2] - r[1] for r in h2), sum(abs(r[2] - r[1]) > 1e-9 for r in h2)))
    print("[잠근 기간 · 다른 종목] 같은 규칙(판정은 같고 산 값 · 넣는 돈 · 10시 값은 그 종목 것)")
    for code, frac in (("229200", 0.7), ("233160", 1.0), ("122630", 1.0)):
        rows = rule(a, b, code=code, frac=frac)[0]
        P("%s(%d%%)" % (code, frac * 100), rows)
        C.write("%s_lock_%s" % (ID, code), rows)
        r2 = rule(a, b, code=code, frac=frac, cost=2.0)[0]
        P("%s(%d%%) 비용 두 배" % (code, frac * 100), r2)
    print("[1분봉으로 본 10시 값(09:59 봉의 종가)] 잠근 기간 · 233740")
    rm, hm = rule(a, b, src="min")
    P("1분봉", rm)
    C.write(ID + "_lock_min", rm)
    rh, hh = rule(a, b)
    MH, MM = {r[0]: r for r in rh}, {r[0]: r for r in rm}
    dmax = max(abs(MH[d][2] - MM[d][2]) for d in MH)
    flips = [d for d in MH if (abs(MH[d][2] - MH[d][1]) > 1e-9) != (abs(MM[d][2] - MM[d][1]) > 1e-9)]
    print("  1시간봉 대 1분봉: cand 최대 차 %.4f%%p · 걸림이 갈린 날 %s" % (dmax, flips))
    VH, VM = {h["d"]: h for h in hh}, {h["d"]: h for h in hm}
    for d in sorted(set(VH) | set(VM)):
        x, y = VH.get(d), VM.get(d)
        print("   %s 1시간봉 %s · 1분봉 %s" % (d, "%.1f" % x["raw"] if x else "안 걸림", "%.1f" % y["raw"] if y else "안 걸림"))


if __name__ == "__main__":
    m = sys.argv[1] if len(sys.argv) > 1 else "find"
    {"find": find, "lock": lock, "extra": extra}[m]()
