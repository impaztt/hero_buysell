"""팀 9 셋째 바퀴 · flow 묶음 반박자 — (가) 코드 점검 · (나) 선 3 · 4 · 5 · 6. 주문 없음 · 읽기만 · 키움을 부르지 않음.

  python3 -m sim.t9.r3_flow_refute_run [--evaljson 시험대가 낸 base_cal2의 날마다 값(json)]
"""
import argparse
import json
import os
import statistics as st

from sim.t9 import r3_flow_refute_lib as L

A, B = L.LOCK_A, L.LOCK_B


def frozen_flag(F, n=60, lag=1, wk=0.5, thr=-0.5):
    def f(d):
        z = F.fz(d, n=n, lag=lag, wk=wk)
        return z is not None and z < thr
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evaljson")
    g = ap.parse_args()
    F = L.Flow(B)
    D = L.Day("233740", 1.0, B)
    R = D.rows(A, B)
    T = L.apply(R, frozen_flag(F))
    S = L.summ(T)

    print("[가-1] 일봉 두 곳(long/ · etf/)이 겹치는 날에 같은가")
    for code in ("233740", "229200", "233160", "122630"):
        try:
            x, y = L.bars(code, B, "long"), L.bars(code, B, "etf")
        except OSError:
            print("  %s: 한쪽이 없다" % code)
            continue
        both = sorted(set(x) & set(y))
        bad = [d for d in both if max(abs(p - q) / q for p, q in zip(x[d], y[d])) > 1e-6]
        lk = [d for d in bad if A <= d <= B]
        print("  %s: 겹친 날 %d · 값이 다른 날 %d(잠근 기간 %d)%s" % (code, len(both), len(bad), len(lk), " 예: %s long %s / etf %s" % (bad[-1], x[bad[-1]], y[bad[-1]]) if bad else ""))

    print("[가-2] 수급 파일의 날짜: 일봉의 거래일과 같은가 · 그날 아침에 쓴 줄이 앞 거래일인가(2019-01 ~ 2026-12, 모든 거래일)")
    for name in ("KOSDAQ", "FUT"):
        X, ks = F.series(name, "foreign")
        bd = [d for d in D.d if "20190101" <= d <= B]
        only_f = [k for k in ks if "20190101" <= k <= B and k not in D.B]
        only_b = [d for d in bd if d not in X]
        mis = 0
        for i, d in enumerate(D.d):
            if d < "20190101" or i == 0:
                continue
            j, _, _ = F.row(name, "foreign", d, 1)
            if ks[j] != D.d[i - 1]:
                mis += 1
        print("  %s: 줄 %d(%s ~ %s) · 수급에만 있는 날 %d %s · 일봉에만 있는 날 %d %s · '앞의 마지막 줄 ≠ 앞 거래일'인 날 %d · 0인 줄(2019 ~) %d"
              % (name, len(ks), ks[0], ks[-1], len(only_f), only_f[:3], len(only_b), only_b[:3], mis, sum(1 for k in ks if k >= "20190101" and X[k] == 0)))

    print("[가-3] 판단 파일의 간격 · vol5를 일봉에서 다시 내면 판정이 바뀌는 날이 있나(잠근 기간)")
    ds = D.d
    flips, mxg, mxv = [], 0.0, 0.0
    for i, d in enumerate(ds):
        if not (A <= d <= B) or d not in D.P or d not in D.v5:
            continue
        p = D.P[d]
        gap = (D.B[d][0] / D.B[ds[i - 1]][3] - 1) * 100.0
        mxg, mxv = max(mxg, abs(gap - p["gap"])), max(mxv, abs(D.v5[d] - p["vol5"]))
        q = D.plan[d[:4]]
        mine = p["pup2"] >= q["a"] or gap / D.v5[d] >= q["g"]
        if mine != D.judge(d)[0]:
            flips.append(d)
    print("  간격의 가장 큰 차 %.4f%%p · vol5의 가장 큰 차 %.4f · 판정이 바뀌는 날 %d %s" % (mxg, mxv, len(flips), flips[:5]))
    print("  그해 기준: 2025 %s · 2026 %s (rethink.json params.B)" % (D.plan["2025"], D.plan["2026"]))

    print("[가-4] 손으로 맞댄 두 날(원자료의 숫자 그대로)")
    for d in ("20260219", "20251128", "20260722"):
        i = ds.index(d)
        o, h, l, c = D.B[d]
        past = [(D.B[q][1] - D.B[q][2]) / D.B[q][0] * 100 for q in ds[i - 5:i]]
        v5 = sum(past) / 5
        slip = L.SLIPK * v5 + 0.5 * L.tick(o) / o * 100
        px = o * (1 + slip / 100)
        ret = (c * (1 - 0.00015) / (px * 1.00015) - 1) * 100
        rf = D.ref(d[:4])
        w = min(1.0, rf / v5)
        zs = {}
        for name in ("KOSDAQ", "FUT"):
            X, ks = F.series(name, "foreign")
            j = ks.index(ds[i - 1])
            win = [X[k] for k in ks[j - 59:j + 1]]
            zs[name] = (ks[j], X[ks[j]], st.pstdev(win), X[ks[j]] / st.pstdev(win), len(win), ks[j - 59])
        fz = (zs["KOSDAQ"][3] + zs["FUT"][3]) / 2
        p = D.P[d]
        print("  %s: 시 %.0f 종 %.0f · 앞 5일 폭 %s → vol5 %.4f(파일 %.3f) · 늦게 사는 비용 %.4f%% → 산 값 %.2f · 넣은 돈 대비 %+.4f%% · 평소 폭 %.4f → 넣는 비율 %.4f · 계좌 대비 %+.4f%%"
              % (d, o, c, ["%.2f" % x for x in past], v5, p["vol5"], slip, px, ret, rf, w, w * ret))
        print("     pup2 %.4f · 간격 %.3f ÷ vol5 = %.3f (기준 a %.2f · g %.1f) → %s" % (p["pup2"], p["gap"], p["gap"] / p["vol5"], D.plan[d[:4]]["a"], D.plan[d[:4]]["g"], D.judge(d)[1]))
        print("     현물: %s의 값 %+.0f ÷ 표준편차(%s ~, %d줄) %.1f = %+.4f | 선물: %s의 값 %+.0f ÷ %.1f = %+.4f → fz %+.4f → %s"
              % (zs["KOSDAQ"][0], zs["KOSDAQ"][1], zs["KOSDAQ"][5], zs["KOSDAQ"][4], zs["KOSDAQ"][2], zs["KOSDAQ"][3], zs["FUT"][0], zs["FUT"][1], zs["FUT"][2], zs["FUT"][3], fz, "줄임" if fz < -0.5 else "그대로"))
        me = [t for t in T if t[0] == d][0]
        print("     내 표: base %+.4f cand %+.4f" % (me[1], me[2]))

    print("[가-5] 날 수 · 기간 · 다른 계산과 맞대기")
    print("  잠근 기간 %s ~ %s: 일봉의 거래일 %d · 판단 값이 있는 날 %d · 산 날 %d · 줄인 날 %d" % (A, B, len(R), sum(r["judged"] for r in R), sum(r["go"] for r in R), S["cut"]))
    print(L.line("내 재계산(본 시험)", S))
    for nm in ("flow_lock.csv", "flow_lock_frozen.csv"):
        O = L.rcsv(os.path.join(L.OUT, nm))
        mine = {t[0]: t for t in T}
        mx = max(max(abs(mine[d][1] - O[d][0]), abs(mine[d][2] - O[d][1])) for d in mine if d in O)
        print("  %s: 겹친 날 %d · 내 쪽에만 %d · 그쪽에만 %d · 가장 큰 차 %.7f%%p" % (nm, len(set(mine) & set(O)), len(set(mine) - set(O)), len(set(O) - set(mine)), mx))
    if g.evaljson and os.path.exists(g.evaljson):
        J = json.load(open(g.evaljson, encoding="utf-8"))
        E = {r[0]: r[1] for r in J["rows"]}
        mine = {t[0]: t[1] for t in T}
        mx = max(abs(mine[d] - E[d]) for d in mine if d in E)
        print("  시험대(sim.day_eval base_cal2.py = 지금 규칙)의 날마다 값과 내 base: 겹친 날 %d · 가장 큰 차 %.7f%%p · 시험대의 산 날 %d" % (len(set(mine) & set(E)), mx, sum(1 for v in E.values() if abs(v) > 1e-12)))
    L.wcsv("flow_refute_lock.csv", T)

    print("[나-3] 비용 두 배(수수료 · 9시 1분 비용 · 호가 모두 × 2) — 잠근 기간")
    R2 = D.rows(A, B, costx=2.0)
    T2 = L.apply(R2, frozen_flag(F))
    print(L.line("비용 두 배", L.summ(T2)))
    L.wcsv("flow_refute_lock_cost2.csv", T2)
    R3 = D.rows(A, B, costx=3.0)
    print(L.line("비용 세 배(참고)", L.summ(L.apply(R3, frozen_flag(F)))))

    print("[나-5] 값을 한 칸씩 흔들기 — 잠근 기간(얼린 값: 경계 −0.5 · 배수 0.5 · 창 60 · 현물 0.5 : 선물 0.5 · 전날 값). 전부 찍는다")
    for thr in (-1.0, -0.75, -0.6, -0.55, -0.5, -0.45, -0.4, -0.25, 0.0):
        print(L.line("경계 %+.2f" % thr, L.summ(L.apply(R, frozen_flag(F, thr=thr)))))
    for m in (0.0, 0.25, 0.5, 0.75):
        print(L.line("배수 %.2f" % m, L.summ(L.apply(R, frozen_flag(F), m))))
    for n in (20, 40, 50, 60, 70, 80, 120):
        print(L.line("창 %d" % n, L.summ(L.apply(R, frozen_flag(F, n=n)))))
    for wk in (1.0, 0.75, 0.5, 0.25, 0.0):
        print(L.line("현물 %.2f : 선물 %.2f" % (wk, 1 - wk), L.summ(L.apply(R, frozen_flag(F, wk=wk)))))
    print("  — 얼린 쪽 자신의 격자(시험대 GRID fz_cut [−1.0, −0.5, 0.0] · --wf의 {안 씀, 0.0, −0.5, −1.0})로는 한 칸이 ±0.5다: −1.0과 0.0의 줄을 본다")

    print("[나-4] 좋았던 날 빼기는 공통 채점기로(따로 돌린다). 합친 기간의 날마다 값을 쓴다 → flow_refute_all.csv")
    Dall = L.Day("233740", 1.0, B)
    Tall = L.apply(Dall.rows(L.FIND_A, B), frozen_flag(F))
    print(L.line("2021-01 ~ 2026-12", L.summ(Tall)))
    L.wcsv("flow_refute_all.csv", Tall)
    Tf = [t for t in Tall if t[0] <= L.FIND_B]
    print(L.line("찾는 기간(내 재계산)", L.summ(Tf)))
    O = L.rcsv(os.path.join(L.DATA, "team9", "r2_sizeflow", "flow_gen.csv"))
    print("  얼린 쪽 flow_gen.csv와 찾는 기간 맞대기: 겹친 날 %d · 가장 큰 차 %.6f%%p" % (len([t for t in Tf if t[0] in O]), max(max(abs(t[1] - O[t[0]][0]), abs(t[2] - O[t[0]][1])) for t in Tf if t[0] in O)))

    print("[나-6] 다른 종목(판정 · fz는 같고 값 · vol5는 그 종목 것) — 잠근 기간")
    for code, frac in (("233160", 1.0), ("229200", 0.7), ("122630", 1.0)):
        Dc = L.Day(code, frac, B)
        Rc = Dc.rows(A, B)
        Tc = L.apply(Rc, frozen_flag(F))
        s = L.summ(Tc)
        a_ = [r["ret"] for r, t in zip(Rc, Tc) if t[3]]
        o_ = [r["ret"] for r, t in zip(Rc, Tc) if r["go"] and not t[3]]
        dm, tw = L.welch(a_, o_)
        print(L.line("%s × %.1f" % (code, frac), s))
        print("      칸 A %d일 넣은 돈 대비 %+.3f%% · 그 밖 %d일 %+.3f%% · 차 %+.3f%%p(웰치 t %+.2f)" % (len(a_), st.mean(a_), len(o_), st.mean(o_), dm, tw))
        L.wcsv("flow_refute_lock_%s.csv" % code, Tc)
    print("[나-6b] 옛 기간 2019 ~ 2020(그해 기준이 없어 0.58 · 간격 안 씀) — 얼린 쪽이 이미 본 기간")
    Do = L.Day("233740", 1.0, "20201231")
    To = L.apply(Do.rows("20190101", "20201231"), frozen_flag(L.Flow("20201231")))
    print(L.line("2019 ~ 2020", L.summ(To)))
    L.wcsv("flow_refute_old1920.csv", To)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
