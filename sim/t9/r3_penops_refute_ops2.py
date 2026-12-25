"""팀 9 셋째 바퀴 · penops 반박 — ops2_nbtime1500(밤 B를 15:00의 코스닥 지수로 판정). 주문 없음 · 읽기만.

  python3 -m sim.t9.r3_penops_refute_ops2      → 글은 표준 출력, 날마다 값은 collect/data/team9/r3/ops2_refute_*.csv

잰 것: ① 검증자와 맞대기 + 손으로 따라갈 한 밤 ② 시각 · 문턱 흔들기(9:30 ~ 15:19 전부, 깃발을 한 시간씩 밀어도 같은가)
③ VIX를 뗀 급락 판정으로 사건 수를 늘린 일치 비율과 그 아래 끝(이항 95%) · 갈린 밤의 손익 ④ 우연 비교(VIX ≥ 20인 날에서 아무 밤 · 하루 민 깃발)
⑤ 옛 기간(229200 1시간봉으로 어림한 15:00 지수, 2023-12-21 ~ 2025-11) ⑥ 운용의 숨은 가정(낮 층과 겹친 날 · 연달은 밤 · 지수 봉이 빠진 날 · 늦게 닫는 날)
"""
import os
import random
import sys

from sim.t9 import r3_penops_refute_lib as L

FIND, LOCK = ("20251201", "20260630"), ("20260701", "20261224")
TS = ["0930", "1000", "1100", "1200", "1300", "1400", "1430", "1445", "1500", "1505", "1510", "1515", "1519"]


def table(a, b, code="229200", x=1.0):
    E, K = L.Dly(code), L.Kq()
    IM = L.idxmin(a, b)
    out = []
    for d in sorted(IM):
        if d not in E.B or d not in K.K or not E.nxt(d) or E.nxt(d) > b:
            continue
        m = K.morning(d)
        if not m:
            continue
        bars = IM[d]
        r = {"d": d, "prev": m[0], "w5": m[1], "vix": m[2], "zc": K.z(d, K.K[d][3]), "z": {}, "gap": {}, "wt": min(0.7, 0.5 * E.vw(d)),
             "nr": L.night_rt(E, d, x), "go": L.go(d), "first": min(bars), "last": max(bars), "n": len(bars)}
        for T in TS:
            v, g = L.at(bars, T, back=30, col=None)
            if v is not None:
                r["z"][T], r["gap"][T] = (v / m[0] - 1) * 100 / m[1], g
        out.append(r)
    return out


def agree(R, T, c=-0.8, vix=True, zf=None):
    """→ (기준 밤 수, 같은 밤, 놓친 밤 [(d, 손익)], 잘못 산 밤 [(d, 손익)], 기준 합, 후보 합)"""
    nb = same = 0
    miss, wrong = [], []
    sb = sc = 0.0
    for r in R:
        ok = (r["vix"] >= 20) if vix else True
        zt = zf(r) if zf else r["z"].get(T)
        gb = ok and r["zc"] < c
        gc = ok and zt is not None and zt < c
        v = r["wt"] * r["nr"]
        nb += gb
        sb += v if gb else 0.0
        sc += v if gc else 0.0
        same += gb and gc
        if gb and not gc:
            miss.append((r["d"], v))
        if gc and not gb:
            wrong.append((r["d"], v))
    return nb, same, miss, wrong, sb, sc


def show(name, t):
    nb, same, miss, wrong, sb, sc = t
    return "  %-22s 종가 판정 %2d(합 %+5.2f%%) · 같은 밤 %2d(%s, 아래 끝 %2.0f%%) · 놓친 밤 %d(%+.2f) · 잘못 산 밤 %d(%+.2f) → 후보 합 %+5.2f%%%s" % (
        name, nb, sb, same, ("%3.0f%%" % (100 * same / nb)) if nb else " - ", 100 * L.cp_lower(same, nb) if nb else 0, len(miss), sum(v for _, v in miss), len(wrong), sum(v for _, v in wrong), sc,
        (" (기준의 %.0f%%)" % (100 * sc / sb)) if sb > 0 else "")


def two_step(r, c=-0.8, band=0.15):
    z = r["z"].get("1500")
    if z is not None and abs(z - c) <= band and "1519" in r["z"]:
        return r["z"]["1519"]
    return z


