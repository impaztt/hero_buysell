"""팀 9 셋째 바퀴 · legs 반박 (다) · (라) · (마): 우연 비교, 깃발 밀기, 쉬는 날에 같은 처리, 까닭의 반증 시험, 숨은 가정. 주문 없음 · 읽기만.

(다) 우연 비교(잠근 기간 233740, 2,000번, 씨앗 고정):
   x9b  A1 산 날 가운데 아무 34일을 'P'로 부르고 같은 규칙(10시에 이익이면 판다)
        A2 P 날(10시 봉이 있는 33일) 가운데 아무 18일을 10시에 판다 — '10시에 이익'이라는 조건이 하는 일
        A3 산 날 가운데 아무 18일을 10시에 판다
   pg10 B1 산 날 가운데 아무 15일을 10시에 판다      B2 P가 아닌 날(PG + G 26일) 가운데 아무 15일
   깃발 밀기: 오늘의 다리 대신 전날 · 이틀 전의 판단 값으로 매긴 다리 / 앞의 산 날의 다리
   쉬는 날에 같은 처리: 쉬는 날을 '샀다면'(같은 산 값 · 넣는 돈)으로 놓고 같은 규칙
(라) 까닭이 틀렸다면 보였을 것(돌리기 전에 정한 것):
   x9b  까닭 = 'P 다리 날의 아침 이익은 10시 뒤 되돌린다(따라 산 사람이 잃는다)'. 이것이 P 다리의 일이 아니라 2026년 장중 흐름일 뿐이라면
        쉬는 날 가운데 10시에 이익이던 날도 10시 → 종가가 P 날만큼(또는 더) 내렸을 것이다.  → P · 이익 대 쉬는 날 · 이익의 10시 → 종가를 견준다.
   pg10 까닭 = 'PG 날은 좋은 소식이 10시까지 다 실리고 되돌린다'. 맞다면 간격이 클수록(실린 것이 많을수록) 10시 뒤 더 내려야 한다.
        → PG 날 안에서 간격 ÷ 폭과 10시 → 종가의 순위 상관이 마이너스인가, PG의 10시 → 종가가 다른 산 날 · 쉬는 날보다 낮은가.
(마) 숨은 가정: 실제로 산 값(1분봉 09:01 봉의 시가 + 반 칸)으로 바꾸면, 10시 뒤에 실제로 팔리는 값(10:00 봉의 시가 · 종가 · 저가, 10:00 ~ 10:02의 저가)

  python3 -m sim.t9.r3_legs_refute_chance
"""
import random
import statistics as st

from sim.t9 import r3_legs_refute_core as C

N = 2000
CODE = "233740"


def lock_days():
    A = C.days(CODE, 1.0, *C.LOCK)
    return A, [g for g in A if g["go"]], [g for g in A if g["leg"] == ""]


def d10(g, thr=0.0, T="1000", src="hour"):
    """그 날을 10시에 팔았을 때의 차이(계좌 대비 %p)와 '조건에 맞는가'. 10시 봉이 없으면 None."""
    v = C.value_at(CODE, g, T, src)
    if not v:
        return None
    return C.sell_at(g, v) - g["base"], (thr is None or v[0] >= g["px"] * (1 + thr * g["v5"] / 100))


def pct(xs, v):
    """분포 xs에서 v보다 작거나 같은 비율(%)."""
    return 100.0 * sum(x <= v for x in xs) / len(xs)


def desc(xs):
    s = sorted(xs)
    q = lambda p: s[min(len(s) - 1, int(p * len(s)))]
    return "평균 %+.2f · 가운데 %+.2f · 5%% %+.2f · 95%% %+.2f" % (sum(s) / len(s), q(0.5), q(0.05), q(0.95))


