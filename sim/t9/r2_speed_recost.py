"""팀 9 둘째 바퀴 · speed 갈래: 사는 값의 가정(늦게 사는 비용)을 바꿔 다시 셈하기(M-B · M-D). 주문 없음. 규칙을 고르지 않는다.

등록부: collect/data/team9/r2_speed/registry.md. sim/rethink.py · sim/recal.py · sim/day_strats/t5_final.py는 읽기만 한다(값을 바꿔 넣는 것은 이 프로세스의 메모리 안에서만).

  python3 -m sim.t9.r2_speed_recost plan                 계수별 해마다의 a · g(2021 ~ 2025: 그 앞의 해만으로 고름)와 찾는 기간(2022-01 ~ 2025-06-30)의 합
  T5_ROLE=verify python3 -m sim.t9.r2_speed_recost five  5년 합(2022-01-03 ~ 2026-12-21)을 계수만 바꿔 다시 셈(사는 날 · a · g · 넣는 돈은 rethink.json 그대로)
  python3 -m sim.t9.r2_speed_recost --from 20220103 --to 20250630 --csv 파일 [--code 233740] [--k 0.0135 --ticks 1.0]
        run(a, b): [(날, base, cand)] 계좌 대비 % — base = 지금 모델(0.027 × vol5 + 반 칸), cand = k × vol5 + ticks칸으로 산 것(낮 층만, 넣는 돈은 출렁임에 맞춤)

비용의 꼴: 사는 값 = 시가 × (1 + (k × vol5 + n칸)%). 지금 모델은 k 0.027 · n 0.5.
  실제 9시 1분 시장가  k = 첫 1분의 오름 ÷ vol5(1분봉 사는 날 64일로 잰 값), n 1
  판정 직후           k = β × 위의 값(β = 판정 때까지 첫 1분 오름의 몇 할이 지나갔나. 틱 23일: δ 1초 0.50 · δ 6초 0.59), n 1
"""
import argparse
import csv
import json
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "r2_speed")
FIND_DAY = "20250630"
K_GRID = (0.0, 0.005, 0.010, 0.015, 0.020, 0.027, 0.035, 0.045, 0.0675)
BETA = {1: 0.50, 6: 0.59}                    # r2_speed_measure ticks → 233740 모든 날 23일(늦게 연 하루 뺌)의 원점 회귀. 구간 0.35 ~ 0.68 · 0.44 ~ 0.72


def tk_pct(o, n):
    return n * (5 if o >= 2000 else 1) / o * 100


def measured():
    """1분봉 사는 날로 잰 '첫 1분의 오름 ÷ vol5' (종목 · 다리) → {code: {grp: (k, lo, hi, n)}}. mins_rows.json은 r2_speed_measure mins가 만든다."""
    J = json.load(open(os.path.join(OUT, "mins_rows.json"), encoding="utf-8"))
    out = {}
    for c, rows in J.items():
        out[c] = {}
        for name, sel in (("all", lambda r: r["leg"] != "?"), ("P", lambda r: r["leg"] == "P"), ("GPG", lambda r: r["leg"] in ("G", "PG"))):
            G = [r for r in rows if sel(r)]
            k = st.mean(r["c1"] for r in G) / st.mean(r["v5"] for r in G)
            R = random.Random(7)
            ks = []
            for _ in range(4000):
                S = [R.choice(G) for _ in G]
                ks.append(st.mean(r["c1"] for r in S) / st.mean(r["v5"] for r in S))
            ks.sort()
            out[c][name] = (k, ks[100], ks[3900], len(G))
    return out


