#!/usr/bin/env python3
"""팀 9 둘째 바퀴 · sizeflow — 얼린 후보 flow: 전날 외국인이 크게 판 다음 날은 낮 몫을 절반으로. 주문 없음.

찾는 기간(~ 2025-06-30)의 숫자를 본 뒤에 떠올린 가설이다(첫 바퀴 day의 d4_flow). 찾는 기간의 성적은 근거가 아니고,
잠근 기간(2025-07-01 ~)에 값을 바꾸지 않고 한 번 대 보는 것이 유일한 시험이다. 통과한 것이 아니다.

못박은 규칙(값은 아래 상수 넷뿐이고 검증자는 바꾸지 않는다)
  기준 base  지금 규칙의 낮 층: 그날 pup2 ≥ a 또는 간격 ÷ vol5 ≥ g(a · g는 collect/data/rethink.json의 그해 값)이면
             9시 1분쯤 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%)에 사서 종가 단일가에 판다. 수수료 한쪽 0.015%.
             넣는 돈 = frac × vw, vw = min(1, 앞 두 해의 vol5 가운데 값 ÷ 그날 vol5).  일반 233740 × 1.0 · 퇴직연금 229200 × 0.7.
  후보 cand  같은 날 같은 값에 사되, 그날 아침의 fz < CUT(−0.5)이면 넣는 돈 × MULT(0.5).
  fz         = (코스닥 현물 외국인 순매수 z + 선물 외국인 순매수 z) ÷ 2
             z = '그날보다 앞의 마지막 거래일' 값 ÷ 그 날까지 최근 N(60) 거래일 값의 표준편차(모집단, 평균을 빼지 않은 값을 나눔)
             자료 collect/data/newinfo/flow/KOSDAQ.csv · FUT.csv의 foreign 칸(네이버 지수 코드 KOSDAQ · FUT. FUT가 어느 선물인지는 저장소 문서에 없다).
             그날 아침에는 전날까지의 줄만 읽는다. 어느 한쪽이 없으면 줄이지 않는다.
  자료의 함정  받아 둔 파일의 지난 줄은 굳은 값이지만, daily.sh가 16시쯤 받은 그날 줄은 잠정값이고 다시 받지 않는다
             (2026-12-25에 다시 물으니 12-22 ~ 12-24 세 날이 달랐다: 선물 12-23 −3,911 → −5,017억). 실제로 쓰려면 아침 9시 전에 다시 받아야 한다.

  python3 -m sim.t9.r2_sizeflow_flow --from 20210101 --to 20250630 --csv collect/data/team9/r2_sizeflow/flow_gen.csv
  … --account pen        퇴직연금 판(229200 × 0.7). 같은 지수라 따로 확인한 것으로 세지 않는다
  … --nf 0.5             밤 B(코스닥 급락 × 앞날 VIX ≥ 20, 종가 → 다음 날 시가, × nf × vw)를 base · cand에 똑같이 더한다(추천 구성의 폭을 볼 때)
  … --wf                 곁가지: 경계를 해마다 앞의 해(2019 ~ Y−1)의 산 날로만 고른 판(후보 {안 씀, 0.0, −0.5, −1.0}). 못박은 −0.5와 같은 해가 몇인지 본다
  … --cost2              비용 두 배(수수료 · 늦게 사는 비용)

run(a, b)는 [(날, base, cand)](계좌 대비 %, 쉬는 날은 0 · 0)를 돌려준다. T9_ROLE=verify가 아니면 2025-06-30 뒤는 읽지 않는다.
"""
import argparse
import csv
import os
import sys

from sim.t9 import r2_sizeflow_lib as L

CUT, MULT, NZ = -0.5, 0.5, 60          # 못박은 값: 경계 · 배수 · z의 창
WF_GRID = (None, 0.0, -0.5, -1.0)      # --wf 곁가지의 후보(같으면 앞의 것)
ACC = {"gen": ("233740", 1.0), "pen": ("229200", 0.7)}