def chance():
    A, G, R = lock_days()
    X = {g["d"]: d10(g) for g in G}
    has = [g for g in G if X[g["d"]] is not None]
    rnd = random.Random(20261225)
    print("== (다) 우연 비교 — 잠근 기간 233740 · 산 날 %d일(10시 봉이 있는 날 %d일) · %d번" % (len(G), len(has), N))
    # 실제 값
    P = [g for g in has if g["leg"] == "P"]
    PG = [g for g in has if g["leg"] == "PG"]
    act_x9b = sum(X[g["d"]][0] for g in P if X[g["d"]][1])
    act_pg = sum(X[g["d"]][0] for g in PG)
    nP_all = sum(g["leg"] == "P" for g in G)
    nhit = sum(1 for g in P if X[g["d"]][1])
    print("  실제: x9b %+.2f%%p(P %d일 가운데 10시에 이익 %d일) · pg10 %+.2f%%p(PG %d일)" % (act_x9b, len(P), nhit, act_pg, len(PG)))
    for nm, lo, hi in (("전체", "0", "9"), ("상반기", *C.H1), ("하반기", *C.H2)):
        Gs = [g for g in has if lo <= g["d"] <= hi]
        Ps = [g for g in Gs if g["leg"] == "P"]
        PGs = [g for g in Gs if g["leg"] == "PG"]
        ax = sum(X[g["d"]][0] for g in Ps if X[g["d"]][1])
        ap = sum(X[g["d"]][0] for g in PGs)
        k = sum(1 for g in Ps if X[g["d"]][1])
        a1 = [sum(X[g["d"]][0] for g in rnd.sample(Gs, len(Ps)) if X[g["d"]][1]) for _ in range(N)]
        a2 = [sum(X[g["d"]][0] for g in rnd.sample(Ps, k)) for _ in range(N)]
        a3 = [sum(X[g["d"]][0] for g in rnd.sample(Gs, k)) for _ in range(N)]
        b1 = [sum(X[g["d"]][0] for g in rnd.sample(Gs, len(PGs))) for _ in range(N)]
        nonP = [g for g in Gs if g["leg"] != "P"]
        b2 = [sum(X[g["d"]][0] for g in rnd.sample(nonP, len(PGs))) for _ in range(N)]
        print(" [%s] 산 날 %d · P %d(이익 %d) · PG %d" % (nm, len(Gs), len(Ps), k, len(PGs)))
        print("   x9b 실제 %+.2f | A1 아무 %d일을 P로 부르고 같은 규칙: %s → 실제는 아래에서 %.0f%% 자리(우연이 실제 이상인 비율 %.0f%%)" % (ax, len(Ps), desc(a1), pct(a1, ax), 100 - pct(a1, ax - 1e-9)))
        print("   x9b 실제 %+.2f | A2 P 날 가운데 아무 %d일을 10시에: %s → 아래에서 %.0f%% 자리(우연이 실제 이상 %.0f%%)" % (ax, k, desc(a2), pct(a2, ax), 100 - pct(a2, ax - 1e-9)))
        print("   x9b 실제 %+.2f | A3 산 날 가운데 아무 %d일을 10시에: %s → 아래에서 %.0f%% 자리(우연이 실제 이상 %.0f%%)" % (ax, k, desc(a3), pct(a3, ax), 100 - pct(a3, ax - 1e-9)))
        print("   pg10 실제 %+.2f | B1 산 날 가운데 아무 %d일을 10시에: %s → 아래에서 %.0f%% 자리(우연이 실제 이하 %.0f%%)" % (ap, len(PGs), desc(b1), pct(b1, ap), pct(b1, ap)))
        if len(nonP) >= len(PGs):
            print("   pg10 실제 %+.2f | B2 P가 아닌 산 날 %d일 가운데 아무 %d일: %s → 아래에서 %.0f%% 자리" % (ap, len(nonP), len(PGs), desc(b2), pct(b2, ap)))
    # 산 날을 모두 10시에 팔면(기준점)
    allx = [X[g["d"]][0] for g in has]
    print("  기준점: 산 날 %d일을 모두 10시에 팔면 %+.2f%%p(하루 평균 %+.3f, t %+.2f) · 10시에 이익인 산 날만(%d일) %+.2f%%p" % (
        len(has), sum(allx), sum(allx) / len(allx), C.tstat(allx), sum(1 for g in has if X[g["d"]][1]), sum(X[g["d"]][0] for g in has if X[g["d"]][1])))


def shift():
    A, G, R = lock_days()
    print("== (다) 깃발 밀기 — 산 날은 그대로, 다리만 다른 날의 판단 값으로 매긴다(잠근 기간 233740)")
    seq = [g["leg"] for g in G]
    for cid, legs, thr in (("x9b", ("P",), 0.0), ("pg10", ("PG",), None)):
        print(" [%s] 실제 깃발                      %s" % (cid, C.brief(C.rule_rows(G, legs=legs, thr=thr)[0])))
        for nm, key in (("전날의 판단 값으로 매긴 다리", "prev"), ("이틀 전의 판단 값으로 매긴 다리", "prev2")):
            f = lambda g, key=key: C.leg(g["d"], shift_vals=g[key]) in legs
            n = sum(1 for g in G if f(g))
            print(" [%s] %-24s(%2d일) %s" % (cid, nm, n, C.brief(C.rule_rows(G, flag=f, thr=thr)[0])))
        for k in (1, 2):
            m = {g["d"]: (seq[i - k] if i >= k else None) for i, g in enumerate(G)}
            f = lambda g, m=m: m[g["d"]] in legs
            print(" [%s] %d번 앞의 산 날의 다리        (%2d일) %s" % (cid, k, sum(1 for g in G if f(g)), C.brief(C.rule_rows(G, flag=f, thr=thr)[0])))
        m = {g["d"]: (seq[i + 1] if i + 1 < len(G) else None) for i, g in enumerate(G)}
        f = lambda g, m=m: m[g["d"]] in legs
        print(" [%s] 다음 산 날의 다리(있을 수 없는 깃발)(%2d일) %s" % (cid, sum(1 for g in G if f(g)), C.brief(C.rule_rows(G, flag=f, thr=thr)[0])))


