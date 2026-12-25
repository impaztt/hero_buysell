"""팀 9 셋째 바퀴 · flow 묶음 검증자의 곁 확인 2(폭이 줄어든 자리 · 칸 A의 뒤섞기 검정 · 현물과 선물의 비중 흔들기). 주문 없음 · 읽기만.

내 재계산(sim/t9/r3_flow_flow.py)만 부른다. 값을 고르려는 것이 아니라 얼린 값의 결과가 어디에 기대는지를 보려는 것이다.

  python3 -m sim.t9.r3_flow_checks2
"""
import random
import sys

from sim.t9 import r3_flow_flow as M

A, B = "20250701", "20261224"


def mdd_window(rows, key):
    peak = cum = worst = 0.0
    pd_ = rows[0]["d"]
    best = (0.0, pd_, pd_)
    for r in rows:
        cum += r[key]
        if cum > peak:
            peak, pd_ = cum, r["d"]
        if cum - peak < worst:
            worst = cum - peak
            best = (worst, pd_, r["d"])
    return best


def main():
    W = M.World(B, "233740", 60)
    rows = M.run(W, A, B)
    print("[가] 가장 크게 줄었던 폭의 자리(고점 날 → 바닥 날)")
    for key, nm in (("base", "기준"), ("cand", "후보")):
        w, p, t = mdd_window(rows, key)
        inside = [r for r in rows if p < r["d"] <= t and r["buy"]]
        cut = [r for r in inside if r["cut"]]
        print("  %s: %.2f (%s → %s) · 그 사이 산 날 %d · 줄인 날 %d: %s" % (nm, w, p, t, len(inside), len(cut),
              ", ".join("%s %+.2f→%+.2f" % (r["d"], r["base"], r["cand"]) for r in cut)))
    print("  둘째로 깊은 골짜기들(기준, −3% 넘는 것) — 후보에서 얼마나 줄었나")
    peak = cum = 0.0
    cpeak = ccum = 0.0
    seg = []          # (고점 날, 바닥, 바닥 날)
    start = rows[0]["d"]
    low, lowd = 0.0, start
    for r in rows:
        cum += r["base"]
        if cum >= peak:
            if low < -3.0:
                seg.append((start, low, lowd))
            peak, start, low, lowd = cum, r["d"], 0.0, r["d"]
        elif cum - peak < low:
            low, lowd = cum - peak, r["d"]
    if low < -3.0:
        seg.append((start, low, lowd))
    for (s, lo, ld) in seg:
        b = sum(r["base"] for r in rows if s < r["d"] <= ld)
        c = sum(r["cand"] for r in rows if s < r["d"] <= ld)
        n = sum(r["cut"] for r in rows if s < r["d"] <= ld)
        print("    %s → %s: 기준 %+.2f · 같은 구간 후보 %+.2f · 그 사이 줄인 날 %d" % (s, ld, b, c, n))

    print("[나] 칸 A의 뒤섞기 검정(산 날 83일에서 아무 16일을 칸 A라고 했을 때, 5,000번)")
    buys = [r for r in rows if r["buy"]]
    nA = sum(r["cut"] for r in buys)
    actual_ret = sum(r["ret"] for r in buys if r["cut"]) / nA
    actual_acc = sum(r["base"] for r in buys if r["cut"])
    rnd = random.Random(3)
    le_ret = le_acc = 0
    for _ in range(5000):
        pk = rnd.sample(buys, nA)
        if sum(r["ret"] for r in pk) / nA <= actual_ret:
            le_ret += 1
        if sum(r["base"] for r in pk) <= actual_acc:
            le_acc += 1
    print("  넣은 돈 대비 평균 %+.3f%% — 아무 %d일의 평균이 이보다 낮거나 같은 비율 %.1f%% | 계좌 대비 합 %+.2f — 이보다 낮거나 같은 비율 %.1f%%"
          % (actual_ret, nA, 100.0 * le_ret / 5000, actual_acc, 100.0 * le_acc / 5000))
    big = sorted(buys, key=lambda r: -abs(r["base"]))[:8]
    print("  계좌 대비 손익이 컸던 산 날 여덟: " + " · ".join("%s %+.2f%s" % (r["d"], r["base"], "(줄임)" if r["cut"] else "") for r in big))

    print("[다] 현물 : 선물 비중 흔들기(얼린 값 0.5 : 0.5) — 잠근 기간")
    for wk in (1.0, 0.75, 0.5, 0.25, 0.0):
        out = []
        for r in rows:
            x = dict(r)
            if r["buy"]:
                pk, pf = W._last_before(W.kd, r["d"]), W._last_before(W.fd, r["d"])
                zk, zf = W.zk.get(pk), W.zf.get(pf)
                cut = zk is not None and zf is not None and (wk * zk + (1 - wk) * zf) < -0.5
                x["cut"] = cut
                x["cand"] = r["base"] * (0.5 if cut else 1.0)
            out.append(x)
        print("  현물 %.2f : 선물 %.2f  %s" % (wk, 1 - wk, M.fmt(M.summary(out))))

    print("[라] 잠정값 줄(2026-12-22 ~ 12-24)이 결과에 들어갔나")
    last = [r["d"] for r in rows if r["buy"]][-1]
    print("  마지막 산 날 %s — 그날의 fz는 %s까지의 줄로 만든다(12-22 뒤의 줄은 쓰이지 않았다)" % (last, W._last_before(W.kd, last)))
    print("[마] 수급 파일의 날짜가 일봉의 날짜와 맞는가(잠근 기간의 산 날마다 '앞의 마지막 줄' = 앞 거래일인가)")
    bad = [(r["d"], W.jprev.get(r["d"]), W._last_before(W.kd, r["d"]), W._last_before(W.fd, r["d"])) for r in rows if r["buy"]
           and not (W.jprev.get(r["d"]) == W._last_before(W.kd, r["d"]) == W._last_before(W.fd, r["d"]))]
    print("  어긋난 산 날 %d" % len(bad), bad[:5])
    return 0


if __name__ == "__main__":
    sys.exit(main())