def main():
    rnd = random.Random(20261225)
    print("# ops2_nbtime1500 반박 — 코스닥 지수 1분봉, 229200 × min(0.7, 0.5 × vw). 손익은 계좌 대비 %, 산 날에 적음\n")
    A, F = table(*LOCK), table(*FIND)
    rows = []
    for r in A:
        gb = r["vix"] >= 20 and r["zc"] < -0.8
        gc = r["vix"] >= 20 and r["z"].get("1500") is not None and r["z"]["1500"] < -0.8
        rows.append((r["d"], r["wt"] * r["nr"] if gb else 0.0, r["wt"] * r["nr"] if gc else 0.0))
    L.write3(os.path.join(L.OUT, "ops2_refute_lock.csv"), rows)
    print("## 1. 맞대기")
    print("  잠근 기간 %d일(앞날 VIX ≥ 20인 날 %d) · 찾는 기간 %d일(%d)" % (len(A), sum(r["vix"] >= 20 for r in A), len(F), sum(r["vix"] >= 20 for r in F)))
    for p in ("ops2_nbtime1500_lock.csv", "ops2_nbtime1500_lock_frozen.csv"):
        print("  " + L.match(rows, os.path.join(L.OUT, p)))
    for r in A:
        if r["d"] in ("20261103", "20261106", "20261120"):
            print("    %s 전날 종가 %.2f · 직전 5일 폭 %.3f%% · 문턱 지수 %.2f · 앞날 VIX %.2f · z 15:00 %+.3f · 15:19 %+.3f · 종가 %+.3f · 넣는 비율 %.3f · 밤 %+.2f%% · 낮 층 판정 %s" % (
                r["d"], r["prev"], r["w5"], r["prev"] * (1 - 0.8 * r["w5"] / 100), r["vix"], r["z"]["1500"], r["z"]["1519"], r["zc"], r["wt"], r["nr"], "산다" if r["go"] else "쉰다"))

    print("\n## 2. 선 5 — 판정 시각을 밀기(c −0.8). 한 시간 · 두 시간 밀어도 같으면 잠근 기간의 3밤은 '15:00'을 가려 주지 못한다")
    for T in TS:
        print(show("T %s 잠근 VIX≥20" % T, agree(A, T)) + "\n" + show("       찾는 VIX≥20", agree(F, T)) + "\n" + show("       둘 다 VIX 떼고", agree(F + A, T, vix=False)))
    print("  문턱을 흔들기(T 1500, 기준 · 후보 모두 같은 c)")
    for c in (-0.6, -0.7, -0.75, -0.8, -0.85, -0.9, -1.0):
        print(show("c %+.2f 잠근 VIX≥20" % c, agree(A, "1500", c)) + "\n" + show("       둘 다 VIX≥20", agree(F + A, "1500", c)) + "\n" + show("       둘 다 VIX 떼고", agree(F + A, "1500", c, vix=False)))
    print("  운용 문장 그대로(15:00, 문턱 ±0.15 안이면 15:19에 다시)")
    for name, S in (("잠근", A), ("찾는", F), ("둘 다", F + A)):
        print(show("두 번 보기 %s VIX≥20" % name, agree(S, None, zf=two_step)) + "\n" + show("       %s VIX 떼고" % name, agree(S, None, vix=False, zf=two_step)))

    print("\n## 3. 갈린 밤의 손익(VIX를 뗀 급락 판정, 2025-12 ~ 2026-12 전체) — 놓친 밤이 좋은 밤인가")
    nb, same, miss, wrong, sb, sc = agree(F + A, "1500", vix=False)
    byd = {r["d"]: r for r in F + A}
    for lab, S in (("놓친 밤", miss), ("잘못 산 밤", wrong)):
        print("  %s %d: " % (lab, len(S)) + " · ".join("%s(z15 %+.2f → 종가 %+.2f, VIX %.1f, 밤 %+.2f%%)" % (d, byd[d]["z"]["1500"], byd[d]["zc"], byd[d]["vix"], byd[d]["nr"]) for d, _ in S))
    sm = [r["nr"] for r in F + A if r["zc"] < -0.8 and r["z"].get("1500", 0) < -0.8]
    print("  같은 밤 %d의 밤 손익 평균 %+.3f%%(넣은 돈 대비) · 놓친 밤 평균 %+.3f%% · 잘못 산 밤 평균 %+.3f%%" % (
        len(sm), L.mean(sm), L.mean([byd[d]["nr"] for d, _ in miss]), L.mean([byd[d]["nr"] for d, _ in wrong])))
    dz = [r["zc"] - r["z"]["1500"] for r in F + A if "1500" in r["z"]]
    dz19 = [r["zc"] - r["z"]["1519"] for r in F + A if "1519" in r["z"]]
    print("  15:00 → 종가 z 변화: 표준편차 %.3f · |변화| > 0.15인 날 %d/%d · > 0.3인 날 %d | 15:19 → 종가: 표준편차 %.3f · > 0.15인 날 %d" % (
        L.st.stdev(dz), sum(abs(z) > 0.15 for z in dz), len(dz), sum(abs(z) > 0.3 for z in dz), L.st.stdev(dz19), sum(abs(z) > 0.15 for z in dz19)))
    near = [r for r in F + A if r["vix"] >= 20 and abs(r["zc"] + 0.8) <= 0.3]
    print("  VIX ≥ 20인 날 가운데 종가 z가 문턱 ±0.3 안인 날 %d/%d — 이 날들에서만 판정이 갈릴 수 있다" % (len(near), sum(r["vix"] >= 20 for r in F + A)))

    print("\n## 4. 우연 비교")
    for name, S in (("잠근 기간", A), ("찾는 기간", F), ("둘 다", F + A)):
        V = [r for r in S if r["vix"] >= 20]
        nbn = [r for r in V if r["zc"] < -0.8]
        act = sum(r["wt"] * r["nr"] for r in nbn)
        pool = [r["wt"] * r["nr"] for r in V]
        sims = [sum(rnd.sample(pool, len(nbn))) for _ in range(2000)]
        print("  %s: 밤 B %d의 합 %+.2f%% · VIX ≥ 20인 %d일에서 아무 %d밤 2,000번: 가운데 %+.2f · 5%% %+.2f · 95%% %+.2f → 밤 B의 자리 위에서 %.0f%% · VIX ≥ 20인 날의 밤 평균 %+.3f%%(넣은 돈 대비)" % (
            name, len(nbn), act, len(V), len(nbn), sorted(sims)[1000], sorted(sims)[100], sorted(sims)[1900], 100 - L.pct_rank(sims, act), L.mean([r["nr"] for r in V])))
    S = F + A
    sh = [(S[i], S[i - 1]) for i in range(1, len(S))]
    nb = [(r, p) for r, p in sh if r["vix"] >= 20 and r["zc"] < -0.8]
    hit = sum(1 for r, p in nb if p["z"].get("1500", 0) < -0.8)
    nb2 = [(r, p) for r, p in sh if r["zc"] < -0.8]
    hit2 = sum(1 for r, p in nb2 if p["z"].get("1500", 0) < -0.8)
    print("  깃발을 하루 밀면(어제 15:00의 z로 오늘을 판정): VIX ≥ 20 밤 %d 가운데 같은 밤 %d · VIX 떼고 %d 가운데 %d — 15:00의 z가 그날의 것이어야 맞는다" % (len(nb), hit, len(nb2), hit2))

    print("\n## 5. 선 6 — 옛 기간(지수 1분봉이 없는 2023-12-21 ~ 2025-11-28): 229200 1시간봉의 15:00 값으로 15:00 지수를 어림")
    E, K = L.Dly("229200"), L.Kq()
    H = L.hour("229200")
    # β = 지수의 15:00 → 종가 움직임 ÷ 229200의 15:00 → 종가 움직임. 찾는 기간(1분봉)에서만 맞춘다
    M = L.minute("229200", *FIND)
    IM = L.idxmin(*FIND)
    xs, ys = [], []
    for d in sorted(IM):
        if d in M and d in E.B and d in K.K and "1459" in M[d] and "1459" in IM[d] and "0900" in M[d]:
            k = E.B[d][0] / M[d]["0900"][0]
            xs.append((E.B[d][3] / (M[d]["1459"][3] * k) - 1) * 100)
            ys.append((K.K[d][3] / IM[d]["1459"] - 1) * 100)
    beta = sum(x * y for x, y in zip(xs, ys)) / sum(x * x for x in xs)
    print("  β(찾는 기간 %d일로 맞춤) = %.3f" % (len(xs), beta))

    def proxy_rows(a, b):
        out = []
        for d in E.days:
            if not a <= d <= b or d not in H or "1400" not in H[d] or "0900" not in H[d] or d not in K.K or not E.nxt(d):
                continue
            m = K.morning(d)
            if not m:
                continue
            k = E.B[d][0] / H[d]["0900"][0]
            r30 = (E.B[d][3] / (H[d]["1400"][3] * k) - 1) * 100
            lvl = K.K[d][3] / (1 + beta * r30 / 100)
            out.append({"d": d, "vix": m[2], "zc": K.z(d, K.K[d][3]), "z": {"1500": (lvl / m[0] - 1) * 100 / m[1]}, "wt": min(0.7, 0.5 * E.vw(d)), "nr": L.night_rt(E, d)})
        return out
    PL = proxy_rows(*LOCK)
    tr = {r["d"]: r for r in A}
    both = [(p, tr[p["d"]]) for p in PL if p["d"] in tr and "1500" in tr[p["d"]]["z"]]
    err = [abs(p["z"]["1500"] - t["z"]["1500"]) for p, t in both]
    flip = sum((p["z"]["1500"] < -0.8) != (t["z"]["1500"] < -0.8) for p, t in both)
    print("  어림의 정확도(잠근 기간, 진짜 15:00 z와): %d일 · |차이| 평균 %.3f · 가장 큰 %.3f · 급락 판정이 갈린 날 %d" % (len(both), L.mean(err), max(err), flip))
    for name, a, b in (("2023-12-21 ~ 2024-12", "20231221", "20241231"), ("2025-01 ~ 2025-11", "20250101", "20251128"), ("2023-12-21 ~ 2025-11", "20231221", "20251128")):
        P = proxy_rows(a, b)
        print(show("%s VIX≥20" % name[:21], agree(P, "1500")) + "\n" + show("       VIX 떼고(%d일)" % len(P), agree(P, "1500", vix=False)))
        t = agree(P, "1500")
        if t[2] or t[3]:
            print("       놓친 밤 " + ",".join("%s(%+.2f)" % z for z in t[2]) + " · 잘못 산 밤 " + ",".join("%s(%+.2f)" % z for z in t[3]))

    print("\n## 6. 운용의 숨은 가정(2025-12 ~ 2026-12, 진짜 지수 1분봉)")
    S = F + A
    NB = [r for r in S if r["vix"] >= 20 and r["zc"] < -0.8]
    ds = [r["d"] for r in S]
    co = [r["d"] for r in NB if r["go"]]
    con = [r["d"] for r in NB if ds.index(r["d"]) > 0 and S[ds.index(r["d"]) - 1] in NB]
    print("  밤 B %d밤 가운데 낮 층도 산 날(종가 단일가에서 팔고 같은 단일가에 사야 함 = 밤 몫만큼 안 팔아야 함) %d: %s" % (len(NB), len(co), ",".join(co)))
    print("  밤 B가 연달은 날(아침 시가에 판 돈으로 그날 종가에 또 삼) %d: %s" % (len(con), ",".join(con)))
    gaps = [(r["d"], r["gap"].get("1500")) for r in S if r["gap"].get("1500")]
    nob = [r["d"] for r in S if "1500" not in r["z"]]
    odd = [(r["d"], r["first"], r["last"]) for r in S if r["first"] != "0900" or r["last"] < "1530"]
    print("  15:00 지수 봉이 빠져 앞선 값을 쓴 날 %s · 30분 안에 값이 없는 날 %s · 여닫는 시각이 다른 날 %s" % (gaps or "없음", nob or "없음", odd or "없음"))
    IMall = L.idxmin("20251201", "20261224")
    halts = []
    for d, bars in sorted(IMall.items()):
        ts = sorted(t for t in bars if "0900" <= t <= "1520")
        mins = [int(t[:2]) * 60 + int(t[2:]) for t in ts]
        g = max([(b - a, ts[i]) for i, (a, b) in enumerate(zip(mins, mins[1:]))] or [(0, "")])
        if g[0] >= 10:
            halts.append("%s(%s부터 %d분)" % (d, g[1], g[0]))
    print("  장중에 지수 봉이 10분 넘게 빈 날(서킷브레이커 등) %d: %s" % (len(halts), " · ".join(halts)))
    for d in [h[:8] for h in halts]:
        r = byd.get(d)
        if r:
            print("    %s VIX %.1f · z 15:00 %s · 종가 %+.2f · 밤 B %s · 밤 %+.2f%%" % (d, r["vix"], ("%+.2f" % r["z"]["1500"]) if "1500" in r["z"] else "없음", r["zc"],
                                                                         "산다" if (r["vix"] >= 20 and r["zc"] < -0.8) else "-", r["nr"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
