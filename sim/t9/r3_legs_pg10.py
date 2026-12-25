"""팀 9 셋째 바퀴 검증 · r2_legsexit_pg10: 오를 가능성과 크게 오른 시작이 둘 다인 날(PG)은 10:00의 값 − 한 칸에 전부 판다.

규칙 글(collect/data/team9/r3/legs_brief.md)만 보고 따로 짠 계산이다. 얼린 스크립트를 부르지 않는다. 주문 없음.
못박은 값: 시각 10:00, 전부, 233740 일반 100%(229200은 70%). 값을 바꾸지 않는다(흔들기는 5번 선을 보려는 것이고 전부 찍는다).

  python3 -m sim.t9.r3_legs_pg10 find     # 찾는 기간(~ 2025-12-31)만: 얼린 쪽의 날마다 값(233740 · 229200)과 맞댄다
  python3 -m sim.t9.r3_legs_pg10 lock     # 잠근 기간(2026-01-02 ~ 12-24) 한 번: 날마다 값을 r3/r2_legsexit_pg10_lock.csv로
  python3 -m sim.t9.r3_legs_pg10 extra    # 잠근 기간의 비용 두 배 · 값 흔들기(11시 · 절반) · 다른 종목 · 1분봉으로 본 10시 값
"""
import os
import sys

from sim.t9 import r3_legs_core as C

ID = "r2_legsexit_pg10"
FIND = ("20240101", "20251231")
LOCK = ("20260102", "20261224")
FROZEN = {"233740": os.path.join(C.DATA, "team9", "r2_legsexit", "A_pg10_233740.csv"),
          "229200": os.path.join(C.DATA, "team9", "r2_legsexit", "A_pg_1000_all_229200.csv")}
FRAC = {"233740": 1.0, "229200": 0.7, "233160": 1.0, "122630": 1.0}


def rule(a, b, **kw):
    p = dict(code="233740", cost=1.0, legs=("PG",), k=None, start="0900", part=1.0, src="hour")
    p.update(kw)
    p.setdefault("frac", FRAC.get(p["code"], 1.0))
    return C.apply(a=a, b=b, **p)


def find():
    for code in ("233740", "229200"):
        rows, hit = rule(*FIND, code=code)
        C.write("%s_find_%s" % (ID, code), rows)
        print("[%s] 찾는 기간(내 계산): %s" % (code, C.brief(rows)))
        T = C.read_csv(FROZEN[code])
        both, om, ot, db, dc, worst = C.compare(rows, T)
        print("  얼린 쪽과: 같이 있는 날 %d · 나만 %d %s · 저쪽만 %d %s · base 최대 차 %.5f%%p · cand 최대 차 %.5f%%p" % (len(both), len(om), om[:5], len(ot), ot[:5], db, dc))
        for (d, m, t) in worst[:3]:
            print("     %s 나 %+.5f → %+.5f | 얼린 쪽 %+.5f → %+.5f" % (d, m[0], m[1], t[0], t[1]))
        print("  얼린 쪽 합: 기준 %+.2f → 후보 %+.2f" % (sum(v[0] for v in T.values()), sum(v[1] for v in T.values())))


def show(hit):
    for h in hit:
        print("   %s %-2s px %.1f v %.1f c %.1f w %.3f | %+.3f → %+.3f (%+.3f)" % (h["d"], h["leg"], h["px"], h["v"], h["c"], h["w"], h["base"], h["cand"], h["cand"] - h["base"]))


def lock():
    rows, hit = rule(*LOCK)
    p = C.write(ID + "_lock", rows)
    print(p)
    print("잠근 기간:", C.brief(rows))
    for nm, (x, y) in (("상반기", ("20260101", "20260630")), ("하반기", ("20260701", "20261231"))):
        print(" ", nm, C.brief([r for r in rows if x <= r[0] <= y]))
    print("걸린 날(d 다리 산 값 10시 값 → 종가 | 계좌 대비 기준 → 후보):")
    show(hit)
    legs, nob = {}, []
    H = C.hours("233740")
    for g in C.bought("233740", 1.0, *LOCK):
        legs[g["leg"]] = legs.get(g["leg"], 0) + 1
        if g["leg"] == "PG" and not C.val_at(H, g):
            nob.append(g["d"])
    print("다리별 산 날:", legs, "· PG인데 10시 봉이 없는 날:", nob)


def extra():
    a, b = LOCK
    P = lambda nm, rows: print("  %-34s %s" % (nm, C.brief(rows)))
    half = lambda rows: "상 %+.2f%%p(바뀐 %d) · 하 %+.2f%%p(바뀐 %d)" % (
        sum(r[2] - r[1] for r in rows if r[0] <= "20260630"), sum(abs(r[2] - r[1]) > 1e-9 for r in rows if r[0] <= "20260630"),
        sum(r[2] - r[1] for r in rows if r[0] > "20260630"), sum(abs(r[2] - r[1]) > 1e-9 for r in rows if r[0] > "20260630"))
    print("[잠근 기간 · 233740] 못박은 값과 비용 · 값 흔들기")
    for nm, kw in (("못박은 값(10시 전부)", {}), ("비용 두 배", {"cost": 2.0}), ("10시 절반", {"part": 0.5}), ("11시 전부", {"start": "1000"}),
                   ("11시 절반", {"start": "1000", "part": 0.5}), ("12시 전부", {"start": "1100"})):
        rows = rule(a, b, **kw)[0]
        P(nm, rows)
        print("  %-34s   %s" % ("", half(rows)))
        if nm == "비용 두 배":
            C.write(ID + "_lock_cost2", rows)
    print("[잠근 기간 · 다른 종목] 같은 규칙(판정은 같고 산 값 · 넣는 돈 · 10시 값은 그 종목 것)")
    for code in ("229200", "233160", "122630"):
        rows, hit = rule(a, b, code=code)
        P("%s(%d%%)" % (code, FRAC[code] * 100), rows)
        print("  %-34s   %s" % ("", half(rows)))
        C.write("%s_lock_%s" % (ID, code), rows)
        P("%s 비용 두 배" % code, rule(a, b, code=code, cost=2.0)[0])
    print("[1분봉으로 본 10시 값(09:59 봉의 종가)] 잠근 기간 · 233740")
    rm, hm = rule(a, b, src="min")
    P("1분봉", rm)
    C.write(ID + "_lock_min", rm)
    rh, hh = rule(a, b)
    MH, MM = {r[0]: r for r in rh}, {r[0]: r for r in rm}
    print("  1시간봉 대 1분봉: cand 최대 차 %.4f%%p" % max(abs(MH[d][2] - MM[d][2]) for d in MH))
    VH, VM = {h["d"]: h for h in hh}, {h["d"]: h for h in hm}
    for d in sorted(set(VH) | set(VM)):
        x, y = VH.get(d), VM.get(d)
        print("   %s 1시간봉 %s · 1분봉 %s" % (d, "%.1f" % x["raw"] if x else "없음", "%.1f" % y["raw"] if y else "없음"))


if __name__ == "__main__":
    m = sys.argv[1] if len(sys.argv) > 1 else "find"
    {"find": find, "lock": lock, "extra": extra}[m]()
