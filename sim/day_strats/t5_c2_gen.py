"""c2 참고(후보 아님) — 일반 계좌: 지금 추천(낮 층 + 밤 층 B)의 노는 돈에 S&P500 17.5% + 금 17.5%. 이익의 15.4% 세금을 팔 때마다 낸다.
지난 25년만큼 오르면 남지만, 앞으로 S&P가 CD보다 1년 3%, 금이 0% 더 오른다고 깎으면 세금 · 비용 뒤 보탬이 0이라 후보에서 뺐다.
  python3 sim/day_strats/t5_c2_gen.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t5_c2_core as C  # noqa: E402


def daily(k=1.0, info=None, w=0.35, gold=0.5, **kw):
    R = {c: x for c, x in ((C.SPX, w * (1 - gold)), (C.GOLD, w * gold)) if x > 0}
    return C.daily("gen", 0.0, R, False, k, info=info, **kw)


if __name__ == "__main__":
    C.report(daily, "gen", 0.0)
