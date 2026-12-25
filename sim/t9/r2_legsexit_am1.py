"""팀 9 둘째 바퀴 · legsexit 얼린 후보 I — '사는 날 9:05에 사서 10:00에 파는 한 번짜리'(덜 흔들리는 쪽 후보). 주문 없음. 값을 바꾸지 않는다.

규칙(233740 일반 100%, 사는 날 · 넣는 돈 w는 지금 규칙 그대로. 사는 시각과 파는 시각만 다르다):
  · 사는 값 = 09:05의 값(1분봉에서 09:05 또는 그 앞에 끝난 마지막 봉의 종가. 보통 09:04 봉) + 한 칸
  · 파는 값 = 10:00의 값(10:00 또는 그 앞에 끝난 마지막 봉의 종가. 보통 09:59 봉) − 한 칸.  수수료 한쪽 0.015%. 손익은 계좌 대비 %(w × 넣은 돈 대비 %).
  · 09:02 ~ 09:05에 끝난 봉이 하나도 없는 날(늦게 여는 날 등)은 지금 규칙 그대로(9시 1분 → 종가).  1분봉 파일에 없는 날은 빼고 센다.
  base = 지금 규칙(9시 1분쯤 px에 사서 종가 단일가).  1분봉(실제 값)은 그날 일봉 시가에 맞춘다(233740은 같다).
미리 등록한 여섯 값(사는 시각 9:05 · 9:15 · 9:30 × 파는 시각 10:00 · 10:30) 가운데 등록한 선을 넘은 하나다. 찾는 기간 1분봉 2025-12-01 ~ 2026-06-30(사는 날 37일).

  python3 -m sim.t9.r2_legsexit_am1 --from 20251201 --to 20260630 --csv collect/data/team9/r2_legsexit/I_am1_233740.csv
  run(a, b, code="233160") 로 쌍둥이 종목.
"""
from sim.t9 import r2_legsexit_lib as R

CODE, FRAC, T_BUY, T_SELL = "233740", 1.0, "0905", "1000"


def at(bars, T):
    """T 또는 그 앞에 끝난 마지막 봉의 종가(거래가 없던 분은 봉이 없다)."""
    v = [b[4] for b in bars if b[0] <= T]
    return v[-1] if v else None


def run(a, b, costx=1.0, code=CODE, frac=FRAC):
    G = R.buy_days(code, frac, a, b)
    M = R.mins(code, G)
    rows = []
    for g in G:
        if g["d"] not in M:
            continue
        bars = M[g["d"]][1]
        base = R.ret_x(R.px_x(g, costx), g["c"], costx)
        pb, ps = at(bars, T_BUY), at(bars, T_SELL)
        cand = R.ret_x(pb + costx * g["tk"], ps - costx * g["tk"], costx) if pb and ps else base
        rows.append((g["d"], g["w"] * base, g["w"] * cand))
    return rows


if __name__ == "__main__":
    R.cli(run, __doc__)
