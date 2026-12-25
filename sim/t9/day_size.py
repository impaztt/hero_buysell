"""팀 9 · day — 기준 근처 날(H6) · 돈 크기(H8) · 전날 외국인 수급으로 줄이기(H4b). features.csv를 읽는다. 주문 없음.

  python3 -m sim.t9.day_size band      # H6
  python3 -m sim.t9.day_size size      # H8
  python3 -m sim.t9.day_size flow      # H4b(+ 지수 대용 2008 ~ 2018의 산 날)

계좌 대비 날마다 %를 복리로 잇는다. 낮 층: 9시 1분쯤 사서 종가 단일가. 밤 B: 장 끝에 사서 다음 날 시가 단일가(손익은 판 날에).
후보마다 collect/data/team9/day/<id>.csv (d, base, cand)를 남긴다. base = 지금 규칙의 낮 층(base_cal2), 밤 B를 넣은 후보는 base도 밤 B 50%를 넣은 것.
"""
import bisect
import csv
import json
import math
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim.t9.day_anatomy import load, tstat, welch  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "day")
NT = [0]


def comp(rs):
    E = 1.0
    for r in rs:
        E *= 1 + r / 100
    return (E - 1) * 100


def mdd(rs):
    E = pk = 1.0
    m = 0.0
    for r in rs:
        E *= 1 + r / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    return m * 100


def series(R, wfun, nf=0.0, nfun=None):
    """R: 날 순서의 줄. wfun(t) → 낮에 넣는 비율(0이면 쉼). nf: 밤 B 비율(× vw). → {날: 계좌 %}"""
    out, E, carry = {}, 1.0, 0.0
    for t in R:
        e0 = E
        E += carry
        carry = 0.0
        w = wfun(t)
        if w > 0:
            E += E * w * t["ret"] / 100
        if nf and t["nb_today"] and t["night"] is not None:
            k = nf if nfun is None else nfun(t, w)
            carry = E * min(1.0, k * t["vw"]) * t["night"] / 100
        out[t["d"]] = (E / e0 - 1) * 100
    return out


def stat(S, a="20210101", b="20250630"):
    x = [S[d] for d in sorted(S) if a <= d <= b]
    inv = [v for v in x if abs(v) > 1e-9]
    c, m = comp(x), mdd(x)
    return {"ret": c, "mdd": m, "calmar": c / abs(m) if m else 0.0, "worst": min(x), "n": len(inv), "t": tstat(inv), "no10": comp(sorted(x, reverse=True)[10:]),
            "h1": comp([S[d] for d in sorted(S) if a <= d <= "20231231"]), "h2": comp([S[d] for d in sorted(S) if "20240101" <= d <= b]),
            "c1": comp([S[d] for d in sorted(S) if a <= d <= "20231231"]) / abs(mdd([S[d] for d in sorted(S) if a <= d <= "20231231"]) or 1),
            "c2": comp([S[d] for d in sorted(S) if "20240101" <= d <= b]) / abs(mdd([S[d] for d in sorted(S) if "20240101" <= d <= b]) or 1)}


def line(nm, s):
    NT[0] += 1
    print("  %-34s 합 %+7.1f%% 폭 %6.1f%% 합÷폭 %5.1f 최악 %+5.2f 든 날 %3d t %+4.1f 좋은 10일 빼면 %+6.1f | 21~23 %+6.1f(%.1f) · 24~25.6 %+6.1f(%.1f)" % (
        nm, s["ret"], s["mdd"], s["calmar"], s["worst"], s["n"], s["t"], s["no10"], s["h1"], s["c1"], s["h2"], s["c2"]))


def save(cid, base, cand, a="20210101", b="20250630"):
    with open(os.path.join(OUT, cid + ".csv"), "w", encoding="utf-8") as f:
        f.write("d,base,cand\n")
        for d in sorted(base):
            if a <= d <= b:
                f.write("%s,%.5f,%.5f\n" % (d, base[d], cand[d]))


def paired(base, cand, a="20210101", b="20250630"):
    df = [cand[d] - base[d] for d in sorted(base) if a <= d <= b and abs(cand[d] - base[d]) > 1e-12]
    return len(df), sum(df), tstat(df)


W0 = lambda t: t["vw"] if t["go"] else 0.0


