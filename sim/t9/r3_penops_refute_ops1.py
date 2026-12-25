"""팀 9 셋째 바퀴 · penops 반박 — ops1_late0930(낮 층의 주문 시한 9:30). 주문 없음 · 읽기만.

  python3 -m sim.t9.r3_penops_refute_ops1      → 글은 표준 출력, 날마다 값은 collect/data/team9/r3/ops1_refute_*.csv

잰 것: ① 검증자의 날마다 값과 맞대기 + 손으로 따라갈 수 있는 두 날 ② 비용 두 배 ③ 시각 흔들기(분 단위 전부) ④ 다른 종목
⑤ 우연 비교(아무 26일 2,000번 · 쉬는 날 · 깃발을 하루 · 이틀 밀기) ⑥ 까닭의 반증(9:01 → 9:05의 눌림) ⑦ '넘기면 사지 않는다'(늦게 사기 대 안 사기)
"""
import os
import random
import sys

from sim.t9 import r3_penops_refute_lib as L

FIND, LOCK = ("20251201", "20260630"), ("20260701", "20261224")
TS = ["0902", "0903", "0904", "0905", "0907", "0910", "0915", "0920", "0925", "0929", "0930", "0931", "0935", "0940", "0945", "0950", "1000", "1030", "1100", "1300"]


def table(code, a, b, frac=0.7, x=1.0, Ts=TS):
    """그 기간의 모든 날(산 날 · 쉬는 날) → [{d, go, w, base, act, c{T}, p901, pT{T}, o, cl}] — 값은 모두 계좌 대비 %"""
    E = L.Dly(code)
    M = L.minute(code, a, b)
    out, notes = [], []
    for d in E.days:
        if not a <= d <= b or d not in M or d not in E.v5:
            continue
        bars = M[d]
        first = min(bars)
        if first != "0900":
            notes.append("%s 첫 봉 %s(늦게 연 날) — 뺀다" % (d, first))
            continue
        o, h, l, c, _ = E.B[d]
        k = o / bars[first][0]
        v5 = E.v5[d]
        w = frac * E.vw(d)
        pm = o * (1 + x * (L.SLIP * v5 + L.halfpct(o)) / 100)
        p901, _ = L.at(bars, "0901", back=0)
        row = {"d": d, "go": L.go(d), "w": w, "o": o, "cl": c, "v5": v5, "pm": pm, "base": w * L.rt(pm, c, x), "k": k,
               "p901": p901 * k, "act": w * L.rt(p901 * k + x * L.tk(o), c, x), "c": {}, "pT": {}}
        for T in Ts:
            v, g = L.at(bars, T, back=5)
            if v is None:
                continue
            row["pT"][T] = v * k
            row["c"][T] = w * L.rt(v * k + x * L.tk(o), c, x)
        lows = [bars[t][2] for t in ("0901", "0902", "0903", "0904") if t in bars]
        row["dip"] = (min(lows) * k / row["p901"] - 1) * 100 if lows else None
        out.append(row)
    return out, notes


def line(name, R, T, key="base"):
    R = [r for r in R if T in r["c"]]
    b, c = [r[key] for r in R], [r["c"][T] for r in R]
    df = [y - x for x, y in zip(b, c)]
    sb, sc = sum(b), sum(c)
    return "  %-26s %3d일 · 기준 %+6.2f → 후보 %+6.2f(%s) · 차이 %+6.2f%%p · t %+5.2f · 차이 > 0인 날 %d" % (
        name, len(R), sb, sc, ("%4.0f%%" % (sc / sb * 100)) if sb > 0 else "기준 ≤ 0", sum(df), L.tstat(df), sum(x > 0 for x in df))


