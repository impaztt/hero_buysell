"""팀 9 셋째 바퀴 · legs 반박 (나): 통과 선 3 · 4 · 5 · 6을 반박자의 계산으로 다시 잰다. 주문 없음 · 읽기만.
값을 골라 '되게' 만들지 않는다. 흔든 것은 전부 찍는다(못박은 값은 x9b = P만 · 10:00 · 0폭 · 전부, pg10 = PG · 10:00 · 전부).

  3 비용 두 배(수수료 · 9시 1분 비용 · 호가 모두)와 1.5배 · 3배
  5 흔들기: 시각(09:30 ~ 12:00, 1분봉 · 1시간봉) · 기준(−0.5 ~ +0.5폭) · 절반 · 다리의 경계(a ± 0.01 · g ± 0.1, 산 날은 그대로 두고 파는 쪽의 가름만)
  4 좋았던 날 빼기는 공통 채점기로(여기서는 날마다 값을 파일로 남긴다)
  6 다른 종목(쌍둥이 233160 · 229200 70% · 122630 · 091160 70% · 069500 70%), 찾는 기간 · 상반기 · 하반기. 옛 기간은 장중 자료가 없다

  python3 -m sim.t9.r3_legs_refute_lines
"""
from sim.t9 import r3_legs_refute_core as C

CANDS = {"x9b": dict(legs=("P",), thr=0.0), "pg10": dict(legs=("PG",), thr=None)}
FRAC = {"233740": 1.0, "229200": 0.7, "233160": 1.0, "122630": 1.0, "091160": 0.7, "069500": 0.7}


def bought(code="233740", a=C.LOCK[0], b=C.LOCK[1], cost=1.0):
    return [g for g in C.days(code, FRAC[code], a, b, cost) if g["go"]]


def run(cid, code="233740", a=C.LOCK[0], b=C.LOCK[1], cost=1.0, **kw):
    p = dict(CANDS[cid])
    p.update(kw)
    return C.rule_rows(bought(code, a, b, cost), code=code, cost=cost, **p)[0]


def exit_flag(cid, da=0.0, dg=0.0):
    """산 날은 그대로 두고, 파는 쪽이 다리를 가르는 경계만 옮긴다(a + da · g + dg)."""
    pup, ag = C.judge_vals()

    def f(g):
        P, Y = pup[g["d"]], ag[g["d"][:4]]
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        p, q = P["pup2"] >= Y["a"] + da, gz >= Y["g"] + dg
        return (p and not q) if cid == "x9b" else (p and q)
    return f


def line3():
    print("== 3 비용 배수(수수료 · 9시 1분 비용 · 호가 반 칸 · 팔 때 한 칸 모두) — 잠근 기간 233740")
    for cid in CANDS:
        for x in (1.0, 1.5, 2.0, 3.0):
            rows = run(cid, cost=x)
            print("  %-4s ×%.1f  %s" % (cid, x, C.brief(rows)))
            if x == 2.0:
                C.write("legs_refute_%s_lock_cost2" % cid, rows)
        print("  %-4s ×2.0 찾는 기간  %s" % (cid, C.brief(run(cid, a=C.FIND[0], b=C.FIND[1], cost=2.0))))