def _rows(a, b, account="gen", wf=False, nf=0.0, cost2=False, info=None):
    code, frac = ACC[account]
    T, (E, J, F, N) = L.table(code, frac, a="20190101", b=b)
    x = 2.0 if cost2 else 1.0
    if cost2:
        for t in T:
            t["ret"] = E.ret(t["d"], x=2.0)
            t["base"] = t["w"] * t["ret"] if t["go"] else 0.0
            t["night"] = E.night(t["d"], x=2.0)
    cuts = {}
    if wf:
        G = [t for t in T if t["go"]]
        for y in sorted({t["y"] for t in T}):
            tr = [t for t in G if t["y"] < y]
            if len({t["y"] for t in tr}) < 2:
                cuts[y] = CUT                      # 앞의 해가 둘이 안 되면 못박은 값
                continue
            S = [(round(sum(t["base"] for t in tr if c is None or t["fz"] is None or t["fz"] >= c), 9), -i) for i, c in enumerate(WF_GRID)]
            cuts[y] = WF_GRID[-max(S)[1]]
    out = []
    for t in T:
        if t["d"] < a or t["d"] > b:
            continue
        cut = cuts.get(t["y"], CUT) if wf else CUT
        hit = t["go"] and cut is not None and t["fz"] is not None and t["fz"] < cut
        base = t["base"]
        cand = base * (MULT if hit else 1.0)
        if nf and t["nb"] and t["night"] is not None:
            nv = min(frac, nf * t["vw"]) * t["night"]          # 추천 구성(t5_final)의 밤 몫과 같은 꼴: min(한도, nf × vw)
            base, cand = base + nv, cand + nv
        out.append((t["d"], base, cand, 1 if t["go"] else 0, 1 if hit else 0, t["fz"]))
    if info is not None:
        info.update(code=code, frac=frac, cuts=cuts, last=T[-1]["d"] if T else None)
    return out


def run(a, b, account="gen", wf=False, nf=0.0, cost2=False):
    """[(날, base, cand)] 계좌 대비 %. 값은 못박은 그대로."""
    return [(d, x, y) for d, x, y, _, _, _ in _rows(a, b, account, wf, nf, cost2)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", default="20210101")
    ap.add_argument("--to", dest="b", default="99999999")
    ap.add_argument("--csv")
    ap.add_argument("--account", default="gen", choices=["gen", "pen"])
    ap.add_argument("--nf", type=float, default=0.0)
    ap.add_argument("--wf", action="store_true")
    ap.add_argument("--cost2", action="store_true")
    g = ap.parse_args()
    info = {}
    R = _rows(g.a, g.b, g.account, g.wf, g.nf, g.cost2, info)
    if not R:
        sys.exit("그 기간에 날이 없다")
    if g.csv:
        os.makedirs(os.path.dirname(os.path.abspath(g.csv)), exist_ok=True)
        with open(g.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for d, x, y, _, _, _ in R:
                w.writerow([d, "%.6f" % x, "%.6f" % y])
    base, cand = [r[1] for r in R], [r[2] for r in R]
    v = L.versus(base, cand)
    go, hit = sum(r[3] for r in R), sum(r[4] for r in R)
    print("얼린 후보 flow · %s × %.1f%s%s%s · %s ~ %s (%d일, 산 날 %d, 줄인 날 %d)" % (
        info["code"], info["frac"], " · 밤 B × %.2f" % g.nf if g.nf else "", " · 해마다 고른 경계" if g.wf else " · 경계 %+.1f 고정" % CUT, " · 비용 두 배" if g.cost2 else "", R[0][0], R[-1][0], len(R), go, hit))
    print(L.vline("flow", v))
    ys = sorted({r[0][:4] for r in R})
    print("  해마다 기준 → 후보(줄인 날): " + " · ".join("%s %+.1f → %+.1f(%d)" % (y[2:], sum(r[1] for r in R if r[0][:4] == y), sum(r[2] for r in R if r[0][:4] == y), sum(r[4] for r in R if r[0][:4] == y)) for y in ys))
    print("  줄인 날의 base 합 %+.2f(평균 %+.3f) · 안 줄인 산 날의 base 합 %+.2f | 합의 비(후보 ÷ 기준) %.3f" % (
        sum(r[1] for r in R if r[4]), (sum(r[1] for r in R if r[4]) / hit) if hit else 0.0, sum(r[1] for r in R if r[3] and not r[4]), (sum(cand) / sum(base)) if abs(sum(base)) > 1e-9 else float("nan")))
    if g.wf:
        print("  해마다 고른 경계: " + " · ".join("%s %s" % (y, "안 씀" if c is None else "%+.1f" % c) for y, c in sorted(info["cuts"].items()) if y >= R[0][0][:4]))
    if os.environ.get("T9_ROLE") != "verify" and g.b > L.LOCKS["day"]:
        print("  (탐색자: %s 뒤는 읽지 않았다)" % L.LOCKS["day"])


if __name__ == "__main__":
    main()