def rest():
    print("== (다) 쉬는 날에 같은 처리 — 쉬는 날을 '샀다면'(같은 산 값 · 넣는 돈 · 비용)으로 놓고")
    for nm, a, b in (("잠근 2026", *C.LOCK), ("  상반기", C.H1[0], C.H1[1]), ("  하반기", C.H2[0], "20261224"), ("찾는 2024 ~ 2025", *C.FIND)):
        A = C.days(CODE, 1.0, a, b)
        for lab, S in (("쉬는 날", [g for g in A if g["leg"] == ""]), ("P 날", [g for g in A if g["leg"] == "P"]), ("PG 날", [g for g in A if g["leg"] == "PG"]), ("G 날", [g for g in A if g["leg"] == "G"])):
            xs = [(g, d10(g)) for g in S]
            xs = [(g, x) for g, x in xs if x is not None]
            if not xs:
                continue
            hit = [x[0] for g, x in xs if x[1]]
            allv = [x[0] for g, x in xs]
            print("  %-16s %-5s %3d일 | 10시에 이익이면 판다: 걸린 %3d일 · 합 %+7.2f%%p · 걸린 날 평균 %+.3f(t %+.2f, 이김 %d) | 조건 없이 10시에: 합 %+7.2f%%p · 하루 평균 %+.3f(t %+.2f)" % (
                nm, lab, len(xs), len(hit), sum(hit), sum(hit) / len(hit) if hit else 0.0, C.tstat(hit), sum(x > 0 for x in hit), sum(allv), sum(allv) / len(allv), C.tstat(allv)))


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return 0.0
    se = (st.variance(a) / len(a) + st.variance(b) / len(b)) ** 0.5
    return (st.mean(a) - st.mean(b)) / se if se > 0 else 0.0


