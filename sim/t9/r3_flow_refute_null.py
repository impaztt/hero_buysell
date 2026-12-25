"""팀 9 셋째 바퀴 · flow 묶음 반박자 — (다) 우연 비교 · 깃발 밀기 · 쉬는 날, (라) 까닭이 틀렸다면 보였을 것, (마) 지킬 수 있는가, 선 6의 지수 대용 · 밤 B를 더한 구성.
주문 없음 · 읽기만 · 키움을 부르지 않음. 값을 고르려는 것이 아니다. 전부 찍는다.

  python3 -m sim.t9.r3_flow_refute_null [--t5json 시험대가 낸 t5_final(nb_frac 0.5)의 날마다 값]
"""
import argparse
import bisect
import datetime as dt
import itertools
import json
import os
import random
import statistics as st

from sim import uscal
from sim.t9 import r3_flow_refute_lib as L

A, B = L.LOCK_A, L.LOCK_B
FA, FB = L.FIND_A, L.FIND_B


def flag_of(F, n=60, lag=1, wk=0.5, thr=-0.5, spot=("KOSDAQ", "foreign"), fut=("FUT", "foreign"), sign=1.0):
    def f(d):
        z = F.fz(d, n=n, lag=lag, wk=wk, spot=spot, fut=fut)
        return z is not None and sign * z < thr
    return f


def bins(R, flag):
    """산 날을 깃발로 갈라 → (칸 A의 넣은 돈 대비 목록, 그 밖)"""
    a = [r["ret"] for r in R if r["go"] and flag(r["d"])]
    o = [r["ret"] for r in R if r["go"] and not flag(r["d"])]
    return a, o


