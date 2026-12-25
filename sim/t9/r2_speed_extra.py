"""팀 9 둘째 바퀴 · speed 갈래: 덧붙인 측정 셋(모두 재기만 한다. 주문 없음, 있던 파일은 읽기만).

  python3 -m sim.t9.r2_speed_extra

1) 종목별 · 다리별로 잰 '첫 1분의 오름 ÷ vol5'(코스닥 · 반도체 다섯)를 넣어 해마다의 a · g를 다시 고르면(그 앞의 해만, ~ 2025-06-30) — 결과를 본 뒤에 더한 확인(등록부의 '본 뒤' 절)
2) 두 판단 종목 가운데 하나가 09:02에 연 사는 날(찾는 기간 ~ 2026-06-30): 둘 다 연 뒤에 사면 얼마였나
3) 틱 사는 날: 판정 뒤 60초 안에 '시가' 지정가가 채워졌는가와 그날의 9시 1분 값
"""
import csv
import json
import os
import statistics as st
import types

from sim.t9 import r2_speed_measure as MS
from sim.t9 import r2_speed_recost as RC2

BASKET = ["233740", "229200", "091160", "232080", "091230"]
FIND_MIN = "20260630"
L = []


def P(s=""):
    print(s)
    L.append(s)


def legk(code, until):
    FB = MS.first_bars(code)
    days = sorted(d for d in FB if d <= until)
    leg = MS.legs_of(days)
    out = {}
    for name, sel in (("P", ("P",)), ("G", ("G", "PG")), ("all", ("P", "G", "PG"))):
        ds = [d for d in days if leg[d] in sel and MS.vol5_of(code, d)]
        c1 = [(FB[d][1][3] / FB[d][1][0] - 1) * 100 for d in ds]
        out[name] = (st.mean(c1) / st.mean(MS.vol5_of(code, d) for d in ds), len(ds), st.mean(c1))
    return out


def part1():
    P("1) 종목별 · 다리별 비용으로 해마다의 a · g 다시 고르기(본 뒤에 더한 확인) — 사는 값 = 시가 × (1 + (k × vol5 + 1칸)%), 찾는 기간 2022-01 ~ 2025-06-30, 낮 층만 · 복리")
    K = {u: {c: legk(c, u) for c in BASKET} for u in (FIND_MIN, "99999999")}
    for u in K:
        P("  비용을 잰 1분봉 사는 날: ~ %s" % u)
        for c in BASKET:
            P("    %s %s" % (c, " · ".join("%s k %+.4f(%d일, 첫 1분 %+.3f%%)" % (((n if n != "G" else "G+PG"),) + K[u][c][n]) for n in ("P", "G", "all"))))
    M = RC2.Mat()

    def ret_code(self, c, d, k, n=0.5):
        kk = k[c] if isinstance(k, dict) else k
        return self.raw[c][d] - kk * self.v5[c][d] - RC2.tk_pct(self.o[c][d], n)
    M.ret = types.MethodType(ret_code, M)
    show = lambda pk: " ".join("%s %.2f·%s" % (y[2:], v["a"], ("%.1f" % v["g"]) if v["g"] < 90 else "안씀") for y, v in sorted(pk.items()))
    for u in K:
        for nm, kf in (("종목별 · 다리별", lambda d, g, u=u: {c: K[u][c]["G" if g else "P"][0] for c in BASKET}),
                       ("종목별 · 다리 안 가름", lambda d, g, u=u: {c: K[u][c]["all"][0] for c in BASKET})):
            pk = M.pick(kf, 1.0)
            prm = dict(M.plan0)
            prm.update({y: {"a": v["a"], "g": v["g"], "n": -1} for y, v in pk.items()})
            res = []
            for c, f in (("233740", 1.0), ("229200", 0.7)):
                r0, r1 = M.rows(c, f, M.plan0, kf, 1.0), M.rows(c, f, prm, kf, 1.0)
                res.append("%s %+.1f → %+.1f%%(%d → %d일)" % (c, RC2.comp(r0), RC2.comp(r1), sum(1 for r in r0 if r[2]), sum(1 for r in r1 if r[2])))
            P("  [비용 ~ %s] %-12s 고른 값: %s | a · g 그대로 → 다시 고름: %s" % (u, nm, show(pk), " · ".join(res)))
    P("  (지금 rethink.json: %s)" % show({y: v for y, v in M.plan0.items() if y <= "2025"}))


def bars(code, upto="0910"):
    R = {}
    with open(os.path.join(MS.DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if d <= FIND_MIN and r["tm"][8:12] <= upto:
                R.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])))
    return {d: sorted(v) for d, v in R.items()}


def part2():
    P("\n2) 두 판단 종목 가운데 하나가 09:02에 연 사는 날(찾는 기간 ~ %s) — '둘 다 연 봉'의 종가 + 1칸에 사면(그 종목의 시가 대비 %%)" % FIND_MIN)
    B = {c: bars(c) for c in ("233740", "122630", "229200")}
    leg = MS.legs_of(sorted(B["233740"]))
    rows = []
    for d in sorted(B["233740"]):
        if leg[d] == "?" or d not in B["122630"]:
            continue
        t2, tk_ = B["233740"][d][0][0], B["122630"][d][0][0]
        if t2 == "0900" and tk_ == "0900":
            continue
        tj = max(t2, tk_)
        out = []
        for nm in ("233740", "229200"):
            b = B[nm][d]
            o = b[0][1]
            tk = 5 if o >= 2000 else 1
            cj = [x for x in b if x[0] == tj]
            model = 0.027 * MS.vol5_of(nm, d) + 0.5 * tk / o * 100
            out.append((((b[0][4] + tk) / o - 1) * 100, ((cj[0][4] + tk) / o - 1) * 100 if cj else None, model))
        rows.append(out)
        P("  %s %-2s 233740 첫 봉 %s · 122630 첫 봉 %s | %s" % (d, leg[d], t2, tk_, " | ".join("%s 첫 봉 끝 %+.2f · 둘 다 연 봉 끝 %s · 모델 %+.2f" % (nm, a, ("%+.2f" % l) if l is not None else "-", m) for nm, (a, l, m) in zip(("233740", "229200"), out))))
    for i, nm in enumerate(("233740", "229200")):
        v = [r[i][1] - r[i][2] for r in rows if r[i][1] is not None]
        w = [r[i][1] - r[i][0] for r in rows if r[i][1] is not None]
        P("  %s: 늦게 산 값 − 모델 평균 %+.3f%%p(%d일) · 늦게 산 값 − 첫 봉 끝 %+.3f%%p" % (nm, st.mean(v), len(v), st.mean(w)))


def part3():
    p = os.path.join(MS.OUT, "ticks_rows.json")
    if not os.path.exists(p):
        return
    J = json.load(open(p, encoding="utf-8"))
    P("\n3) 틱 사는 날(233740): 판정 뒤 60초 안에 지정가가 한 칸 넘게 지나갔는가 · 그날의 9시 1분 시장가 · 판정 + 1초(+1칸)")
    for r in J["rows"]["233740"]:
        if r["leg"] != "?" and r.get("lim"):
            P("  %s %-2s 시가 지정가 %s · 시가 + 1칸 %s · 9시 1분 시장가 %+.2f%% · 판정 + 1초 %+.2f%%" % (
                r["d"], r["leg"], "체결" if r["lim"]["0"][1] else "못 삼", "체결" if r["lim"]["1"][1] else "못 삼", r["p1m"], r["dec"]["1"]["p1"]))


if __name__ == "__main__":
    part1()
    part2()
    part3()
    with open(os.path.join(MS.OUT, "extra_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