def spearman(xs, ys):
    def rank(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for k, i in enumerate(o):
            r[i] = k + 1.0
        return r
    rx, ry = rank(xs), rank(ys)
    mx, my = st.mean(rx), st.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else 0.0


def why():
    print("== (라) 까닭이 틀렸다면 보였을 것 — 10시 → 종가(넣은 돈 대비 %, 비용 없이, 233740)")
    pup, ag = C.judge_vals()
    for nm, a, b in (("잠근 2026", *C.LOCK), ("  상반기", C.H1[0], C.H1[1]), ("  하반기", C.H2[0], "20261224"), ("찾는 2024 ~ 2025", *C.FIND)):
        A = C.days(CODE, 1.0, a, b)
        T = []
        for g in A:
            v = C.value_at(CODE, g)
            if v:
                T.append((g, (g["c"] / v[0] - 1) * 100, v[0] >= g["px"], (v[0] / g["px"] - 1) * 100 / g["v5"]))
        sel = lambda leg, prof=None: [t[1] for t in T if t[0]["leg"] == leg and (prof is None or t[2] == prof)]
        ms = lambda xs: "%3d일 %+.3f%%(t %+.2f)" % (len(xs), st.mean(xs) if xs else 0.0, C.tstat(xs))
        pp, rp, ra, pg, pa, ga = sel("P", True), sel("", True), sel(""), sel("PG"), sel("P"), sel("G")
        print("  [%s]" % nm.strip())
        print("    x9b: P · 10시에 이익 %s | 쉬는 날 · 10시에 이익 %s | 쉬는 날 모두 %s | P 모두 %s → P · 이익 − 쉬는 날 · 이익 = %+.3f%%p(웰치 t %+.2f)" % (
            ms(pp), ms(rp), ms(ra), ms(pa), (st.mean(pp) if pp else 0) - (st.mean(rp) if rp else 0), welch(pp, rp)))
        Pd = [t for t in T if t[0]["leg"] == "P" and t[2]]
        if len(Pd) >= 6:
            Pd.sort(key=lambda t: t[3])
            h = len(Pd) // 2
            print("    x9b 크기: 10시의 이익(÷ 폭)이 작은 절반 %s · 큰 절반 %s · 순위 상관(10시 이익 크기, 10시 → 종가) %+.2f" % (
                ms([t[1] for t in Pd[:h]]), ms([t[1] for t in Pd[h:]]), spearman([t[3] for t in Pd], [t[1] for t in Pd])))
        PGd = [t for t in T if t[0]["leg"] == "PG"]
        if len(PGd) >= 4:
            gz = [pup[t[0]["d"]]["gap"] / pup[t[0]["d"]]["vol5"] for t in PGd]
            print("    pg10: PG %s | G %s | P %s | 쉬는 날 %s → PG − 쉬는 날 = %+.3f%%p(웰치 t %+.2f) · PG − 다른 산 날 = %+.3f%%p(t %+.2f) · 순위 상관(간격 ÷ 폭, 10시 → 종가) %+.2f" % (
                ms(pg), ms(ga), ms(pa), ms(ra), st.mean(pg) - st.mean(ra), welch(pg, ra), st.mean(pg) - st.mean(pa + ga), welch(pg, pa + ga),
                spearman(gz, [t[1] for t in PGd])))


def hidden():
    print("== (마) 숨은 가정 — 잠근 기간 233740")
    A, G, R = lock_days()
    M = C.min_raw(CODE)
    # 1 실제로 산 값: 09:01 봉의 시가(없으면 그 뒤 첫 봉) + 반 칸
    rows = {"x9b": [], "pg10": []}
    dpx = []
    for g in G:
        B = M.get(g["d"])
        g2 = dict(g)
        if B:
            first = min(B)
            t0 = "%02d%02d" % divmod(int(first[:2]) * 60 + int(first[2:]) + 1, 60)
            ks = sorted(t for t in B if t >= t0)
            if ks:
                o1 = B[ks[0]][0]
                g2["px"] = o1 + 0.5 * C.tick(o1)
                g2["raw"] = C.pnl(g2["px"], g["c"], g["fee"])
                g2["base"] = g["w"] * g2["raw"]
                dpx.append((g2["px"] / g["px"] - 1) * 100)
        for cid, legs, thr in (("x9b", ("P",), 0.0), ("pg10", ("PG",), None)):
            r, _ = C.rule_rows([g2], legs=legs, thr=thr)
            rows[cid].append(r[0])
    print("  실제로 산 값(1분봉 09:01 봉의 시가 + 반 칸)으로 바꾸면: 모델 값보다 평균 %+.3f%%(가장 비싼 날 %+.2f · 가장 싼 날 %+.2f)" % (st.mean(dpx), max(dpx), min(dpx)))
    for cid in rows:
        print("   %-4s %s" % (cid, C.brief(rows[cid])))
        C.write("legs_refute_%s_lock_realpx" % cid, rows[cid])
    # 2 10시 뒤에 실제로 팔리는 값
    print("  10시 뒤에 팔리는 값(판정은 09:59 봉의 종가로 그대로, 판 값만 바꾼다):")
    for cid, legs, thr in (("x9b", ("P",), 0.0), ("pg10", ("PG",), None)):
        for nm, fn in (("09:59 종가 − 한 칸(못박은 것)", None),
                       ("10:00 봉의 시가 − 한 칸", lambda B: B["1000"][0] - C.tick(B["1000"][0])),
                       ("10:00 봉의 종가 − 한 칸", lambda B: B["1000"][3] - C.tick(B["1000"][3])),
                       ("10:00 봉의 저가", lambda B: B["1000"][2]),
                       ("10:00 ~ 10:02의 저가", lambda B: min(B[t][2] for t in ("1000", "1001", "1002") if t in B)),
                       ("10:00 ~ 10:04의 평균(시 · 종) − 한 칸", lambda B: st.mean([(B[t][0] + B[t][3]) / 2 for t in ("1000", "1001", "1002", "1003", "1004") if t in B]) - 5)):
            out = []
            for g in G:
                cand = g["base"]
                if g["leg"] in legs:
                    v = C.value_at(CODE, g)
                    if v and (thr is None or v[0] >= g["px"]):
                        B = M.get(g["d"], {})
                        if fn is None or "1000" not in B:
                            cand = C.sell_at(g, v)
                        else:
                            cand = g["w"] * C.pnl(g["px"], fn(B) * v[2], g["fee"])
                out.append((g["d"], g["base"], cand))
            print("   %-4s %-34s %s" % (cid, nm, C.brief(out)))
    # 3 판정을 10:00 봉의 시가(10시 정각 뒤의 첫 값)로, 판 값은 그 봉의 종가 − 한 칸
    out = []
    for g in G:
        cand = g["base"]
        B = M.get(g["d"], {})
        if g["leg"] == "P" and "1000" in B and "0900" in B and B["1000"][0] >= g["px"]:
            s = B["1000"][3] - C.tick(B["1000"][3])
            cand = g["w"] * C.pnl(g["px"], s, g["fee"])
        out.append((g["d"], g["base"], cand))
    print("   x9b  판정 10:00 봉의 시가 ≥ 산 값, 판 값 그 봉의 종가 − 한 칸   %s" % C.brief(out))


if __name__ == "__main__":
    chance()
    shift()
    rest()
    why()
    hidden()
