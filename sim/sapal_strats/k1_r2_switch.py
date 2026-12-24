"""k1 2바퀴 후보(2026-12-22): k3_deep의 사는 자리 그대로 + 정답지 스위치(최근에도 이 자리가 통했나).

사는 자리 · 파는 법은 k3_deep과 같다: 0.1% 반등 신호(칸 올림) · RSI14 ≤ 25 · 직전 10분 폭 ≥ 0.6% · 30분 고점 낙폭 ≥ 0.4 × 직전 5일 하루 폭,
  종가 + 1칸에 사서 산 값 + 0.5%(칸 올림)에 지정가, 못 팔면 장 끝 정리.
스위치: 날마다 그날 앞의 최근 window거래일(세 종목 각각, 합쳐서)에 같은 자리에서 샀다면의 묶음 손익을 날 단위 평균으로 모은다.
  그 평균이 margin(%) 아래면(그리고 모인 날이 nd_min 이상이면) 그날은 안 산다. 모인 날이 모자라면 산다(k3_deep과 같게).
2025-12 ~ 2026-06에는 스위치가 한 번도 꺼지지 않아 k3_deep과 손익이 같다. 급락이 이어지는 국면에서만 다르다(그때를 위한 안전장치).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k1_r2_score as B  # noqa: E402

PARAMS = dict(B.PARAMS, rsi_max=25.0, vola_min=0.6, z_max=-0.4, axes=[], window=20, margin=0.0, nd_min=5)


class S(B.S):
    def start(self, day):
        super().start(day)
        T = self.T
        self.on = T is None or T[2] < self.p["nd_min"] or T[0] > self.p["margin"]
        if self.on:
            self.T = (99.0, [], 10 ** 6)          # 켜진 날은 점수를 보지 않고 문만 본다

    def on_bar(self, ctx):
        if not self.on:
            self.tr.add(ctx.bar)
            return
        super().on_bar(ctx)


def make(p):
    return S(dict(PARAMS, **p))
