#!/usr/bin/env python3
"""팀 5 · b2(수급으로 본 과매도) 후보 — 밤 '기관이 받은 코스닥 하락'. 주문 없음.

규칙
  1. 코스닥 지수의 그날 등락 < −K × 직전 5일 평균 하루 폭((고가 − 저가) ÷ 전날 종가의 5일 평균, 그날은 빼고). K = 0.8(지금 밤 층 B의 값 그대로)
  2. 그날 코스닥 시장의 기관계 순매수(억 원) > 0
  → 그날 종가에 사서 다음 거래일 시가 단일가에 판다. 일반 계좌 233740을 돈의 1/2 × vw(출렁임 비율), 퇴직연금 229200을 0.35 × vw. VIX 조건은 없다.
  지금 추천의 밤 층 B(절반 × vw)와 같은 밤이면 겹쳐서 합 1.0 × vw가 된다(같은 돈을 두 번 쓰지 않는다. 낮 층의 돈은 그날 종가에 돌아와 있다).
판정 시각: 순매수는 장이 끝나야 거의 확정된다. 사는 길은 둘 — ① 15:40 ~ 16:00 시간외 종가 거래(그날 종가로 체결, 233740 하루 가운데 값 약 6억 원, 10%는 2억 원 아래)
  ② 15:19의 잠정치로 종가 단일가. 과거의 잠정치가 없어 ②는 확인하지 못했다(기관 값에 0.3σ ≈ 300억 원 잡음을 섞어도 한 번 +1.67 → +1.47%).
비용: 매수는 t5lib.buy_close(종가 + 반 칸 + 0.05%), 매도는 시가 단일가, 수수료 각 0.015%. 비용 두 배는 net2.

  python3 sim/day_strats/t5_b2_instnight.py            보이는 기간(2019-12 ~ 2025-06)
  T5_ROLE=verify python3 sim/day_strats/t5_b2_instnight.py 20250701 99999999     처음 보는 기간
  T5_ROLE=verify python3 sim/day_strats/t5_b2_instnight.py 20060101 20151231 069500     ETF가 없던 옛날은 KODEX 200 · 반도체로(끝의 종목이 해마다 · 이웃 값에 쓰인다)
함수: signal(k, th) → {날: 기관 순매수}, trades(code, …) → [(판 날, 손익 %)], daily(kind, cost) → {판 날: 계좌 %}(t5lib.add에 그대로 넣는다)
"""
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim import t5lib as T  # noqa: E402

K, TH = 0.8, 0.0
CODE, FRAC = {"gen": "233740", "pen": "229200"}, {"gen": 0.5, "pen": 0.35}


def drops():
    """{날: 코스닥 지수 등락 ÷ 직전 5일 평균 하루 폭}"""
    R = [(r["date"], T.F(r["h"]), T.F(r["l"]), T.F(r["c"])) for r in T._rows(T.DATA, "long", "KOSDAQ.csv")]
    o = {}
    for i in range(6, len(R)):
        rng = st.mean((R[k][1] - R[k][2]) / R[k - 1][3] for k in range(i - 5, i))
        if T._see("day", R[i][0]) and rng > 0:
            o[R[i][0]] = (R[i][3] / R[i - 1][3] - 1) / rng
    return o


def signal(k=K, th=TH, buy=True):
    """기관이 받은 하락(buy=True) / 기관도 판 하락(buy=False, 견줌)"""
    f, d = T.flow("KOSDAQ"), drops()
    return {x: f[x][2] for x in d if x in f and d[x] < -k and ((f[x][2] > th) if buy else (f[x][2] <= th))}


def vw(D):
    """sim.rethink.vol_weights와 같은 셈: min(1, 앞 두 해 하루 폭 가운데 값 ÷ 직전 5일 평균 하루 폭)"""
    v5 = {D[j][0]: st.mean((x[2] - x[3]) / x[1] for x in D[j - 5:j]) for j in range(5, len(D))}
    ref, o = {}, {}
    for d in v5:
        y = d[:4]
        if y not in ref:
            v = [x for q, x in v5.items() if str(int(y) - 2) <= q[:4] < y]
            ref[y] = st.median(v) if len(v) >= 60 else None
        o[d] = min(1.0, ref[y] / v5[d]) if ref[y] and v5[d] else 1.0
    return o


def trades(code="233740", days=None, cost=1, weight=False):
    """days(살 날들)에 종가에 사서 다음 시가에. days가 없으면 모든 밤. weight면 vw를 곱한다"""
    D = T.etfday(code)
    w, o = vw(D) if weight else {}, []
    for i in range(len(D) - 1):
        d = D[i][0]
        if days is None or d in days:
            c, s = D[i][4], D[i + 1][1]
            b = T.buy_close(c)
            r = T.net(b, s) if cost == 1 else T.net2(c, b, s, s)
            o.append((D[i + 1][0], r * (w.get(d, 1.0) if weight else 1.0)))
    return o


def daily(kind="gen", cost=1, k=K, th=TH):
    return {d: r * FRAC[kind] for d, r in trades(CODE[kind], signal(k, th), cost, True)}


def main():
    v = sys.argv[1:]
    a, b, main_code = (v + ["00000000", "99999999", "233740"][len(v):])[:3]
    cut = lambda L: [(d, r) for d, r in L if a <= d <= b]
    print("역할 %s, %s ~ %s, 비용 뒤" % (T.ROLE, a, b))
    S, N = signal(), signal(buy=False)
    for code in ("233740", "229200", "122630", "069500", "091160"):
        T.score(cut(trades(code, S)), code + " 기관이 받은 하락")
        T.score(cut(trades(code, S, 2)), "   비용 두 배")
        T.score(cut(trades(code, N)), "   견줌: 기관도 판 하락")
    L = cut(trades(main_code, S))
    print("해마다", " ".join("%s %+.2f(%d)" % (y, st.mean([r for d, r in L if d[:4] == y]), sum(d[:4] == y for d, _ in L)) for y in sorted({d[:4] for d, _ in L})))
    if L:
        print("무작위(하락 밤 가운데) %.4f" % T.placebo(cut(trades(main_code, {**S, **N})), L))
    print("이웃 값(%s 한 번 평균 · 횟수):" % main_code)
    for k in (0.4, 0.6, 0.8, 1.0, 1.2):
        print("  하락 %.1f |" % k, " ".join("기관>%d억 %+.2f(%d)" % (th, st.mean(r for _, r in x), len(x)) if x else "-" for th in (-200, 0, 200, 500) for x in [cut(trades(main_code, signal(k, th)))]))
    for kind, bases in (("gen", ("gen", "gen_U")), ("pen", ("pen", "pen_BU"))):
        for c in (1, 2):
            e = {d: r for d, r in daily(kind, c).items() if a <= d <= b}
            T.score(sorted(e.items()), "%s 계좌에 더하는 몫 비용%d" % (kind, c))
            for bs in bases:
                T.add(bs, e, max(a, "20220101"), min(b, "20250630") if T.ROLE != "verify" else b, name=bs + " 비용%d" % c)


if __name__ == "__main__":
    main()
