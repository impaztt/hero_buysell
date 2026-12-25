"""팀 9 셋째 바퀴 · am1 묶음 반박자의 덧셈: 같은 흔들림으로 줄인 지금 규칙과의 비교, 하루씩 빼기, 옛 기간의 어림, 찾는 기간의 흔들기 표, 필요한 날 수.
주문 없음 · 읽기만. 값은 바꾸지 않는다.

  python3 -m sim.t9.r3_am1_refute_extra
"""
import csv
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim.t9 import r3_am1_refute_lib as L  # noqa: E402

CODE = "233740"


def col(R, k):
    return [r[k] for r in R]


def main():
    F, K = L.run(CODE, *L.FIND), L.run(CODE, *L.LOCK)
    A = F + K
    H1 = [r for r in F if r["d"] >= "20260101"]

    print("[1] 반기별(등록부: 2026 상반기 / 하반기를 갈라 낸다)")
    for nm, R in (("2025-12(찾는 기간의 4일)", [r for r in F if r["d"] < "20260101"]), ("2026 상반기(찾는 기간 안)", H1), ("2026 하반기(잠근 기간)", K), ("찾는 + 잠근 64일", A)):
        b, c = L.brief(col(R, "base")), L.brief(col(R, "cand"))
        d = [y - x for x, y in zip(col(R, "base"), col(R, "cand"))]
        print("  %-24s %2d일 지금 %+6.2f(폭 %+6.2f, 가장 나쁜 날 %+.2f) · 후보 %+6.2f(폭 %+.2f, %+.2f) · 차이 %+.2f%%p(t %+.2f) · 비율 %s" % (
            nm, len(R), b["sum"], b["mdd"], b["worst"], c["sum"], c["mdd"], c["worst"], sum(d), L.tval(d), L.ratio_txt(c["sum"], b["sum"])))

    print("\n[2] 같은 흔들림으로 줄인 지금 규칙: 넣는 돈을 (후보의 하루 흔들림 ÷ 지금 규칙의 하루 흔들림)배로 줄이기만 하면")
    print("    (그 기간의 흔들림을 보고 정한 배수라 뒤를 본 값이다 — 견주는 자로만 쓴다. 옆에 찾는 기간에서 정한 배수를 잠근 기간에 그대로 쓴 값도 낸다)")
    kf = None
    for nm, R in (("찾는 기간", F), ("잠근 기간", K), ("64일", A)):
        b, c = L.brief(col(R, "base")), L.brief(col(R, "cand"))
        k = c["sd"] / b["sd"]
        if nm == "찾는 기간":
            kf = k
        sb = [k * x for x in col(R, "base")]
        s = L.brief(sb)
        print("  %s: 배수 %.2f → 줄인 지금 규칙 %+6.2f(폭 %+.2f, 가장 나쁜 날 %+.2f, 흔들림 %.2f) 대 후보 %+6.2f(폭 %+.2f, %+.2f, %.2f)" % (
            nm, k, s["sum"], s["mdd"], s["worst"], s["sd"], c["sum"], c["mdd"], c["worst"], c["sd"]))
    sb = L.brief([kf * x for x in col(K, "base")])
    c = L.brief(col(K, "cand"))
    print("  찾는 기간에서 정한 배수 %.2f를 잠근 기간에: 줄인 지금 규칙 %+.2f(폭 %+.2f, 가장 나쁜 날 %+.2f, 흔들림 %.2f) 대 후보 %+.2f(폭 %+.2f, %+.2f, %.2f)" % (
        kf, sb["sum"], sb["mdd"], sb["worst"], sb["sd"], c["sum"], c["mdd"], c["worst"], c["sd"]))

    print("\n[3] 잠근 27일에서 하루씩 빼기 — 덜 잃는 쪽 선(합 ≥ 90% 그리고 (폭이 줆 또는 가장 나쁜 날이 줆))이 어느 날에 달려 있는가")
    def lines(R):
        b, c = L.brief(col(R, "base")), L.brief(col(R, "cand"))
        return L.line90(c["sum"], b["sum"]), c["mdd"] > b["mdd"], c["worst"] > b["worst"], b, c
    k90, kdd, kw, b, c = lines(K)
    print("  전체: 90%% 선 %s · 폭이 줆 %s · 가장 나쁜 날이 줆 %s" % (k90, kdd, kw))
    flips = []
    for i, r in enumerate(K):
        R = K[:i] + K[i + 1:]
        a90, add, aw, b, c = lines(R)
        if a90 != k90 or add != kdd or aw != kw:
            flips.append("%s(지금 %+.2f · 후보 %+.2f → 남은 26일 지금 %+.2f 후보 %+.2f · 90%% %s · 폭 %+.2f→%+.2f · 가장 나쁜 날 %+.2f→%+.2f)" % (
                r["d"][4:], r["base"], r["cand"], b["sum"], c["sum"], "채움" if a90 else "못 채움", b["mdd"], c["mdd"], b["worst"], c["worst"]))
    print("  하루를 빼면 어느 선이든 바뀌는 날 %d일:" % len(flips))
    for f in flips:
        print("    " + f)
    top = sorted(K, key=lambda r: -r["base"])[:3]
    print("  지금 규칙의 합에서 가장 큰 세 날: " + " · ".join("%s %+.2f(후보 %+.2f)" % (r["d"][4:], r["base"], r["cand"]) for r in top) + " → 세 날의 몫 %+.2f / 합 %+.2f" % (sum(r["base"] for r in top), sum(col(K, "base"))))
    # 지금 규칙이 크게 번 날(넣은 돈 대비 +5% 넘음)에서 후보가 가져온 몫
    for nm, R in (("찾는 기간", F), ("잠근 기간", K)):
        big = [r for r in R if r["base"] / r["w"] >= 5.0]
        rest = [r for r in R if r["base"] / r["w"] < 5.0]
        print("  %s 지금 규칙이 넣은 돈 대비 +5%% 넘게 번 날 %d일: 지금 %+.2f · 후보 %+.2f | 나머지 %d일: 지금 %+.2f · 후보 %+.2f" % (
            nm, len(big), sum(col(big, "base")), sum(col(big, "cand")), len(rest), sum(col(rest, "base")), sum(col(rest, "cand"))))

    print("\n[4] 옛 기간(1시간봉 2023-12-21 ~ 2025-12-31)의 9:05 매수 어림 — 잴 자료가 없어 사는 시각의 몫(넣은 돈 대비 날마다 평균)을 세 가지로 얹어 본다")
    gf = [r["raw"] - r["raw_same"] for r in F if not r["late"]]
    gk = [r["raw"] - r["raw_same"] for r in K if not r["late"]]
    shares = (("찾는 기간의 몫(가장 유리)", L.avg(gf)), ("두 기간을 합친 몫", L.avg(gf + gk)), ("잠근 기간의 몫", L.avg(gk)), ("몫 0", 0.0))
    for code in (CODE, "233160", "229200", "122630"):
        T = [g for g in L.day_table(code, "20231221", "20251231") if g["go"]]
        H = {}
        with open(os.path.join(L.DATA, "newinfo", "hour", code + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if "20231221" <= r["date"] <= "20251231" and r["time"] == "0900":
                    H[r["date"]] = (float(r["open"]), float(r["close"]))
        rows = []
        for g in T:
            if g["d"] not in H:
                continue
            o9, p10 = H[g["d"]]
            k = g["o"] / o9
            rows.append((g["w"] * L.pnl(g["px"], g["c"]), g["w"] * L.pnl(g["px"] / k, p10 - L.tick_of(p10)), g["w"]))
        b, s, sw = sum(r[0] for r in rows), sum(r[1] for r in rows), sum(r[2] for r in rows)
        need = (0.9 * b - s) / sw
        print("  %s %d일(w 합 %.1f): 지금 %+.2f · 9시 1분 px → 10:00 %+.2f · 90%% 선에 필요한 사는 시각의 몫 %+.3f%%p/일(넣은 돈 대비) | " % (code, len(rows), sw, b, s, need)
              + " · ".join("%s %+.3f → %+.2f(%s)" % (nm, v, s + sw * v, L.ratio_txt(s + sw * v, b)) for nm, v in shares))

    print("\n[5] 찾는 기간의 흔들기 표(같은 48칸) — 잠근 기간에서 혼자 90%를 채운 9:03 → 9:50이 찾는 기간에서는 어디였나")
    buys, sells = ("0903", "0904", "0905", "0906", "0907", "0910"), ("0950", "0955", "0959", "1000", "1001", "1005", "1010", "1030")
    bs = sum(col(F, "base"))
    print("  지금 규칙 %+.2f. 칸마다 후보 합(찾는 기간) / 후보 합(잠근 기간)" % bs)
    print("        " + "".join("%-16s" % ("→ %s:%s" % (s[:2], s[2:])) for s in sells))
    for tb in buys:
        cells = []
        for ts in sells:
            cf = sum(col(L.run(CODE, *L.FIND, tb=tb, ts=ts), "cand"))
            ck = sum(col(L.run(CODE, *L.LOCK, tb=tb, ts=ts), "cand"))
            cells.append("%+6.2f/%+5.2f" % (cf, ck))
        print("  %s:%s " % (tb[:2], tb[2:]) + "    ".join(cells))

    print("\n[6] 가릴 수 있으려면 — 날마다 차이(후보 − 지금, 계좌 대비 %p)의 흔들림으로 본 필요한 사는 날 수")
    d = [r["cand"] - r["base"] for r in A]
    sd = st.stdev(d)
    bm = L.avg(col(A, "base"))
    print("  64일: 차이 평균 %+.3f%%p · 흔들림 %.2f%%p · 지금 규칙 한 번 평균 %+.3f%%" % (L.avg(d), sd, bm))
    for nm, eff in (("지금 규칙의 10%%(= 90%% 선의 너비) %.3f%%p" % (0.1 * bm), 0.1 * bm), ("지금 규칙의 절반 %.3f%%p" % (0.5 * bm), 0.5 * bm), ("잠근 기간에 본 차이 %.3f%%p" % abs(L.avg([r["cand"] - r["base"] for r in K])), abs(L.avg([r["cand"] - r["base"] for r in K])))):
        n = (2.0 * sd / eff) ** 2
        print("  %s 를 t 2로 가르려면 사는 날 약 %d일(한 해 사는 날 64일로 약 %.0f년)" % (nm, n, n / 64.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