def line5():
    print("== 5 흔들기 — 잠근 기간 233740 (상 = 상반기 · 하 = 하반기의 차이 합과 바뀐 날)")
    for cid in CANDS:
        print(" [%s]" % cid)
        print("  %-30s %s" % ("못박은 값", C.brief(run(cid))))
        for T in ("0930", "0945", "1000", "1015", "1030", "1100", "1130", "1200", "1300", "1400"):
            print("  %-30s %s" % ("시각 %s:%s (1분봉)" % (T[:2], T[2:]), C.brief(run(cid, T=T, src="min"))))
        for T in ("1100", "1200", "1300"):
            print("  %-30s %s" % ("시각 %s:00 (1시간봉)" % T[:2], C.brief(run(cid, T=T))))
        if cid == "x9b":
            for thr in (-0.5, -0.25, -0.1, 0.1, 0.25, 0.5):
                print("  %-30s %s" % ("기준 %+.2f폭" % thr, C.brief(run(cid, thr=thr))))
            print("  %-30s %s" % ("조건 없이(P 날 모두)", C.brief(run(cid, thr=None))))
        else:
            for thr in (0.0, ):
                print("  %-30s %s" % ("10시에 이익일 때만", C.brief(run(cid, thr=thr))))
        print("  %-30s %s" % ("절반만", C.brief(run(cid, part=0.5))))
        for nm, da, dg in (("경계 g − 0.1", 0, -0.1), ("경계 g + 0.1", 0, 0.1), ("경계 a − 0.01", -0.01, 0), ("경계 a + 0.01", 0.01, 0), ("경계 a + 0.02", 0.02, 0)):
            rows = C.rule_rows(bought(), flag=exit_flag(cid, da, dg), thr=CANDS[cid]["thr"])[0]
            print("  %-30s %s" % (nm, C.brief(rows)))
        # 수능일(10시 개장)의 '10시 값이 없는 날'을 '연 뒤 한 시간'으로 읽으면
        G = bought()
        late = [g for g in G if C.value_at("233740", g) is None]
        for g in late:
            B = C.hour_raw("233740").get(g["d"], {})
            if B:
                first = min(B)
                v = (B[first][3], B[first][3], 1.0)
                on = (g["leg"] == "P" and v[0] >= g["px"]) if cid == "x9b" else g["leg"] == "PG"
                print("  10시 봉이 없는 산 날 %s(다리 %s, 첫 봉 %s): 연 뒤 한 시간 값 %.0f · 산 값 %.1f → 이 규칙이 걸렸다면 %+.3f(종가 매도 %+.3f)%s" % (
                    g["d"], g["leg"], first, v[0], g["px"], C.sell_at(g, v), g["base"], "" if on else " — 걸리지 않는 날"))


def line6():
    print("== 6 다른 종목(판정은 같고 산 값 · 넣는 돈 · 10시 값은 그 종목 것) — 찾는 기간 / 상반기 / 하반기의 차이 합(바뀐 날)")
    for cid in CANDS:
        print(" [%s]" % cid)
        for code in ("233740", "233160", "229200", "122630", "091160", "069500"):
            f = run(cid, code, *C.FIND)
            l = run(cid, code)
            l2 = run(cid, code, cost=2.0)
            if code != "233740":
                C.write("legs_refute_%s_lock_%s" % (cid, code), l)
            print("  %s(%3d%%) 찾는 %+6.2f(%2d, t %+.2f) · 잠근 %+6.2f(%2d, t %+.2f) = 상 %+6.2f(%2d) + 하 %+6.2f(%2d) · 비용 두 배 잠근 %+6.2f(하 %+.2f) · 폭 %+.2f → %+.2f · 가장 나쁜 날 %+.2f → %+.2f" % (
                code, FRAC[code] * 100, C.dsum(f), C.nch(f), C.tstat([y - x for _, x, y in f]), C.dsum(l), C.nch(l), C.tstat([y - x for _, x, y in l]),
                C.dsum(l, *C.H1), C.nch(l, *C.H1), C.dsum(l, *C.H2), C.nch(l, *C.H2), C.dsum(l2), C.dsum(l2, *C.H2),
                C.mdd([r[1] for r in l]), C.mdd([r[2] for r in l]), min(r[1] for r in l), min(r[2] for r in l)))
    print("  옛 기간: 1시간봉은 2023-12-21부터, 1분봉은 2025-12-01부터다. 2019 ~ 2021년과 지수 대용(일봉)으로는 '10시의 값'을 알 수 없어 재지 못한다.")
    G0 = [g for g in C.days("233740", 1.0, "20231221", "20231231") if g["go"]]
    print("  (찾는 기간 앞의 1시간봉 2023-12-21 ~ 12-31: 산 날 %d일 %s)" % (len(G0), [(g["d"], g["leg"]) for g in G0]))


def files():
    for cid in CANDS:
        lk = run(cid)
        fd = run(cid, a=C.FIND[0], b=C.FIND[1])
        C.write("legs_refute_%s_lock" % cid, lk)
        C.write("legs_refute_%s_all" % cid, fd + lk)


if __name__ == "__main__":
    files()
    line3()
    line5()
    line6()
