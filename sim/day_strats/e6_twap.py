"""e6 후보: 하는 날(base_cal2와 같은 판정)에 9:01에 한 번에 사지 않고 3 ~ 8분 기다려 나눠 산다. 파는 것은 그대로 종가 단일가.

까닭(1분봉 2025-12 ~ 2026-06에서 잼): 하는 날에는 시가가 찍힌 뒤 첫 1분에 오르고(국내 주식형 묶음 시가 → 9:01 +0.09 / +0.12%)
9:03 ~ 9:08에 되돌린다(9:01 → 9:05 −0.17 / −0.21%). 그래서 9:03 ~ 9:08에 나눠 사면 평균적으로 시가 근처에 산다.
지정가(9:01 값 아래 · 시가 · 평균가)는 오히려 못했다: 되돌아오는 날만 체결되고 안 돌아오는 날(대개 크게 오르는 날)은 더 비싸게 산다.

  python3 sim/day_strats/e6_twap.py                          233740 일반 100%: 찾기 · 확인 기간, 방식 넷
  python3 sim/day_strats/e6_twap.py --code 229200 --frac 0.7 퇴직연금 KODEX 코스닥150 70%
  python3 sim/day_strats/e6_twap.py --cost2                  호가 두 칸 · 수수료 두 배

방식: base(9:01 = 9:00봉 종가 + 한 칸), model(시험대 모델 값), twap(9:03 ~ 9:08 매분 1/6씩 그 분 종가 + 한 칸), t905(9:05 한 번), half(절반 9:01 + 절반 twap).
2026-07-01 뒤의 분봉은 읽지 않는다(e6_lib.LOCK).
"""
import argparse
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e6_lib as L  # noqa: E402

TS = (903, 904, 905, 906, 907, 908)


def legs(X, mode, frac=1.0, ticks=1.0):
    if not X.go:
        return []
    w = frac * X.vw

    def mb(t):
        return X.bars[X.k_at(t)][4] + ticks * X.tk

    if mode == "base":
        return [(w, mb(901), X.c)]
    if mode == "model":
        return [(w, X.model901(), X.c)]
    if mode == "twap":
        return [(w / len(TS), mb(t), X.c) for t in TS]
    if mode == "t905":
        return [(w, mb(905), X.c)]
    if mode == "half":
        return [(w / 2, mb(901), X.c)] + [(w / 2 / len(TS), mb(t), X.c) for t in TS]
    raise ValueError(mode)


def run(code, mode, frac, cost2=False):
    fee = L.FEE * (2 if cost2 else 1)
    rows = []
    for d in L.days_all():
        X = L.Day(code, d)
        if not X.ok():
            rows.append((d, 0.0, False))
            continue
        lg = legs(X, mode, frac, 2.0 if cost2 else 1.0)
        rows.append((d, sum(w * L.leg_ret(b, s, fee) for w, b, s in lg), bool(lg)))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default="233740")
    ap.add_argument("--frac", type=float, default=1.0)
    ap.add_argument("--cost2", action="store_true")
    a = ap.parse_args()
    base = run(a.code, "base", a.frac, a.cost2)
    print("%s 넣는 비율 %.0f%% × 출렁임 비율, %s" % (a.code, a.frac * 100, "비용 두 배" if a.cost2 else "비용 한 배"))
    for mode in ("model", "base", "twap", "t905", "half"):
        rows = run(a.code, mode, a.frac, a.cost2)
        s1, s2 = L.stats(rows, *L.FIND), L.stats(rows, *L.CHECK)
        p1, p2 = L.paired(rows, base, *L.FIND), L.paired(rows, base, *L.CHECK)
        print(" %-5s 찾기 %s\n       확인 %s\n       9:01 대비 차: 찾기 %+.2f%%p(t %.1f) · 확인 %+.2f%%p(t %.1f)" % (
            mode, L.fmt(s1), L.fmt(s2), p1["diff"], p1["t"], p2["diff"], p2["t"]))
        mon = {}
        for d, r, inn in rows:
            mon.setdefault(d[:6], []).append(r)
        print("       달별 합:", " ".join("%s %+.1f" % (m[2:], sum(v)) for m, v in sorted(mon.items())))


if __name__ == "__main__":
    main()