def bline(tag, R, flag, mult=0.5):
    T = L.apply(R, flag, mult)
    s = L.summ(T)
    a, o = bins(R, flag)
    dm, tw = L.welch(a, o)
    return "  %-34s 줄인 날 %3d · 합 차이 %+6.2f%%p · 폭 %6.2f → %6.2f · 칸 A 넣은 돈 대비 %+.2f%% 대 그 밖 %+.2f%% (차 %+.2f%%p, 웰치 t %+.2f)" % (
        tag, s["cut"], s["diff"], s["mdd_b"], s["mdd_c"], st.mean(a) if a else 0.0, st.mean(o) if o else 0.0, dm, tw), T, s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--t5json")
    g = ap.parse_args()
    F = L.Flow(B)
    D = L.Day("233740", 1.0, B)
    R = D.rows(A, B, all_days=True)          # 잠근 기간(쉬는 날의 '샀다면'도 채움)
    RF = D.rows(FA, FB, all_days=True)       # 찾는 기간
    f0 = flag_of(F)
    T0 = L.apply(R, f0)
    S0 = L.summ(T0)
    buys = [i for i, r in enumerate(R) if r["go"]]
    nA = S0["cut"]
    print("본 시험: " + L.line("flow", S0))

    # ------------------------------------------------------------ (다-1)
    print("[다-1] 산 날 %d일 가운데 아무 %d일을 절반으로(2,000번, 씨 20261225) — 후보가 그 분포의 어디인가" % (len(buys), nA))
    rnd = random.Random(20261225)
    base = [r["base"] for r in R]
    sums, mdds, sds, tws = [], [], [], []
    for _ in range(2000):
        pk = set(rnd.sample(buys, nA))
        c = [x * (0.5 if i in pk else 1.0) for i, x in enumerate(base)]
        sums.append(sum(c) - sum(base)); mdds.append(L.mdd(c)); sds.append(st.pstdev(c))
        a = [R[i]["ret"] for i in pk]; o = [R[i]["ret"] for i in buys if i not in pk]
        tws.append(L.welch(a, o)[1])
    sums.sort(); mdds.sort(); sds.sort(); tws.sort()
    q = lambda xs, p: xs[min(len(xs) - 1, int(p * len(xs)))]
    a0, o0 = bins(R, f0)
    tw0 = L.welch(a0, o0)[1]
    print("  합 차이: 후보 %+.2f — 아무 날 가운데 %+.2f(5%% %+.2f ~ 95%% %+.2f) · 후보 이상인 비율 %.1f%%" % (S0["diff"], q(sums, .5), q(sums, .05), q(sums, .95), 100 * sum(x >= S0["diff"] - 1e-9 for x in sums) / 2000))
    print("  폭: 후보 %.2f — 아무 날 가운데 %.2f(5%% %.2f ~ 95%% %.2f) · 후보만큼 얕거나 더 얕은 비율 %.1f%%" % (S0["mdd_c"], q(mdds, .5), q(mdds, .05), q(mdds, .95), 100 * sum(x >= S0["mdd_c"] - 1e-9 for x in mdds) / 2000))
    print("  하루 표준편차: 후보 %.3f — 아무 날 가운데 %.3f · 후보 이하인 비율 %.1f%%" % (S0["sd_c"], q(sds, .5), 100 * sum(x <= S0["sd_c"] + 1e-12 for x in sds) / 2000))
    print("  칸 A − 그 밖의 웰치 t: 후보 %+.2f — 아무 날이 이 이하인 비율 %.1f%% (넣은 돈 대비. 한쪽)" % (tw0, 100 * sum(x <= tw0 for x in tws) / 2000))
    print("  가장 나쁜 날: 아무 날 2,000번 가운데 줄어든 것 %.1f%%(가장 나쁜 날 하루가 뽑힐 확률 %d/%d) — 후보는 그대로" % (100.0 * nA / len(buys), nA, len(buys)))

    # ------------------------------------------------------------ (다-2)
    print("[다-2] 깃발을 밀기 — 전날(얼린 값) 대신 이틀 전 · 사흘 전 … 의 수급으로 같은 규칙. 잠근 기간 / 찾는 기간")
    cut0 = {t[0] for t in T0 if t[3]}
    for lag in (0, 1, 2, 3, 4, 5, 10, 20):
        f = flag_of(F, lag=lag)
        s1, T1, _ = bline("잠근 · %s" % ("그날 값(아침에 모름)" if lag == 0 else "%d거래일 앞" % lag), R, f)
        s2, _, _ = bline("찾는 · 같은 깃발", RF, f)
        print(s1 + " · 얼린 16일과 겹침 %d" % len(cut0 & {t[0] for t in T1 if t[3]}))
        print(s2)

    print("[다-3] fz의 줄을 통째로 k거래일 밀어 붙이기(k = 2 ~ 250, 줄의 이어짐은 그대로 둔 우연 비교) — 잠근 기간")
    dfs, tks, mds = [], [], []
    for k in range(2, 251):
        f = flag_of(F, lag=k)
        T = L.apply(R, f)
        s = L.summ(T)
        a, o = bins(R, f)
        dfs.append(s["diff"]); mds.append(s["mdd_c"]); tks.append(L.welch(a, o)[1] if len(a) > 1 else 0.0)
    print("  합 차이: 후보 %+.2f — 민 것 249가지의 가운데 %+.2f · 후보 이상 %.1f%% | 폭: 후보 %.2f — 가운데 %.2f · 후보만큼 얕거나 더 얕음 %.1f%% | 웰치 t: 후보 %+.2f — 이 이하 %.1f%%"
          % (S0["diff"], st.median(dfs), 100 * sum(x >= S0["diff"] for x in dfs) / len(dfs), S0["mdd_c"], st.median(mds), 100 * sum(x >= S0["mdd_c"] - 1e-9 for x in mds) / len(mds), tw0, 100 * sum(x <= tw0 for x in tks) / len(tks)))

    # ------------------------------------------------------------ (다-4)
    print("[다-4] 쉬는 날에 같은 처리 — '샀다면'(같은 값 · 같은 넣는 돈)의 계좌 대비 %")
    for nm, RR in (("찾는 기간", RF), ("잠근 기간", R)):
        rest = [r for r in RR if not r["go"] and r["judged"] and r["w"] > 0]
        ra = [r for r in rest if f0(r["d"])]
        ro = [r for r in rest if not f0(r["d"])]
        dm, tw = L.welch([r["ret"] for r in ra], [r["ret"] for r in ro])
        allb = [r["would"] for r in RR]
        allc = [r["would"] * (0.5 if (r["w"] > 0 and f0(r["d"])) else 1.0) for r in RR]
        print("  %s: 쉬는 날 %d일 가운데 칸 A %d일 넣은 돈 대비 평균 %+.3f%% · 그 밖 %d일 %+.3f%% (차 %+.3f%%p, 웰치 t %+.2f)" % (nm, len(rest), len(ra), st.mean(r["ret"] for r in ra), len(ro), st.mean(r["ret"] for r in ro), dm, tw))
        print("      모든 날을 산다고 치고 칸 A만 절반: 합 %+.2f → %+.2f (차이 %+.2f%%p) · 폭 %.2f → %.2f | 쉬는 날만: 칸 A의 계좌 대비 합 %+.2f(절반이면 차이 %+.2f)"
              % (sum(allb), sum(allc), sum(allc) - sum(allb), L.mdd(allb), L.mdd(allc), sum(r["would"] for r in ra), -0.5 * sum(r["would"] for r in ra)))

    # ------------------------------------------------------------ (라)
    print("[라-1] 양에 따라 달라지는가(산 날, 넣은 돈 대비 평균) — 까닭이 '외국인이 많이 팔수록 다음 날 산 것이 덜 맞는다'면 칸이 내려갈수록 나빠야 한다")
    edges = [(-9, -1.0), (-1.0, -0.5), (-0.5, 0.0), (0.0, 0.5), (0.5, 9)]
    for nm, RR in (("찾는 기간", RF), ("잠근 기간", R)):
        out = []
        for lo, hi in edges:
            xs = [r["ret"] for r in RR if r["go"] and F.fz(r["d"]) is not None and lo <= F.fz(r["d"]) < hi]
            out.append("%s ~ %s: %d일 %+.2f%%(이긴 날 %d)" % ("−∞" if lo < -5 else "%+.1f" % lo, "+∞" if hi > 5 else "%+.1f" % hi, len(xs), st.mean(xs) if xs else 0.0, sum(x > 0 for x in xs)))
        print("  %s: " % nm + " | ".join(out))
    print("[라-2] 다리마다(P = 오를 가능성, G · PG = 크게 오른 시작) — 산 날, 넣은 돈 대비")
    for nm, RR in (("찾는 기간", RF), ("잠근 기간", R)):
        out = []
        for legs in (("P",), ("G", "PG")):
            a = [r["ret"] for r in RR if r["go"] and r["leg"] in legs and f0(r["d"])]
            o = [r["ret"] for r in RR if r["go"] and r["leg"] in legs and not f0(r["d"])]
            ab = sum(r["base"] for r in RR if r["go"] and r["leg"] in legs and f0(r["d"]))
            dm, tw = L.welch(a, o)
            out.append("%s: 칸 A %d일 %+.2f%% 대 그 밖 %d일 %+.2f%% (웰치 t %+.2f) · 절반으로 한 차이 %+.2f%%p" % ("·".join(legs), len(a), st.mean(a) if a else 0.0, len(o), st.mean(o) if o else 0.0, tw, -0.5 * ab))
        print("  %s: " % nm + " | ".join(out))

    print("[라-3] 수급 없이 값만으로 만든 깃발 — 같은 일을 하면 수급이 더하는 것이 없다")
    KQ = L.bars("KOSDAQ", B, "long")
    kd = sorted(KQ)
    kret = {kd[i]: (KQ[kd[i]][3] / KQ[kd[i - 1]][3] - 1) * 100 for i in range(1, len(kd))}
    kk = sorted(kret)

    def pz(day, n=60):
        j = bisect.bisect_left(kk, day) - 1
        if j < n:
            return None
        sd = st.pstdev([kret[k] for k in kk[j - n + 1:j + 1]])
        return kret[kk[j]] / sd if sd > 0 else None
    for thr in (-0.5, -0.75, -1.0):
        fp = lambda d, thr=thr: pz(d) is not None and pz(d) < thr
        s1, T1, _ = bline("잠근 · 전날 코스닥 등락 z < %.2f" % thr, R, fp)
        s2, _, _ = bline("찾는 · 같은 깃발", RF, fp)
        print(s1 + " · 얼린 16일과 겹침 %d" % len(cut0 & {t[0] for t in T1 if t[3]}))
        print(s2)
    for nm, RR in (("찾는 기간", RF), ("잠근 기간", R)):
        X = [(r["ret"], F.fz(r["d"]), pz(r["d"])) for r in RR if r["go"] and F.fz(r["d"]) is not None and pz(r["d"]) is not None]
        y, x1, x2 = [x[0] for x in X], [x[1] for x in X], [x[2] for x in X]
        beta, tt = L.ols2(y, x1, x2)
        n = len(y)
        mx, my = st.mean(x1), st.mean(x2)
        cor = sum((a - mx) * (b - my) for a, b in zip(x1, x2)) / math_sqrt(sum((a - mx) ** 2 for a in x1) * sum((b - my) ** 2 for b in x2))
        print("  %s 산 날 %d일: 넣은 돈 대비 = %+.2f %+.2f × fz(t %+.2f) %+.2f × 전날 등락 z(t %+.2f) · fz와 전날 등락 z의 상관 %+.2f" % (nm, n, beta[0], beta[1], tt[1], beta[2], tt[2], cor))

    print("[라-4] 다른 투자자 · 다른 시장으로 같은 틀(경계 −0.5 · 창 60 · 전날 값 · 절반) — '외국인'이라서인가")
    alts = [("외국인: 코스닥 현물 + 선물(얼린 값)", dict()),
            ("기관: 코스닥 현물 + 선물", dict(spot=("KOSDAQ", "inst"), fut=("FUT", "inst"))),
            ("개인이 크게 산 다음 날(부호 뒤집음)", dict(spot=("KOSDAQ", "person"), fut=("FUT", "person"), sign=-1.0)),
            ("외국인: 코스피 현물 + 선물", dict(spot=("KOSPI", "foreign"))),
            ("외국인이 크게 산 다음 날(fz > +0.5)", dict(sign=-1.0))]
    for nm, kw in alts:
        f = flag_of(F, **kw)
        s1, T1, _ = bline("잠근 · " + nm, R, f)
        s2, _, _ = bline("찾는 · 같은 깃발", RF, f)
        print(s1 + " · 얼린 16일과 겹침 %d" % len(cut0 & {t[0] for t in T1 if t[3]}))
        print(s2)

    # ------------------------------------------------------------ (마)
    print("[마-1] 경계 근처의 산 날(|fz + 0.5| < 0.17 = 얼린 쪽이 적은 잠정값과 굳은 값의 차 크기) — 잠근 기간")
    near = [(r["d"], F.fz(r["d"]), r["base"], r["leg"]) for r in R if r["go"] and F.fz(r["d"]) is not None and abs(F.fz(r["d"]) + 0.5) < 0.17]
    for d, z, b, leg in near:
        print("    %s %-2s fz %+.3f base %+6.2f · 지금 %s → 뒤집히면 합 차이 %+.2f%%p" % (d, leg, z, b, "줄임" if z < -0.5 else "그대로", (0.5 * b) if z < -0.5 else (-0.5 * b)))
    outs = []
    for bits in itertools.product((0, 1), repeat=len(near)):
        outs.append(S0["diff"] + sum(((0.5 * b) if z < -0.5 else (-0.5 * b)) for (d, z, b, leg), on in zip(near, bits) if on))
    outs.sort()
    print("  경계 근처 %d일이 제멋대로 뒤집힌다면(2^%d가지): 합 차이 %+.2f ~ %+.2f, 가운데 %+.2f, 0보다 작은 조합 %.0f%%" % (len(near), len(near), outs[0], outs[-1], outs[len(outs) // 2], 100 * sum(x < 0 for x in outs) / len(outs)))

    print("[마-2] 긴 휴장 뒤의 산 날 — '전날' 수급이 달력으로 나흘 넘게 묵은 날(잠근 기간)")
    dd = D.d
    for r in R:
        if not r["go"]:
            continue
        i = dd.index(r["d"])
        gap = (dt.date(int(r["d"][:4]), int(r["d"][4:6]), int(r["d"][6:])) - dt.date(int(dd[i - 1][:4]), int(dd[i - 1][4:6]), int(dd[i - 1][6:]))).days
        if gap >= 4:
            z = F.fz(r["d"])
            print("    %s(앞 거래일 %s, %d일 앞) %-2s fz %+.3f base %+6.2f%s" % (r["d"], dd[i - 1], gap, r["leg"], z, r["base"], " · 줄임(차이 %+.2f)" % (-0.5 * r["base"]) if z < -0.5 else ""))

    print("[마-3] 잠정값과 굳은 값 — 남아 있는 것은 얼린 스크립트의 글에 적힌 한 줄뿐(선물 2026-12-23 −3,911 → −5,017억)")
    X, ks = F.series("FUT", "foreign")
    j = ks.index("20261223")
    sd = st.pstdev([X[k] for k in ks[j - 59:j + 1]])
    print("  그 줄의 창 60 표준편차 %.0f억 → 선물 z의 차 %.3f → fz의 차 %.3f(현물이 같았다면)" % (sd, 1106 / sd, 1106 / sd / 2))

    print("[마-4] 전날 값을 못 받은 아침(수집 실패) — 규칙대로면 '줄이지 않는다' = 기준과 같다. 이틀 전 값으로 대신하면 [다-2]의 '2거래일 앞' 줄")

    # ------------------------------------------------------------ 밤 B를 더한 구성
    print("[마-5] 실제로 쓰는 일반 추천(낮 + 밤 B 0.5)에 얹으면 — 밤 B는 내가 다시 짠 것(코스닥 지수 등락 ÷ 직전 5일 폭 < −0.8 · 앞날 VIX ≥ 20, 종가 + 호가 반 칸 + 0.05%에 사서 다음 날 시가)")
    spx = sorted(r["date"] for r in L.rd("long", "SPX.csv") if r["date"] <= B and float(r["o"] or 0) > 0)
    VX = uscal.align({r["date"]: float(r["c"]) for r in L.rd("long", "VIX.csv") if r["date"] <= B and r["c"]}, spx)
    vk = sorted(VX)
    night = {}          # 판 날 → 계좌 %
    night_buy = {}      # 산 날 → 계좌 %
    for i, d in enumerate(dd):
        if not (A <= d <= B) or i + 1 >= len(dd) or d not in KQ:
            continue
        j = kd.index(d)
        w5 = st.mean((KQ[z][1] - KQ[z][2]) / KQ[z][0] * 100 for z in kd[j - 5:j])
        kz = (KQ[d][3] / KQ[kd[j - 1]][3] - 1) * 100 / w5
        vj = bisect.bisect_left(vk, d) - 1
        if kz < -0.8 and VX[vk[vj]] >= 20:
            c, no = D.B[d][3], D.B[dd[i + 1]][0]
            nr = (no * (1 - L.FEE / 100) / (c * (1 + (0.5 * L.tick(c) / c * 100 + 0.05) / 100) * (1 + L.FEE / 100)) - 1) * 100
            rf, v5 = D.ref(d[:4]), D.v5[d]
            w = min(1.0, 0.5 * min(1.0, rf / v5))
            if dd[i + 1] <= B:
                night[dd[i + 1]] = night.get(dd[i + 1], 0.0) + w * nr
            night_buy[d] = w * nr
    for nm, N in (("판 날에 적음", night), ("산 날에 적음", night_buy)):
        b = [t[1] + N.get(t[0], 0.0) for t in T0]
        c = [t[2] + N.get(t[0], 0.0) for t in T0]
        print("  %s: 밤 %d번 합 %+.2f · 낮 + 밤 기준 %+.2f → 후보 %+.2f · 폭 %.2f → %.2f · 가장 나쁜 날 %+.2f → %+.2f" % (nm, len(N), sum(N.values()), sum(b), sum(c), L.mdd(b), L.mdd(c), min(b), min(c)))
    if g.t5json and os.path.exists(g.t5json):
        J = json.load(open(g.t5json, encoding="utf-8"))
        E = {r[0]: r[1] for r in J["rows"]}
        mine = {t[0]: t[1] + night.get(t[0], 0.0) for t in T0}
        mx = max(abs(mine[d] - E[d]) for d in mine if d in E)
        worst = max(mine, key=lambda d: abs(mine[d] - E.get(d, mine[d])))
        b = [E[t[0]] for t in T0]
        c = [E[t[0]] + (t[2] - t[1]) for t in T0]
        print("  시험대(t5_final nb_frac 0.5)의 날마다 값과 내 낮 + 밤(판 날): 가장 큰 차 %.4f%%p(%s) · 시험대 선에 내 차이를 얹으면 폭 %.2f → %.2f · 가장 나쁜 날 %+.2f → %+.2f · 합 %+.2f → %+.2f"
              % (mx, worst, L.mdd(b), L.mdd(c), min(b), min(c), sum(b), sum(c)))

    # ------------------------------------------------------------ 지수 대용
    print("[나-6c] 지수 대용(코스닥 종합지수 2배, sim/longrun.py가 만든 날마다 값) — 판정 p ≥ a 또는 gz ≥ g(그 파일의 해마다 기준), base = vw × day2, 후보 = 같은 깃발이면 절반")
    for fn in ("longrun_w5.json", "longrun.json"):
        with open(os.path.join(L.DATA, fn), encoding="utf-8") as f:
            J = json.load(f)
        days, plan = J["days"], J["plan"]
        for a, b, nm, kw in (("20110401", "20181231", "2011-04 ~ 2018(현물 + 선물)", {}), ("20110401", "20211231", "2011-04 ~ 2021(현물 + 선물)", {}),
                             ("20080101", "20211231", "2008 ~ 2021(현물만 — 선물은 2010-12 앞이 0)", {"wk": 1.0}), ("20190101", "20201231", "2019 ~ 2020(대용, 현물 + 선물)", {})):
            f = flag_of(F, **kw)
            T = []
            ra, ro = [], []
            for d in sorted(days):
                if not (a <= d <= b) or d[:4] not in plan:
                    continue
                x, p = days[d], plan[d[:4]]
                go = x["p"] >= p["a"] or x["gz"] >= p["g"]
                bs = x["vw"] * x["day2"] if go else 0.0
                cut = go and f(d)
                T.append((d, bs, bs * (0.5 if cut else 1.0), cut))
                if go:
                    (ra if cut else ro).append(x["day2"])
            s = L.summ(T)
            dm, tw = L.welch(ra, ro)
            print("  %-16s %-40s %d일 산 날 %d · 줄인 날 %d · 기준 %+7.2f → 후보 %+7.2f (차이 %+.2f%%p, t %+.2f) · 폭 %.2f → %.2f · 칸 A %+.2f%% 대 그 밖 %+.2f%% (웰치 t %+.2f)"
                  % (fn, nm, s["n"], len(ra) + len(ro), s["cut"], s["base"], s["cand"], s["diff"], s["t"], s["mdd_b"], s["mdd_c"], st.mean(ra) if ra else 0.0, st.mean(ro) if ro else 0.0, tw))
            if fn == "longrun_w5.json" and "2021(현물 + 선물)" in nm:
                L.wcsv("flow_refute_proxy1121.csv", T)
    return 0


def math_sqrt(x):
    return x ** 0.5


if __name__ == "__main__":
    raise SystemExit(main())
