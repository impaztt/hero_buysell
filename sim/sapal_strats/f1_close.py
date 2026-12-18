"""f1 장 끝 들고 가기: 많이 오른 날에만 장 끝 15분에 나눠 사서 연속매매 마지막(15:19:59) 값 − 1칸에 판다(시험대의 장 끝 정리).
사팔사팔(자주 사고팔기)이 아니다. 하루 많아야 한 번 들어간다(찾는 날 13일 중 3 ~ 4일).

까닭(1분봉 가상 날 2025-12-01 ~ 2026-11-18, 틱 · 채점 기간 앞): 롱 레버리지는 많이 오른 날 장 끝 무렵에 더 올랐다.
  KODEX 코스닥150레버리지, 15:05에 시가보다 3% 넘게 오른 날 15:05 → 15:19: +0.50%(43일, t 4.7, 네 분기 모두 +). 비용(2칸 + 0.03%)은 4천 원대에서 약 0.28%.
  다만 그 해의 뒤 반년(2026-06 ~ 11)에 몰려 있고 앞 반년은 0 근처다. 인버스는 장 끝으로 갈수록 내렸다(그래서 codes에 넣지 않는다).
  같은 조건으로 장 끝에 사팔사팔(신호 · 익절)을 하면 손실이다(자주 사고팔수록 값의 움직임이 비용으로 바뀐다).
규칙(그 순간까지의 값만 쓴다. day.hi · day.lo는 쓰지 않는다)
  장 시작(첫 체결) 뒤 t_entry분 ~ t_last분에, 지금 값이 첫 체결 대비 thr% 이상이면 묶음 n개를 산다(체결마다 per개씩).
  twap이 참이면 그 사이에 시간에 비례해 나눠 산다(그 시각까지 n × 지난 비율만큼). 산 것은 시험대가 장 끝에 정리한다.
  vwap_min이 있으면 그날 평균가(끝난 분까지) 대비 그 % 이상일 때만. stop > 0이면 산 값 평균보다 stop% 내려가면 모두 판다.
  thr_dn이 있으면 첫 체결 대비 thr_dn% 이하인 날에도 산다(크게 내린 날의 되돌림, 코스피 쪽만 보였다 — 기본 끄기).
  codes: 이 규칙을 쓰는 종목(그 밖의 종목은 아무것도 안 한다).
기본값 = 후보 1(thr 4). 후보 2는 --params '{"thr": 3.0}'.
"""
PARAMS = {"t_entry": 360, "t_last": 375, "thr": 4.0, "thr_hi": 999.0, "thr_dn": None, "n": 100, "per": 5, "twap": True, "vwap_min": None, "stop": 0.0,
          "codes": ["122630", "233740", "233160"]}


class Close:
    def __init__(self, prm):
        self.P = dict(PARAMS, **prm)

    def start(self, day):
        self.on_code = day.code in self.P["codes"]
        self.t_open = None
        self.bought = 0
        self.done = False
        self.cost = 0

    def on(self, ctx):
        if not self.on_code or self.done:
            return
        P = self.P
        if self.t_open is None:
            self.t_open = ctx.t
            self.p0 = ctx.p
            return
        tod = (ctx.t - self.t_open) / 60
        if self.bought and P["stop"] > 0:
            avg = self.cost / self.bought
            if ctx.p <= avg * (1 - P["stop"] / 100):
                ctx.sell_all()
                self.done = True
                return
        if tod < P["t_entry"] or tod >= P["t_last"] or self.bought >= P["n"]:
            return
        r = (ctx.p / self.p0 - 1) * 100
        if not (P["thr"] <= r < P["thr_hi"] or (P["thr_dn"] is not None and r <= P["thr_dn"])):
            return
        if P["vwap_min"] is not None and ctx.feats()["vwap"] < P["vwap_min"]:
            return
        if P["twap"]:
            goal = int(P["n"] * min(1.0, (tod - P["t_entry"]) / max(1e-9, P["t_last"] - P["t_entry"] - 1))) + 1
            k = min(P["per"], goal - self.bought, P["n"] - self.bought)
            if k <= 0:
                return
        else:
            k = min(P["per"], P["n"] - self.bought)
        for _ in range(k):
            lid = ctx.buy()
            if lid is None:
                break
            self.bought += 1
            self.cost += ctx.lots()[-1]["buy"]


def make(prm):
    return Close(prm)