# ---------------------------------------------------------------- 낮 층만(sim.rethink와 같은 셈)
class Mat:
    def __init__(self):
        from sim import recal as RC, rethink as RT
        self.RC, self.RT = RC, RT
        self.P, self.days, self.gz, self.day0, self.night, self.vol5, self.above = RT.material()
        self.raw, self.v5, self.o = {}, {}, {}
        for c in RT.SHOW:
            D = RC.load(c)
            ds = sorted(D)
            self.raw[c], self.v5[c], self.o[c] = {}, {}, {}
            for j, d in enumerate(ds):
                o, _, _, cl = D[d]
                if o <= 0:
                    continue
                prev = ds[max(0, j - 5):j]
                self.v5[c][d] = st.mean((D[q][1] - D[q][2]) / D[q][0] * 100 for q in prev) if prev else 3.0
                self.raw[c][d] = (cl / o - 1) * 100 - RC.FEE2
                self.o[c][d] = o
        self.plan0 = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]

    def ret(self, c, d, k, n=0.5):
        """그날 낮 한 단위 %(rethink와 같은 꼴: 등락 − 수수료 − 늦게 사는 비용)."""
        return self.raw[c][d] - k * self.v5[c][d] - tk_pct(self.o[c][d], n)

    def check(self):
        bad = 0
        for c in self.RT.SHOW:
            for d in self.day0[c]:
                if abs(self.ret(c, d, 0.027) - self.day0[c][d]) > 1e-9:
                    bad += 1
        return bad

    def pick(self, kf, n=0.5, until=FIND_DAY):
        """sim.rethink.plan의 B와 같은 고르기(이웃 3 × 3 평균의 꼭대기). kf(d, gz ≥ g인가) → 그날의 계수. until까지의 날만 쓴다."""
        RT, RC = self.RT, self.RC
        days = [d for d in self.days if d <= until]
        years = sorted({d[:4] for d in days})
        out = {}
        for y in years:
            prev = [q for q in years if q < y]
            if len(prev) < RC.MIN_YEARS:
                continue
            tr = [d for d in days if d[:4] in prev]
            S = {}
            for a in RT.GRID_A:
                for g in RT.GRID_G:
                    s = 0.0
                    for d in tr:
                        isg = self.gz[d] >= g
                        if self.P[d]["pup2"] >= a or isg:
                            v = [self.ret(c, d, kf(d, isg), n) for c in RC.BASKET if d in self.raw[c]]
                            s += st.mean(v)
                    S[(a, g)] = s

            def smooth(i, j):
                v = [S[(RT.GRID_A[ii], RT.GRID_G[jj])] for ii in (i - 1, i, i + 1) for jj in (j - 1, j, j + 1) if 0 <= ii < len(RT.GRID_A) and 0 <= jj < len(RT.GRID_G)]
                return sum(v) / len(v)
            bi, bj = max(((i, j) for i in range(len(RT.GRID_A)) for j in range(len(RT.GRID_G))), key=lambda q: (round(smooth(*q), 9), -RT.GRID_A[q[0]], -RT.GRID_G[q[1]]))
            out[y] = {"a": RT.GRID_A[bi], "g": RT.GRID_G[bj]}
        return out

    def rows(self, c, f, prm, kf, n=0.5, a="20220101", b=FIND_DAY):
        """[(날, 계좌 %)] — 낮 층만, 넣는 돈은 출렁임에 맞춤(rethink.run의 vt=True와 같음)."""
        RT, RC = self.RT, self.RC
        ds = [d for d in self.days if a <= d <= b and d in self.raw[c]]
        W = dict(zip(ds, RT.vol_weights(ds, RC.load(c))))
        out = []
        for d in ds:
            p = prm.get(d[:4])
            if p is None:
                continue
            isg = self.gz[d] >= p["g"]
            go = self.P[d]["pup2"] >= p["a"] or isg
            out.append((d, f * (W.get(d) or 1.0) * self.ret(c, d, kf(d, isg), n) if go else 0.0, go))
        return out


def comp(rows):
    e = 1.0
    for r in rows:
        e *= 1 + r[1] / 100
    return (e - 1) * 100