# ---------------------------------------------------------------- H6 기준 근처
def band(R):
    M = [t for t in R if "2021" <= t["y"]]
    base = series(M, W0)
    print("# H6 기준 근처 날 — 233740 낮 층, 2021-01 ~ 2025-06, 계좌 대비 복리")
    line("지금 규칙", stat(base))
    for bw in (0.005, 0.01, 0.02):
        inb = [t for t in M if abs(t["pup2"] - t["a"]) < bw and t["gz"] < t["g"]]
        up, dn = [t["ret"] for t in inb if t["pup2"] >= t["a"]], [t["ret"] for t in inb if t["pup2"] < t["a"]]
        print("\n 띠 ±%.3f: 띠 안 %d일 — 기준 위(지금 삼) %d일 평균 %+.2f%%(t %+.1f, 이김 %.0f%%) · 기준 아래(지금 쉼) %d일 평균 %+.2f%%(t %+.1f, 이김 %.0f%%) · 위 대 아래 t %+.1f" % (
            bw, len(inb), len(up), st.mean(up), tstat(up), 100 * sum(v > 0 for v in up) / len(up), len(dn), st.mean(dn), tstat(dn), 100 * sum(v > 0 for v in dn) / len(dn), welch(up, dn)))
        NT[0] += 2
        for nm, f in (("띠 안은 모두 절반", 0.5), ("띠 안은 모두 쉼", 0.0), ("띠 안은 모두 삼", 1.0), ("경사(띠 아래 끝 0 → 위 끝 1)", None)):
            def w(t, f=f, bw=bw, sh=0.0):
                a = t["a"] + sh
                if t["gz"] >= t["g"]:
                    return t["vw"]
                x = t["pup2"] - a
                if abs(x) < bw:
                    return t["vw"] * (f if f is not None else (x + bw) / (2 * bw))
                return t["vw"] if x >= 0 else 0.0
            S = series(M, w)
            line("±%.3f %s" % (bw, nm), stat(S))
            if bw == 0.01:
                save("band_%s" % {"띠 안은 모두 절반": "half", "띠 안은 모두 쉼": "skip", "띠 안은 모두 삼": "all"}.get(nm, "ramp"), base, S)
    # 기준을 옮겼을 때의 흔들림
    print("\n 기준 a를 옮겼을 때의 합(%)  — 처리마다 a − 0.02 … a + 0.02")
    shifts = (-0.02, -0.015, -0.01, -0.005, 0.0, 0.005, 0.01, 0.015, 0.02)
    print("  %-30s " % "처리" + " ".join("%+7.3f" % s for s in shifts) + "   범위(±0.01)  범위(±0.02)")
    for nm, f, bw in (("지금(띠 없음)", 1.0, 0.0), ("띠 ±0.005 절반", 0.5, 0.005), ("띠 ±0.01 절반", 0.5, 0.01), ("띠 ±0.02 절반", 0.5, 0.02), ("띠 ±0.01 경사", None, 0.01), ("띠 ±0.02 경사", None, 0.02)):
        vals = []
        for sh in shifts:
            def w(t, f=f, bw=bw, sh=sh):
                a = t["a"] + sh
                if t["gz"] >= t["g"]:
                    return t["vw"]
                x = t["pup2"] - a
                if bw and abs(x) < bw:
                    return t["vw"] * (f if f is not None else (x + bw) / (2 * bw))
                return t["vw"] if x >= 0 else 0.0
            vals.append(stat(series(M, w))["ret"])
            NT[0] += 1
        mid = vals[2:7]
        print("  %-30s " % nm + " ".join("%+7.1f" % v for v in vals) + "   %6.1f       %6.1f" % (max(mid) - min(mid), max(vals) - min(vals)))


