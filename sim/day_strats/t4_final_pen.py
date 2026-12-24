"""팀 4 정리(2026-12-22) — 퇴직연금 계좌의 합친 구성. 주문 없음, 새 날로 지켜볼 것.

층(위험자산 합은 늘 70% 안, CD 30%는 건드리지 않는다)
  낮    지금 규칙(9시 1분에 229200을 70% × 출렁임 비율만큼)
  CD    늘 30%를 CD금리 ETF에(지금 추천 그대로)
  밤 B  코스닥 지수 급락 × VIX ≥ 20 → 장 끝에 229200 35% × 출렁임 비율 → 다음 날 시가 단일가
  밤 U  B가 아닌 밤이라도 미국 단기 과매도(S&P500 · 나스닥100 RSI2 < 20) × 코스피가 그날 범위 아래쪽 20%에서 끝남 → 229200 70% × 출렁임 비율 → 다음 날 시가 단일가
  S&P   노는 위험자산 자리에 TIGER 미국S&P500(360750)을 최대 35% × min(1, 10% ÷ 직전 20일 1년 환산 출렁임). 신호가 아니라 자산 배분이다.
        하는 날 9시 1분과 밤 층이 걸린 장 끝에는 모자란 만큼만 팔고, 자리가 비면 그날 장 끝에 다시 산다.
        밤 층까지 합친 판에서는 S&P가 1년 약 2%p를 더하지만 위험 대비(샤프)로는 못하고 2022년을 크게 깎으며 비용 두 배면 보탬이 없어서 기본은 끔(us_c 0). 켜려면 '{"us_c":0.35}'.
early: 하는 날 S&P를 팔아 자리를 만든 날은, 낮 층을 판 돈으로 같은 종가 단일가에 S&P를 다시 살 수 없으므로 낮 층을 장 끝 직전(종가 − 반 칸 − 0.05%)에 파는 것으로 친다.
ag는 t4_final.py와 같다("v5"는 e4_pen_cdonly --wf가 고른 값).
  python3 -m sim.day_eval sim/day_strats/t4_final_pen.py --account pen --to 20261221 --split 20250701
  켜고 끄기: --params '{"us_c":0.35}'(S&P 켬), '{"clv":0}'(밤 U 끔), '{"nb_k":99}'(밤 B 끔). 밤 둘을 끄면 지금 추천(CD판)과 같다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import t4_x3_core as US  # noqa: E402
import t4_x4_core as X  # noqa: E402
from sim.day_eval import Buy, Sell  # noqa: E402

V5 = {"2022": (0.60, 99.0), "2023": (0.60, 0.8), "2024": (0.60, 0.5), "2025": (0.58, 0.5), "2026": (0.58, 0.5)}
PARAMS = dict(X.BASE, **US.CORE)
PARAMS.update(code="229200", frac=0.7, keep=0.3, nb_code="229200", nb_k=0.8, nb_vix=20.0, nb_frac=0.35, u_code="229200", u_frac=0.7,
              us_boost=1.0, us_r=20.0, clv=0.2, us_c=0.0, swap=True, early=True, ag="rethink")
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0]}


class Night(X.S):
    """밤 U의 주문도 밤 층(tag nb)으로 넘긴다: S&P 코어가 그만큼 자리를 비운다. 어느 날이 U였는지는 u_days에."""

    def at_close(self, day, V):
        out = super().at_close(day, V)
        for x in out:
            if isinstance(x, Buy) and x.tag == "nU":
                x.tag = "nb"
                self.u_days.add(day)
        return out


class S(US.S, Night):
    def __init__(self, p):
        super().__init__(p)
        self.u_days = set()
        self.swapped = False

    def base_go(self, V):
        if self.p.get("ag") == "v5" and V.day[:4] in V5:
            self.p["a"], self.p["g"] = V5[V.day[:4]]
        return super().base_go(V)

    def at_open(self, day, V):
        out = super().at_open(day, V)
        self.swapped = self.p["early"] and any(isinstance(x, Sell) for x in out)      # S&P 조각을 팔아 자리를 만든 날
        if self.swapped:
            for x in out:
                if isinstance(x, Buy) and x.tag == "cal2":
                    x.exit = None                                                        # 종가 단일가가 아니라 아래 at_close에서 판다
        return out

    def at_close(self, day, V):
        out = [Sell(q["id"]) for q in V.positions() if q["tag"] == "cal2"] if self.swapped else []
        self.swapped = False
        return out + super().at_close(day, V)


def make(p):
    return S(dict(PARAMS, **p))
