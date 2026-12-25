"""팀 9 셋째 바퀴 · penops 검증 — ops1_late0930(낮 층의 주문 시한 9:30)의 독립 재계산. 주문 없음.

규칙 글: 229200, 넣는 돈 = 계좌 × 0.7 × vw. 판정이 '산다'인 날 9:30에 끝난 1분봉(9:29 봉)의 종가 + 한 칸에 사서 종가 단일가에 판다.
기준 = 9시 1분 모델 값(시가 × (1 + (0.027 × vol5 + 반 칸)%))에 산 것. 수수료 한쪽 0.015%. 1분봉은 그날 일봉 시가에 맞춘다.

  python3 -m sim.t9.r3_penops_ops1                              # 찾는 기간(2025-12-01 ~ 2026-06-30)을 돌려 얼린 쪽의 날마다 값과 맞댄다
  python3 -m sim.t9.r3_penops_ops1 --lock                       # 잠근 기간(2026-07-01 ~ 2026-12-24) → collect/data/team9/r3/ops1_late0930_lock.csv
  python3 -m sim.t9.r3_penops_ops1 --lock --T 0940 --tag T0940  # 흔들기(값을 고르려는 것이 아니라 부호를 보려는 것)
  --fee2  수수료 두 배 · 한 칸 두 배 · 9시 1분 모델의 늦는 값 두 배(선 3)
  --code  다른 종목(선 6. frac은 같이 준다)
"""
import argparse
import os
import sys

from sim.t9 import r3_penops_common as C

FIND = ("20251201", "20260630")
LOCK = ("20260701", "20261224")
FROZEN = os.path.join(C.DATA, "team9", "r2_pensionops", "ops1_late0930.csv")


def run(a, b, T="0930", code=C.CODE, frac=0.7, x=1.0, shift_late=False):
    """→ (rows [(d, base, cand)], 덧붙일 글 줄들, 날마다 자세한 것)"""
    E = C.Daily(code)
    G = C.buy_days(E, a, b, frac)
    M = C.min_bars(code, a, b)
    rows, notes, det = [], [], []
    for g in G:
        d = g["d"]
        bars = M.get(d)
        if not bars:
            notes.append("%s 1분봉 없음 — 뺀다" % d)
            continue
        first = bars[0]
        t = T
        if first[0] != "0900":
            if not shift_late:
                notes.append("%s 첫 봉이 %s(늦게 연 날) — %s 봉이 없어 뺀다" % (d, first[0], T))
                continue
            t = C.hhmm_add(T, (int(first[0][:2]) - 9) * 60)
            notes.append("%s 첫 봉이 %s(늦게 연 날) — 연 뒤 같은 분(%s)으로 옮겨 잼" % (d, first[0], t))
        bar, gap = C.bar_ending(bars, t, back=0)
        if bar is None:
            bar, gap = C.bar_ending(bars, t, back=5)          # 그 분에 체결이 없으면 5분 안의 앞선 봉(화면에 보이는 값)
            if bar is None:
                notes.append("%s %s 봉 없음 — 뺀다" % (d, t))
                continue
            notes.append("%s %s 봉이 없어 %d분 앞의 봉을 씀" % (d, t, gap))
        k = g["o"] / first[1]
        px_c = bar[4] * k + x * C.tick(g["o"])
        px_b = g["o"] * (1 + x * (C.SLIP_K * g["v5"] + C.half(g["o"])) / 100)
        base, cand = g["w"] * C.ret(px_b, g["c"], x), g["w"] * C.ret(px_c, g["c"], x)
        rows.append((d, base, cand))
        det.append((d, g["w"], k, px_b, px_c, g["c"]))
    return rows, notes, det


def report(rows, label):
    b, c = [r[1] for r in rows], [r[2] for r in rows]
    df = [y - x for x, y in zip(b, c)]
    sb, sc = sum(b), sum(c)
    print("  %s: 산 날 %d · 기준 %+.2f%% → 후보 %+.2f%%(기준의 %s) · 차이 %+.2f%%p · 하루 %+.4f · t %+.2f · 가장 나쁜 날 %+.2f → %+.2f · 폭 %+.1f → %+.1f" % (
        label, len(rows), sb, sc, ("%.0f%%" % (sc / sb * 100)) if sb > 0 else "기준 합 ≤ 0", sum(df), C.mean(df), C.tstat(df),
        min(b) if b else 0, min(c) if c else 0, C.mdd_add(b), C.mdd_add(c)))
    return sb, sc, C.mean(df), C.tstat(df)


def broken(sb, sc, m, t):
    """얼린 쪽이 적은 '깨진 것': 후보 합 < 기준 합의 80%(기준 합 ≤ 0이면 하루 차이 < −0.03%) 또는 날마다 차이의 t < −1.0"""
    c1 = (sc < 0.8 * sb) if sb > 0 else (m < -0.03)
    c2 = t < -1.0
    return c1, c2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lock", action="store_true", help="잠근 기간(2026-07-01 ~ 12-24)")
    ap.add_argument("--T", default="0930")
    ap.add_argument("--code", default=C.CODE)
    ap.add_argument("--frac", type=float, default=0.7)
    ap.add_argument("--fee2", action="store_true")
    ap.add_argument("--shift-late", action="store_true", help="늦게 연 날은 연 뒤 같은 분으로 옮겨 잰다")
    ap.add_argument("--tag", default="")
    ap.add_argument("--csv")
    ap.add_argument("--against", help="맞댈 d,base,cand 파일")
    a = ap.parse_args()
    lo, hi = LOCK if a.lock else FIND
    rows, notes, det = run(lo, hi, a.T, a.code, a.frac, 2.0 if a.fee2 else 1.0, a.shift_late)
    print("ops1 %s %s ~ %s · T %s · %s × %.1f%s" % ("잠근 기간" if a.lock else "찾는 기간", lo, hi, a.T, a.code, a.frac, " · 비용 두 배" if a.fee2 else ""))
    for n in notes:
        print("  ! " + n)
    sb, sc, m, t = report(rows, "전체")
    c1, c2 = broken(sb, sc, m, t)
    print("  깨진 것의 조건: 합 80%% 미만(또는 하루 −0.03%% 미만) %s · t < −1.0 %s" % ("예" if c1 else "아니오", "예" if c2 else "아니오"))
    plain = a.T == "0930" and a.code == C.CODE and not a.fee2 and not a.tag
    against = a.against or (FROZEN if (plain and not a.lock) else None)
    if against and os.path.exists(against):
        txt, worst, over, om, ot = C.compare(rows, C.read_dbc(against))
        print(" 맞대기(%s)\n%s" % (os.path.relpath(against, C.ROOT), txt))
    out = a.csv or (os.path.join(C.OUT, "ops1_late0930_lock%s.csv" % (("_" + a.tag) if a.tag else "")) if a.lock else
                    os.path.join(C.OUT, "ops1_late0930_find_mine%s.csv" % (("_" + a.tag) if a.tag else "")))
    if not plain and not a.tag and not a.csv:
        out = None
    if out:
        C.write_dbc(out, rows)
        print("  → " + os.path.relpath(out, C.ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