def main():
    rnd = random.Random(20261225)
    print("# ops1_late0930 반박 — 229200 × 0.7 × vw, 1분봉. 값은 계좌 대비 %\n")
    A, notes = table("229200", *LOCK)
    F, _ = table("229200", *FIND)
    for n in notes:
        print("  ! " + n)
    G = [r for r in A if r["go"]]
    GF = [r for r in F if r["go"]]
    rows = [(r["d"], r["base"], r["c"]["0930"]) for r in G]
    L.write3(os.path.join(L.OUT, "ops1_refute_lock.csv"), rows)
    L.write3(os.path.join(L.OUT, "ops1_refute_all.csv"), [(r["d"], r["base"], r["c"]["0930"]) for r in GF] + rows)
    print("## 1. 맞대기(내 재계산 대 검증자 · 얼린 쪽)")
    print("  잠근 기간 모든 날 %d(산 날 %d · 쉬는 날 %d) · 찾는 기간 모든 날 %d(산 날 %d)" % (len(A), len(G), len(A) - len(G), len(F), len(GF)))
    for p in ("ops1_late0930_lock.csv", "ops1_late0930_lock_frozen.csv"):
        print("  " + L.match(rows, os.path.join(L.OUT, p)))
    print("  " + L.match([(r["d"], r["base"], r["c"]["0930"]) for r in GF], os.path.join(L.DATA, "team9", "r2_pensionops", "ops1_late0930.csv")))
    print("  손으로 따라가기(일봉 시가 · 직전 5일 폭 · vw · 모델 값 · 9:29 봉 종가 × 맞춤 + 5원 · 일봉 종가):")
    for r in G:
        if r["d"] in ("20261006", "20261127", "20260703"):
            print("    %s 시가 %.0f · vol5 %.3f · 넣는 비율 %.4f · 맞춤 %.5f · 모델 값 %.2f · 9:30 값 %.1f(+5원) · 종가 %.0f → 기준 %+.4f · 후보 %+.4f" % (
                r["d"], r["o"], r["v5"], r["w"], r["k"], r["pm"], r["pT"]["0930"], r["cl"], r["base"], r["c"]["0930"]))

    print("\n## 2. 선 3 — 비용 두 배(수수료 · 9시 1분 모델의 늦는 값 · 호가 반 칸 · 시장가 한 칸 모두 두 배)")
    A2, _ = table("229200", *LOCK, x=2.0)
    G2 = [r for r in A2 if r["go"]]
    print(line("잠근 기간 × 2", G2, "0930"))
    L.write3(os.path.join(L.OUT, "ops1_refute_lock_cost2.csv"), [(r["d"], r["base"], r["c"]["0930"]) for r in G2])
    print(line("잠근 기간, 기준 = 9:01 실제", G, "0930", "act") + "   (9시 1분 모델 값 대신 9:00 봉 종가 + 한 칸)")

    print("\n## 3. 선 5 — 시각을 흔들기(잠근 기간 / 찾는 기간, 기준 = 9시 1분 모델 값)")
    for T in TS:
        print(line("T %s 잠근" % T, G, T) + "   |" + line("찾는", GF, T)[28:])

    print("\n## 4. 선 6 — 다른 종목(같은 판정, 잠근 기간, T 0930)")
    for code, fr in (("232080", 0.7), ("233740", 1.0), ("233160", 1.0), ("122630", 1.0), ("069500", 0.7), ("091160", 0.7)):
        try:
            X, _ = table(code, *LOCK, frac=fr, Ts=["0930"])
            XF, _ = table(code, *FIND, frac=fr, Ts=["0930"])
        except OSError:
            print("  %s 자료 없음" % code)
            continue
        print(line("%s × %.1f 잠근" % (code, fr), [r for r in X if r["go"]], "0930") + "   |" + line("찾는", [r for r in XF if r["go"]], "0930")[28:])
        L.write3(os.path.join(L.OUT, "ops1_refute_lock_%s.csv" % code), [(r["d"], r["base"], r["c"]["0930"]) for r in X if r["go"] and "0930" in r["c"]])

    print("\n## 5. 우연 비교 — '늦어서 잃는 것'이 산 날의 것인가, 아무 날에나 있는 것인가")
    for name, S in (("잠근 기간", A), ("찾는 기간", F), ("둘 합쳐", F + A)):
        S = [r for r in S if "0930" in r["c"]]
        g = [r for r in S if r["go"]]
        rest = [r for r in S if not r["go"]]
        dall = [r["c"]["0930"] - r["base"] for r in S]
        dg = [r["c"]["0930"] - r["base"] for r in g]
        dr = [r["c"]["0930"] - r["base"] for r in rest]
        sims = [sum(rnd.sample(dall, len(g))) for _ in range(2000)]
        sims_r = [sum(rnd.sample(dr, len(g))) for _ in range(2000)]
        mv = lambda X: L.mean([(r["pT"]["0930"] / r["p901"] - 1) * 100 for r in X])
        tv = lambda X: L.tstat([(r["pT"]["0930"] / r["p901"] - 1) * 100 for r in X])
        print("  %s: 산 날 %d의 차이 합 %+.2f%%p(하루 %+.4f) · 쉬는 날 %d에 같은 처리 하루 %+.4f(t %+.2f) · 아무 %d일(모든 날에서) 2,000번: 가운데 %+.2f · 5%% %+.2f · 95%% %+.2f → 산 날의 자리 아래에서 %.0f%% · 쉬는 날에서만 뽑으면 %.0f%%" % (
            name, len(g), sum(dg), L.mean(dg), len(rest), L.mean(dr), L.tstat(dr), len(g), sorted(sims)[1000], sorted(sims)[100], sorted(sims)[1900],
            L.pct_rank(sims, sum(dg)), L.pct_rank(sims_r, sum(dg))))
        print("      9시 1분(실제) → 9:30의 움직임(넣는 비율 없이 %%): 산 날 평균 %+.3f(t %+.2f) · 쉬는 날 평균 %+.3f(t %+.2f)" % (mv(g), tv(g), mv(rest), tv(rest)))
    byd = {r["d"]: r for r in F + A if "0930" in r["c"]}
    days = sorted(byd)
    for sh in (1, 2):
        S = [byd[d] for i, d in enumerate(days) if i >= sh and byd[days[i - sh]]["go"] and d >= LOCK[0]]
        df = [r["c"]["0930"] - r["base"] for r in S]
        print("  깃발을 %d일 밀면(%d일 전의 판정이 '산다'였던 날, 잠근 기간) %d일: 기준 %+.2f → 후보 %+.2f · 차이 %+.2f%%p(하루 %+.4f, t %+.2f)" % (
            sh, sh, len(S), sum(r["base"] for r in S), sum(r["c"]["0930"] for r in S), sum(df), L.mean(df), L.tstat(df)))

    print("\n## 6. 까닭의 반증 — '9:01 ~ 9:05의 눌림이 늦는 값을 상쇄한다'가 맞다면 산 날의 9:05 값이 9:01 값보다 낮아야 한다")
    for name, S in (("찾는 기간", GF), ("잠근 기간", G)):
        m5 = [(r["pT"]["0905"] / r["p901"] - 1) * 100 for r in S]
        mm = [(r["p901"] / r["pm"] - 1) * 100 for r in S]
        dp = [r["dip"] for r in S if r["dip"] is not None]
        print("  %s 산 날 %d: 9:01 → 9:05 평균 %+.3f%%(t %+.2f, 내린 날 %d) · 9:01 ~ 9:05의 가장 낮은 값 평균 %+.3f%% · 9:01 실제 값 − 모델 값 평균 %+.3f%%" % (
            name, len(S), L.mean(m5), L.tstat(m5), sum(z < 0 for z in m5), L.mean(dp), L.mean(mm)))

    print("\n## 7. 운용 문장의 뒷부분 — '시한을 넘기면 그날은 사지 않는다': 늦게 산 것 자체의 손익(안 사면 0)")
    for T in ("0930", "0940", "1000", "1030", "1100", "1300"):
        for name, S in (("찾는", GF), ("잠근", G), ("합쳐", GF + G)):
            v = [r["c"][T] for r in S if T in r["c"]]
            print("  T %s %s %2d일: 늦게 산 것의 합 %+6.2f%%(하루 %+.4f, t %+.2f, 이익 난 날 %d)" % (T, name, len(v), sum(v), L.mean(v), L.tstat(v), sum(z > 0 for z in v)), end="")
        print()
    # 1시간봉으로 긴 기간(2023-12-21 ~): 10시 · 11시에 산 낮 층의 손익
    E = L.Dly("229200")
    H = L.hour("229200")
    print("  1시간봉(229200, 2023-12-21 ~ 2026-12-24)의 산 날: 10시 · 11시에 산 낮 층(계좌 %) — 안 사면 0")
    per = (("2023-12-21 ~ 2025-06", "20231221", "20250630"), ("2025 하반기", "20250701", "20251231"), ("2026 상반기", "20260101", "20260630"), ("2026 하반기", "20260701", "20261224"), ("전체", "20231221", "20261224"))
    allrest = {}
    for name, a, b in per:
        txt = []
        for hb, lab in (("0900", "10시"), ("1000", "11시")):
            vs, bs, rs = [], [], []
            for d in E.days:
                if not a <= d <= b or d not in E.v5 or d not in H or hb not in H[d] or "0900" not in H[d]:
                    continue
                o, h, l, c, _ = E.B[d]
                k = o / H[d]["0900"][0]
                px = min(max(H[d][hb][3] * k, l), h) + L.tk(o)
                w = 0.7 * E.vw(d)
                v = w * L.rt(px, c)
                if L.go(d):
                    vs.append(v)
                    bs.append(w * L.rt(o * (1 + (L.SLIP * E.v5[d] + L.halfpct(o)) / 100), c))
                else:
                    rs.append(v)
            sims = [sum(rnd.sample(vs + rs, len(vs))) for _ in range(2000)]
            txt.append("%s %d일 %+.2f%%(t %+.2f · 9시 1분 모델 %+.2f · 아무 날 2,000번에서의 자리 위에서 %.0f%% · 쉬는 날 %d일 하루 %+.4f)" % (
                lab, len(vs), sum(vs), L.tstat(vs), sum(bs), 100 - L.pct_rank(sims, sum(vs)), len(rs), L.mean(rs)))
        print("    %-20s %s" % (name, " | ".join(txt)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
