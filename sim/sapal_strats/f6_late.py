"""f6 · 장 끝 따라가기: 그날 크게 오른 날, 장 끝 무렵에 사서 장 끝에 판다(하루 많아야 몇 번).

기계학습(분봉 1년 · 틱 찾는 날)으로 장중 특징 수십 가지를 다 넣어 본 끝에, 비용을 넘는 것으로 남은 것은 '시각 × 시가 대비 등락'뿐이었다.
그중 틱 기간 앞의 1년 1분봉(2025-12-01 ~ 2026-11-18, 찾는 날 · 채점 날과 겹치지 않음)에서 코스닥150 2배 두 종목에 넓게 통한 것:
  15:00 · 15:05 · 15:10에 시가보다 3% 넘게 올라 있으면 장 끝(15:19)까지 들고 가는 쪽이 비용(2칸 + 0.03%)을 빼고 +0.2 ~ +0.3%/번(t 2 ~ 3.3).
  (레버리지 ETF가 장 끝에 그날 움직인 쪽으로 선물을 더 사는 재조정 흐름과 맞는 방향이다. 다만 내린 날의 반대쪽은 1년 자료에서 보이지 않았다.)
결정에 쓰는 값: Feats.at(i)의 tod(첫 분 뒤 몇 분) · from_open(첫 체결 대비 %)뿐. 체결 · 장 끝 정리는 시험대 그대로.
  tods    살 시각들(첫 분 뒤 분; 360 = 15:00). 시각마다 lots ÷ 시각 수만큼 산다 — 한 시각에 몰지 않아 시각 한 칸 차이에 덜 흔들린다
  thr     시가 대비 몇 % 넘게 올라 있어야 사나       lots   모두 몇 묶음(최대 묶음 수까지)
  codes   이 종목들에서만 산다(빈 목록 = 모든 종목)
  stop    산 값보다 몇 % 내려가면 시장가로 판다(0 = 없음)       hold   산 뒤 몇 초가 지나면 시장가로 판다(0 = 장 끝까지)
같은 틀로 장 시작 무렵(tods [1 ~ 3])의 '세게 오른 시작 따라가기'도 잰다.
"""
PARAMS = {"tods": [360, 365, 370], "thr": 3.0, "lots": 99, "codes": ["233740", "233160"], "stop": 0.0, "hold": 0}


class Late:
    def __init__(self, prm):
        self.p = prm
        self.tods = sorted(prm["tods"]) if "tods" in prm else [prm["tod"]]

    def start(self, day):
        self.k = 0                       # 다음에 볼 시각
        self.ok = not self.p["codes"] or day.code in self.p["codes"]
        self.buys = []                   # (산 초, 산 칸)

    def on(self, ctx):
        if not self.ok:
            return
        p = self.p
        if ctx._lots and (p["stop"] > 0 or p["hold"]):
            for L in ctx.lots():
                if (p["stop"] > 0 and ctx.p < L["buy"] * (1 - p["stop"] / 100)) or (p["hold"] and ctx.t >= L["t"] + p["hold"]):
                    ctx.sell(L["id"])
        if self.k >= len(self.tods):
            return
        f = ctx.feats()
        if f["tod"] < self.tods[self.k]:
            return
        self.k += 1
        if f["from_open"] >= p["thr"]:
            n = min(p["lots"], ctx.max_lots) // len(self.tods)
            for _ in range(n):
                if ctx.buy() is None:
                    break


def make(prm):
    return Late(prm)
