"""c2 후보 1 — 퇴직연금: 노는 돈을 모두 CD금리 ETF에. 하는 날만 9시 1분에 낮 층이 쓸 만큼 빼고, 다음 거래일 시가 단일가에 되산다.
지금 추천은 30%만 CD이고 나머지 70%는 쉬는 날(1년 약 200일) 이자 없이 논다. 이자라서 방향을 맞힐 일이 없다.
  python3 sim/day_strats/t5_c2_pencd.py            # 탐색 기간(2022-01 ~ 2025-06). 검증자는 T5_ROLE=verify
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t5_c2_core as C  # noqa: E402


def daily(k=1.0, info=None, **kw):
    """{날: 계좌 손익 %}. k=2.0이면 비용 두 배."""
    return C.daily("pen", 0.3, None, True, k, info=info, **kw)


if __name__ == "__main__":
    C.report(daily, "pen", 0.3)