# ---------------------------------------------------------------- H8 돈 크기
def size(R):
    M = [t for t in R if "2021" <= t["y"]]
    base = series(M, W0)
    baseN = series(M, W0, nf=0.5)
    sb, sbn = stat(base), stat(baseN)
    print("# H8 돈 크기 — 233740, 2021-01 ~ 2025-06, 계좌 대비 복리. w = min(1, k × (평소 폭 ÷ vol5)^p)")
    line("지금(k 1 · p 1) 낮 층만", sb)
    line("지금 + 밤 B 50%", sbn)
    nbd = [t for t in M if t["nb_today"] and t["night"] is not None]
    print("  밤 B %d밤 평균 %+.2f%%(t %+.1f) · 그 가운데 낮에도 산 날 %d밤 평균 %+.2f%% · 밤 B를 들고 온 아침에 산 날 %d일 평균 %+.2f%%" % (
        len(nbd), st.mean(t["night"] for t in nbd), tstat([t["night"] for t in nbd]), sum(1 for t in nbd if t["go"]), st.mean([t["night"] for t in nbd if t["go"]] or [0]),
        sum(1 for t in M if t["go"] and t["nb_prev"]), st.mean([t["ret"] for t in M if t["go"] and t["nb_prev"]] or [0])))
    print("\n [낮 층만] k × p 표: 합 / 폭 / 합÷폭")
    grid = {}
    for p in (0.0, 0.5, 1.0, 1.5):
        row = []
        for k in (0.6, 0.8, 1.0, 1.25, 1.5, 2.0):
            w = lambda t, k=k, p=p: min(1.0, k * (1.0 / t["vratio"]) ** p) if t["go"] else 0.0
            s = stat(series(M, w))
            grid[(k, p)] = s
            NT[0] += 1
            row.append("%+6.1f/%5.1f/%4.1f" % (s["ret"], s["mdd"], s["calmar"]))
        print("  p %.1f  " % p + "  ".join(row))
    print("        k:   0.6               0.8               1.0               1.25              1.5               2.0")
    # 같은 줄어든 폭(지금의 폭)에서의 합: p마다 k를 찾아서
    print("\n [낮 층만] 폭을 지금(%.2f%%)과 같게 맞춘 k에서의 합" % sb["mdd"])
    for p in (0.0, 0.5, 1.0, 1.5, 2.0):
        lo, hi = 0.05, 6.0
        f = lambda k: stat(series(M, lambda t: min(1.0, k * (1.0 / t["vratio"]) ** p) if t["go"] else 0.0))
        best = None
        for _ in range(30):
            mid = (lo + hi) / 2
            s = f(mid)
            if s["mdd"] < sb["mdd"]:
                hi = mid
            else:
                lo, best = mid, s
        NT[0] += 1
        if best:
            print("  p %.1f  k %.2f  합 %+7.1f%% 폭 %.2f%% 최악 %+.2f | 21~23 %+.1f(%.1f) · 24~25.6 %+.1f(%.1f)%s" % (p, lo, best["ret"], best["mdd"], best["worst"], best["h1"], best["c1"], best["h2"], best["c2"],
                  "  ← 한도 1.0에 막혀 폭이 더 안 커짐" if lo > 5.9 else ""))
    # 다리마다
    print("\n [낮 층만] 다리마다 다른 크기(G = 간격 다리만, pup2 < a)")
    for m in (0.0, 0.5, 1.0, 1.5):
        w = lambda t, m=m: (min(1.0, t["vw"] * (m if t["leg"] == "G" else 1.0)) if t["go"] else 0.0)
        S = series(M, w)
        line("G 다리 × %.1f" % m, stat(S))
    for m in (0.5, 1.5):
        w = lambda t, m=m: (min(1.0, t["vw"] * (m if t["leg"] == "PG" else 1.0)) if t["go"] else 0.0)
        line("PG(둘 다) × %.1f" % m, stat(series(M, w)))
    # 밤 B와 겹치는 날
    print("\n [낮 + 밤 B] 겹치는 날의 크기")
    for m in (0.0, 0.5, 1.0):
        w = lambda t, m=m: (t["vw"] * (m if t["nb_prev"] else 1.0) if t["go"] else 0.0)
        S = series(M, w, nf=0.5)
        line("밤 B를 들고 온 아침의 낮 몫 × %.1f" % m, stat(S))
    for m in (0.0, 0.5, 1.0, 1.5):
        S = series(M, W0, nf=0.5, nfun=lambda t, w, m=m: 0.5 * (m if w > 0 else 1.0))
        line("낮에 산 날의 밤 B 몫 × %.1f" % m, stat(S))
    for nf in (0.0, 0.25, 0.5, 0.75, 1.0):
        line("밤 B %.2f(낮은 지금대로)" % nf, stat(series(M, W0, nf=nf)))
    # 낮 + 밤 B: 같은 폭에서
    print("\n [낮 + 밤 B 50%%] 폭을 지금(%.2f%%)과 같게 맞춘 k에서의 합" % sbn["mdd"])
    for p in (0.0, 0.5, 1.0, 1.5):
        lo, hi, best = 0.05, 6.0, None
        for _ in range(30):
            mid = (lo + hi) / 2
            s = stat(series(M, lambda t: min(1.0, mid * (1.0 / t["vratio"]) ** p) if t["go"] else 0.0, nf=0.5))
            if s["mdd"] < sbn["mdd"]:
                hi = mid
            else:
                lo, best = mid, s
        NT[0] += 1
        if best:
            print("  p %.1f  k %.2f  합 %+7.1f%% 폭 %.2f%% 최악 %+.2f | 21~23 %+.1f(%.1f) · 24~25.6 %+.1f(%.1f)" % (p, lo, best["ret"], best["mdd"], best["worst"], best["h1"], best["c1"], best["h2"], best["c2"]))
    # 남길 후보: p 0.5 · k 1(덜 줄임), p 1.5 · k 1(더 줄임), k 1.25(평소 폭 기준을 느슨하게)
    for cid, k, p in (("size_p05", 1.0, 0.5), ("size_p15", 1.0, 1.5), ("size_k125", 1.25, 1.0), ("size_k08", 0.8, 1.0), ("size_flat", 1.0, 0.0)):
        save(cid, base, series(M, lambda t, k=k, p=p: min(1.0, k * (1.0 / t["vratio"]) ** p) if t["go"] else 0.0))


