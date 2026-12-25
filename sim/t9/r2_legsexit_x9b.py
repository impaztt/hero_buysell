"""팀 9 둘째 바퀴 · legsexit 얼린 후보 F(X9b) — 'P만인 산 날이 10시에 이익이면 10시에 판다'. 주문 없음. 값을 바꾸지 않는다.

규칙(233740 일반 100%, 사는 날 · 사는 값 · 넣는 돈은 지금 규칙 그대로):
  · 그날의 다리가 P만(오를 가능성 pup2 ≥ a 이고 간격 < g × vol5)이고
  · 10:00의 값(1시간봉에서 10:00에 끝나는 봉의 종가, 그날 일봉 시가에 맞춘 값) ≥ 산 값 px 이면
    → 그 값 − 한 칸에 전부 판다.  그 밖의 날 · 10시 봉이 없는 날은 종가 단일가 그대로.
  px = 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%), 수수료 한쪽 0.015%, 손익은 계좌 대비 %(w = min(1, 평소 폭 ÷ vol5)).
본 뒤의 가설이다(첫 바퀴 exit가 X9의 여덟 칸을 본 뒤 고름). 찾는 기간(2023-12-21 ~ 2025-12-31)의 숫자는 근거가 아니다.

  python3 -m sim.t9.r2_legsexit_x9b --from 20231221 --to 20251231 --csv collect/data/team9/r2_legsexit/F_x9b_233740.csv
  run(a, b) → [(날, base, cand)]   base = 종가 매도, cand = 이 규칙(계좌 대비 %)
"""
from sim.t9 import r2_legsexit_lib as R

CODE, FRAC, T = "233740", 1.0, "1000"


def run(a, b, costx=1.0):
    G = R.buy_days(CODE, FRAC, a, b)
    P = R.hours(CODE, G)
    rows = []
    for g in G:
        px = R.px_x(g, costx)
        base = R.ret_x(px, g["c"], costx)
        cand = base
        p = P.get(g["d"])
        c10 = R.val(p, T) if p else None
        if g["leg"] == "P" and c10 is not None and c10 >= px:
            cand = R.ret_x(px, c10 - costx * g["tk"], costx)
        rows.append((g["d"], g["w"] * base, g["w"] * cand))
    return rows


if __name__ == "__main__":
    R.cli(run, __doc__)