def plan_main():
    L = []

    def P(s=""):
        print(s)
        L.append(s)

    M = Mat()
    P("M-D ① · ② 계수를 바꿔 해마다의 a · g를 다시 고르고(그 앞의 해만) 찾는 기간(2022-01 ~ %s)의 낮 층 합을 셈 — 낮 층만(밤 B 없음), 복리" % FIND_DAY)
    P("  맞대기: 계수 0.027로 다시 만든 낮 손익이 sim.rethink의 것과 다른 칸 %d개" % M.check())
    ms = measured()
    P("  잰 값(1분봉 사는 날, 첫 1분의 오름 ÷ vol5): " + " · ".join("%s 전체 %+.4f [%+.4f ~ %+.4f] / P %+.4f / G+PG %+.4f" % (c, ms[c]["all"][0], ms[c]["all"][1], ms[c]["all"][2], ms[c]["P"][0], ms[c]["GPG"][0]) for c in ("233740", "229200")))
    base = {c: M.rows(c, f, M.plan0, lambda d, g: 0.027) for c, f in (("233740", 1.0), ("229200", 0.7))}
    P("  지금(계수 0.027 · 반 칸, rethink.json의 a · g): 233740 %+.1f%% · 229200(70%%) %+.1f%% · 사는 날 %d일" % (comp(base["233740"]), comp(base["229200"]), sum(1 for r in base["233740"] if r[2])))
    P("\n  %-34s | 2021 ~ 2025년에 고른 a · g%s | 233740 합(a·g 그대로 / 다시 고름) | 229200 70%% 합(그대로 / 다시 고름)" % ("사는 값의 가정", " " * 30))
    k233, k229 = ms["233740"], ms["229200"]
    scen = [("계수 %.4f · 반 칸%s" % (k, " ← 지금" if k == 0.027 else ""), (lambda d, g, k=k: k), 0.5) for k in K_GRID]
    kc = k233["all"][0]
    scen += [
        ("실제 9시 1분 시장가(k %.4f · 1칸)" % kc, (lambda d, g: kc), 1.0),
        ("  구간 아래(k %.4f · 1칸)" % k233["all"][1], (lambda d, g: k233["all"][1]), 1.0),
        ("  구간 위(k %.4f · 1칸)" % k233["all"][2], (lambda d, g: k233["all"][2]), 1.0),
        ("다리별 실제(P %.4f / G+PG %.4f · 1칸)" % (k233["P"][0], k233["GPG"][0]), (lambda d, g: k233["GPG"][0] if g else k233["P"][0]), 1.0),
        ("다리별, 229200의 값(P %.4f / G+PG %.4f)" % (k229["P"][0], k229["GPG"][0]), (lambda d, g: k229["GPG"][0] if g else k229["P"][0]), 1.0),
        ("판정 직후 δ 1초(k %.4f · 1칸)" % (BETA[1] * kc), (lambda d, g: BETA[1] * kc), 1.0),
        ("판정 직후 δ 6초(k %.4f · 1칸)" % (BETA[6] * kc), (lambda d, g: BETA[6] * kc), 1.0),
        ("판정 직후 δ 1초, 다리별", (lambda d, g: BETA[1] * (k233["GPG"][0] if g else k233["P"][0])), 1.0),
        ("판정 직후 δ 6초, 다리별", (lambda d, g: BETA[6] * (k233["GPG"][0] if g else k233["P"][0])), 1.0),
        ("시가 단일가 그대로(k 0 · 0칸, 닿을 수 없는 위 끝)", (lambda d, g: 0.0), 0.0),
    ]
    res = []
    for name, kf, n in scen:
        pk = M.pick(kf, n)
        prm = dict(M.plan0)
        prm.update({y: {"a": v["a"], "g": v["g"], "n": -1} for y, v in pk.items()})
        s1 = {c: (comp(M.rows(c, f, M.plan0, kf, n)), comp(M.rows(c, f, prm, kf, n)), sum(1 for r in M.rows(c, f, prm, kf, n) if r[2])) for c, f in (("233740", 1.0), ("229200", 0.7))}
        same = all(pk[y]["a"] == M.plan0[y]["a"] and pk[y]["g"] == M.plan0[y]["g"] for y in pk)
        P("  %-34s | %s%s | %+7.1f / %+7.1f (%d일) | %+6.1f / %+6.1f" % (
            name, " ".join("%s %.2f·%s" % (y[2:], v["a"], ("%.1f" % v["g"]) if v["g"] < 90 else "안씀") for y, v in sorted(pk.items())), "  (지금과 같음)" if same else "  (바뀜)",
            s1["233740"][0], s1["233740"][1], s1["233740"][2], s1["229200"][0], s1["229200"][1]))
        res.append({"name": name, "pick": pk, "same": same, "sum": s1})
    P("  (rethink.json: " + " ".join("%s %.2f·%s" % (y[2:], v["a"], ("%.1f" % v["g"]) if v["g"] < 90 else "안씀") for y, v in sorted(M.plan0.items()) if y <= "2025") + ")")
    with open(os.path.join(OUT, "plan_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.join(OUT, "plan_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)


# ---------------------------------------------------------------- 5년 합(추천 구성: 낮 + 밤 B + CD), 계수만 바꿔 다시 셈
def five_main():
    if os.environ.get("T5_ROLE") != "verify":
        print("T5_ROLE=verify로 돌린다(5년 합은 잠근 기간을 지난다. 규칙 · 사는 날은 그대로 두고 비용 계수만 바꾸는 다시 셈이다)")
        return 2
    sys.path.insert(0, os.path.join(ROOT, "sim", "day_strats"))
    import t5_final as F
    from sim import t5lib as T
    from sim.t9 import entry_lib as EL
    L = []

    def P(s=""):
        print(s)
        L.append(s)

    ms = measured()
    A, B = "20220101", "20261221"

    def v5map(code):
        rng, out = [], {}
        for r in T.etfday(code):
            if len(rng) >= 5:
                out[r[0]] = (st.mean(rng[-5:]), r[1])
            rng.append((r[2] - r[3]) / r[1] * 100)
        return out

    def total(kind, code, kf, n, add=0.0, a=A, b=B, **over):
        U0 = F.units(code, 1.0)
        V = v5map(code)
        leg = EL.legs_of(sorted(U0))
        U = {}
        for d, u in U0.items():
            u2 = dict(u)
            if d in V and u.get("go"):
                v5, o = V[d]
                old = 1 + (0.027 * v5 + tk_pct(o, 0.5)) / 100
                new = 1 + (kf(d, leg.get(d) in ("G", "PG")) * v5 + tk_pct(o, n) + add) / 100
                u2["day"] = ((1 + u["day"] / 100) * old / new - 1) * 100
            U[d] = u2
        keep = F._U.get((code, 1.0))
        F._U[(code, 1.0)] = U
        try:
            info = {}
            R = F.daily(kind, a=a, b=b, info=info, **over)
        finally:
            F._U[(code, 1.0)] = keep
        e, pk, dd = 1.0, 1.0, 0.0
        for d in sorted(R):
            e *= 1 + R[d] / 100
            pk = max(pk, e)
            dd = min(dd, (e / pk - 1) * 100)
        return (e - 1) * 100, dd, info.get("낮"), R

    conf = {"gen": ("233740", dict(nf=0.5)), "pen": ("229200", dict(nf=0.5, rest=False))}
    P("M-B · M-D ③ 5년 합(%s ~ %s, 추천 구성: 일반 233740 낮 + 밤 B 50%% / 퇴직연금 229200 70%% + 밤 B 50%% + CD 30%%)" % (A, B))
    P("  사는 날 · a · g · 넣는 돈은 rethink.json 그대로. 낮 층의 사는 값만 바꿔 다시 셈(규칙을 고르지 않음). 사는 값 = 시가 × (1 + (k × vol5 + n칸 + 더한 값)%)")
    k233, k229 = ms["233740"], ms["229200"]
    for kind in ("gen", "pen"):
        code, over = conf[kind]
        km = ms[code]
        kc = km["all"][0]
        base = total(kind, code, lambda d, g: 0.027, 0.5, **over)
        P("\n  [%s %s] 지금(k 0.027 · 반 칸): %+.1f%% · 폭 %.1f%% · 낮에 산 날 %s일" % ("일반" if kind == "gen" else "퇴직연금", code, base[0], base[1], base[2]))
        P("  %-46s | 5년 합   차이    폭" % "사는 값의 가정")
        scen = [("계수 %.4f · 반 칸" % k, (lambda d, g, k=k: k), 0.5, 0.0) for k in K_GRID if k != 0.027]
        scen += [
            ("실제 9시 1분 시장가(k %.4f · 1칸, 64일로 잰 값)" % kc, (lambda d, g: kc), 1.0, 0.0),
            ("  구간 아래(k %.4f)" % km["all"][1], (lambda d, g: km["all"][1]), 1.0, 0.0),
            ("  구간 위(k %.4f)" % km["all"][2], (lambda d, g: km["all"][2]), 1.0, 0.0),
            ("다리별 실제(P %.4f / G+PG %.4f · 1칸)" % (km["P"][0], km["GPG"][0]), (lambda d, g: km["GPG"][0] if g else km["P"][0]), 1.0, 0.0),
            ("판정 직후 δ 1초(k %.4f · 1칸)" % (BETA[1] * kc), (lambda d, g: BETA[1] * kc), 1.0, 0.0),
            ("판정 직후 δ 6초(k %.4f · 1칸)" % (BETA[6] * kc), (lambda d, g: BETA[6] * kc), 1.0, 0.0),
            ("  판정 직후, β 구간 아래 0.35 × k 구간 아래", (lambda d, g: 0.35 * km["all"][1]), 1.0, 0.0),
            ("  판정 직후, β 구간 위 0.72 × k 구간 위", (lambda d, g: 0.72 * km["all"][2]), 1.0, 0.0),
            ("판정 직후 δ 1초, 다리별", (lambda d, g: BETA[1] * (km["GPG"][0] if g else km["P"][0])), 1.0, 0.0),
            ("판정 직후 δ 6초, 다리별", (lambda d, g: BETA[6] * (km["GPG"][0] if g else km["P"][0])), 1.0, 0.0),
            ("시가 + 1칸(시가가 찍힌 직후, 지수는 어림)", (lambda d, g: 0.0), 1.0, 0.0),
            ("시가 단일가 그대로(k 0 · 0칸, 위 끝)", (lambda d, g: 0.0), 0.0, 0.0),
            ("지금 모델 + 0.10% 더 줌(늦은 손 주문)", (lambda d, g: 0.027), 0.5, 0.10),
            ("지금 모델 + 0.20% 더 줌", (lambda d, g: 0.027), 0.5, 0.20),
            ("지금 모델 + 0.30% 더 줌", (lambda d, g: 0.027), 0.5, 0.30),
        ]
        for name, kf, n, add in scen:
            t = total(kind, code, kf, n, add, **over)
            P("  %-46s | %+7.1f  %+6.1f  %5.1f" % (name, t[0], t[0] - base[0], t[1]))
        # 찾는 기간만(같은 구성)
        b2 = total(kind, code, lambda d, g: 0.027, 0.5, b=FIND_DAY, **over)
        t2 = total(kind, code, (lambda d, g: kc), 1.0, b=FIND_DAY, **over)
        t3 = total(kind, code, (lambda d, g: BETA[1] * kc), 1.0, b=FIND_DAY, **over)
        t4 = total(kind, code, (lambda d, g: BETA[6] * kc), 1.0, b=FIND_DAY, **over)
        P("  찾는 기간(%s ~ %s)만: 지금 %+.1f%% · 실제 9시 1분 %+.1f%% · 판정 직후 δ 1초 %+.1f%% · δ 6초 %+.1f%%" % (A, FIND_DAY, b2[0], t2[0], t3[0], t4[0]))
    with open(os.path.join(OUT, "five_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return 0


# ---------------------------------------------------------------- 아무 기간에나: run(a, b)
def run(a, b, code="233740", frac=None, k=None, ticks=1.0):
    """[(날, base, cand)] 계좌 대비 % — 낮 층만. base = 지금 모델(0.027 · 반 칸), cand = k × vol5 + ticks칸.
    k를 주지 않으면 '판정 직후 δ 1초'의 값(β 0.50 × 1분봉 사는 날로 잰 첫 1분의 오름 ÷ vol5)."""
    M = Mat()
    frac = (0.7 if code == "229200" else 1.0) if frac is None else frac
    if k is None:
        k = BETA[1] * measured()[code]["all"][0]
    B0 = M.rows(code, frac, M.plan0, lambda d, g: 0.027, 0.5, a=a, b=b)
    C = M.rows(code, frac, M.plan0, lambda d, g: k, ticks, a=a, b=b)
    return [(x[0], x[1], y[1]) for x, y in zip(B0, C) if x[2]]


def main():
    os.makedirs(OUT, exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] == "plan":
        return plan_main()
    if len(sys.argv) > 1 and sys.argv[1] == "five":
        return five_main()
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", default="20220103")
    ap.add_argument("--to", dest="b", default=FIND_DAY)
    ap.add_argument("--code", default="233740")
    ap.add_argument("--k", type=float, default=None)
    ap.add_argument("--ticks", type=float, default=1.0)
    ap.add_argument("--csv")
    g = ap.parse_args()
    R = run(g.a, g.b, g.code, k=g.k, ticks=g.ticks)
    print("%s %s ~ %s: 사는 날 %d일 · base 합 %+.2f%% · cand 합 %+.2f%% (단순 합, 계좌 대비)" % (g.code, g.a, g.b, len(R), sum(r[1] for r in R), sum(r[2] for r in R)))
    if g.csv:
        with open(g.csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for d, x, y in R:
                w.writerow([d, "%.4f" % x, "%.4f" % y])


if __name__ == "__main__":
    sys.exit(main())
