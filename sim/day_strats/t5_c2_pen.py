"""c2 후보 2 — 퇴직연금: 후보 1 위에 미국 S&P500 17.5% + 금 현물 17.5%를 늘 든다(고정 비중, 분기마다 다시 맞춤, 환노출).
낮 층이 위험자산 70% 한도를 넘게 만들 때만 9시 1분에 모자란 만큼 팔고 다음 거래일 시가에 되산다. 나머지는 CD금리 ETF.
신호가 아니라 자산 배분이다: 두 자산이 CD보다 오르지 않으면 보탬이 없다. 합 35%는 지난 팀 값 그대로, 반반은 맞추지 않은 값.
  python3 sim/day_strats/t5_c2_pen.py              # 검증자는 T5_ROLE=verify. daily(w=0.35, gold=0.0)이면 S&P만, w=0이면 후보 1
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t5_c2_core as C  # noqa: E402


def daily(k=1.0, info=None, w=0.35, gold=0.5, rest_cd=True, **kw):
    """{날: 계좌 손익 %}. w 두 자산의 합, gold 그 가운데 금의 몫."""
    R = {c: x for c, x in ((C.SPX, w * (1 - gold)), (C.GOLD, w * gold)) if x > 0}
    return C.daily("pen", 0.3, R, rest_cd, k, info=info, **kw)


if __name__ == "__main__":
    C.report(daily, "pen", 0.3)