# ---------------------------------------------------------------- H4b 전날 외국인 수급
def flow(R):
    M = [t for t in R if "2021" <= t["y"]]
    O = [t for t in R if t["y"] <= "2020"]
    base, baseO = series(M, W0), series(O, W0)
    for t in R:
        t["fz"] = (t["f_foreign"] + t["fut_foreign"]) / 2 if t["f_foreign"] is not None and t["fut_foreign"] is not None else None
    print("# H4b 전날 외국인 수급 — 산 날 안에서(산 값 대비 %), 그리고 낮 몫을 줄였을 때(계좌 대비 복리)")
    for var, lab in (("fz", "현물 + 선물"), ("f_foreign", "현물만"), ("fut_foreign", "선물만")):
        for c in (-1.0, -0.5, 0.0):
            for S, nm in ((M, "본 2021 ~ 25.6"), (O, "옛 2019 ~ 20")):
                G = [t for t in S if t["go"] and t[var] is not None]
                lo, hi = [t["ret"] for t in G if t[var] < c], [t["ret"] for t in G if t[var] >= c]
                NT[0] += 1
                if len(lo) >= 3 and len(hi) >= 3:
                    print("  %-10s < %+.1f  %-14s 아래 %3d일 %+6.2f%%(이김 %2.0f%%) · 위 %3d일 %+6.2f%%(이김 %2.0f%%) · 차이 t %+5.1f" % (
                        lab, c, nm, len(lo), st.mean(lo), 100 * sum(v > 0 for v in lo) / len(lo), len(hi), st.mean(hi), 100 * sum(v > 0 for v in hi) / len(hi), welch(lo, hi)))
    print("\n 낮 몫을 줄였을 때(본 기간 2021 ~ 2025-06 / 옛 기간 2019 ~ 2020)")
    line("지금 규칙(본)", stat(base))
    so = stat(baseO, "20190101", "20201231")
    print("  지금 규칙(옛)  합 %+.1f%% 폭 %.1f%% 최악 %+.2f 든 날 %d" % (so["ret"], so["mdd"], so["worst"], so["n"]))
    for var in ("fz", "f_foreign", "fut_foreign"):
        for c in (-1.0, -0.5, 0.0):
            for m in (0.0, 0.5):
                w = lambda t, var=var, c=c, m=m: (t["vw"] * (m if (t[var] is not None and t[var] < c) else 1.0) if t["go"] else 0.0)
                S, S2 = series(M, w), series(O, w)
                s, s2 = stat(S), stat(S2, "20190101", "20201231")
                n, dsum, dt = paired(base, S)
                line("%s < %+.1f → × %.1f" % (var, c, m), s)
                print("      바뀐 날 %d · 차이 합 %+.1f%%p(t %+.1f) | 옛 기간: 합 %+.1f → %+.1f%%, 폭 %.1f → %.1f%%" % (n, dsum, dt, so["ret"], s2["ret"], so["mdd"], s2["mdd"]))
                if var == "fz" and c == -0.5:
                    save("flow_fz05_x%s" % ("0" if m == 0 else "half"), base, S)
                    save("flow_fz05_x%s_old" % ("0" if m == 0 else "half"), baseO, S2, "20190101", "20201231")
    proxy()


