"""팀 9 둘째 바퀴 · legsexit 얼린 후보 A — '오를 가능성과 크게 오른 시작이 둘 다인 날(PG)은 10시에 전부 판다'. 주문 없음. 값을 바꾸지 않는다.

규칙(233740 일반 100%, 사는 날 · 사는 값 · 넣는 돈은 지금 규칙 그대로):
  · 그날의 다리가 PG(pup2 ≥ a 이고 간격 ≥ g × vol5. a · g는 rethink.json의 그해 값)이면
    → 10:00의 값(1시간봉에서 10:00에 끝나는 봉의 종가, 그날 일봉 시가에 맞춘 값) − 한 칸에 전부 판다.
  · P만 · G만인 날, 10시 봉이 없는 날은 종가 단일가 그대로.
  px = 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%), 수수료 한쪽 0.015%, 손익은 계좌 대비 %.
본 뒤의 가설이다(첫 바퀴 entry · exit X4의 다리별 하루 모양을 본 뒤). 찾는 기간에 걸린 날은 8일뿐이다.
같은 규칙을 229200(70%)에 대려면 run(a, b, code="229200", frac=0.7).

  python3 -m sim.t9.r2_legsexit_pg10 --from 20231221 --to 20251231 --csv collect/data/team9/r2_legsexit/A_pg10_233740.csv
"""
from sim.t9 import r2_legsexit_lib as R

CODE, FRAC, T = "233740", 1.0, "1000"


def run(a, b, costx=1.0, code=CODE, frac=FRAC):
    G = R.buy_days(code, frac, a, b)
    P = R.hours(code, G)
    rows = []
    for g in G:
        px = R.px_x(g, costx)
        base = R.ret_x(px, g["c"], costx)
        cand = base
        p = P.get(g["d"])
        c10 = R.val(p, T) if p else None
        if g["leg"] == "PG" and c10 is not None:
            cand = R.ret_x(px, c10 - costx * g["tk"], costx)
        rows.append((g["d"], g["w"] * base, g["w"] * cand))
    return rows


if __name__ == "__main__":
    R.cli(run, __doc__)