def proxy():
    """지수 대용 2008 ~ 2018(코스닥 지수 2배, 판단은 지수로 만든 값 p ≥ 0.58)의 산 날에서 같은 방향인가. 선물 수급은 2010-12부터."""
    with open(os.path.join(DATA, "longrun_w5.json"), encoding="utf-8") as f:
        L = json.load(f)["days"]
    F = lambda x: float(x) if x not in ("", None) else float("nan")

    def rd(name):
        with open(os.path.join(DATA, "newinfo", "flow", name + ".csv"), encoding="utf-8") as f:
            return {r["date"]: F(r["foreign"]) for r in csv.DictReader(f) if r["date"] <= "20181231"}
    K, U = rd("KOSDAQ"), rd("FUT")
    with open(os.path.join(DATA, "newinfo", "program", "day_KOSDAQ.csv"), encoding="utf-8") as f:
        PG = {r["date"]: F(r["nonarb"]) for r in csv.DictReader(f) if r["date"] <= "20181231"}

    def z(X, ks, d, n=60):
        j = bisect.bisect_left(ks, d) - 1
        if j < n:
            return None
        w = [X[k] for k in ks[j - n + 1:j + 1] if X[k] == X[k]]
        sd = st.pstdev(w) if len(w) > 10 else 0
        return X[ks[j]] / sd if sd and X[ks[j]] == X[ks[j]] else None
    kk, uk, pk = sorted(K), sorted(k for k in U if k >= "20101222"), sorted(PG)
    G = []
    for d in sorted(L):
        if not "20080101" <= d <= "20181231":
            continue
        t = L[d]
        if t.get("p") is None or t["p"] < 0.58 or t.get("day2") is None:
            continue
        G.append({"d": d, "ret": t["day2"], "zf": z(K, kk, d), "zu": z(U, uk, d) if d >= "20110401" else None, "zp": z(PG, pk, d)})
    print("\n# 지수 대용 2008 ~ 2018(코스닥 지수 2배, p ≥ 0.58인 날 %d일, 평균 %+.2f%%, 이김 %.0f%%)" % (len(G), st.mean(g["ret"] for g in G), 100 * sum(g["ret"] > 0 for g in G) / len(G)))
    for var, lab in (("zf", "현물 외국인"), ("zu", "선물 외국인(2011-04 ~)"), ("zp", "프로그램 비차익"), ("fz", "현물 + 선물(2011-04 ~)")):
        for g in G:
            g["fz"] = (g["zf"] + g["zu"]) / 2 if g["zf"] is not None and g["zu"] is not None else None
        for c in (-1.0, -0.5, 0.0):
            S = [g for g in G if g[var] is not None]
            lo, hi = [g["ret"] for g in S if g[var] < c], [g["ret"] for g in S if g[var] >= c]
            NT[0] += 1
            if len(lo) >= 3 and len(hi) >= 3:
                print("  %-22s < %+.1f  아래 %3d일 %+6.2f%%(이김 %2.0f%%) · 위 %3d일 %+6.2f%%(이김 %2.0f%%) · 차이 t %+5.1f" % (
                    lab, c, len(lo), st.mean(lo), 100 * sum(v > 0 for v in lo) / len(lo), len(hi), st.mean(hi), 100 * sum(v > 0 for v in hi) / len(hi), welch(lo, hi)))
        S = sorted((g for g in G if g[var] is not None), key=lambda g: g[var])
        n = len(S) // 3
        if n >= 5:
            a, b, c3 = S[:n], S[n:2 * n], S[2 * n:]
            print("  %-22s 삼분위  아래 %+.2f%% · 가운데 %+.2f%% · 위 %+.2f%% (각 %d일, 위 대 아래 t %+.1f)" % (lab, st.mean(g["ret"] for g in a), st.mean(g["ret"] for g in b), st.mean(g["ret"] for g in c3), n,
                  welch([g["ret"] for g in c3], [g["ret"] for g in a])))
    ys = {}
    for g in G:
        if g["zf"] is not None:
            ys.setdefault(g["d"][:4], [[], []])[0 if g["zf"] < -0.5 else 1].append(g["ret"])
    print("  해마다(현물 외국인 z < −0.5 / 그 밖): " + " · ".join("%s %+.2f(%d)/%+.2f(%d)" % (y, st.mean(v[0]) if v[0] else 0, len(v[0]), st.mean(v[1]) if v[1] else 0, len(v[1])) for y, v in sorted(ys.items())))


def main():
    R = load()
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("band", "all"):
        band(R)
    if what in ("size", "all"):
        size(R)
    if what in ("flow", "all"):
        flow(R)
    print("\n시험 수: %d" % NT[0])


if __name__ == "__main__":
    main()
