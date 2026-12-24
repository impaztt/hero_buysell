"""하루 멈춤을 얹는 껍데기(§4-62, 1분봉 시험대 sim/sapal_min.py용 · 주문 없음). 안의 전략은 그대로 두고 그날을 일찍 끝낸다.

  take  그날 손익(들고 있는 것의 평가 포함, 계좌 대비 %)이 +take에 닿으면 전부 팔고 그날 끝(mode "T").
        mode "R"이면 실현한 이익이 +take에 닿을 때 새로 사지만 않는다(들고 있는 것은 걸어 둔 매도 · 장 끝 정리 그대로).
  cut   그날 손익(평가 포함)이 −cut에 닿으면 전부 팔고 그날 끝.
판단은 1분봉이 끝날 때 하고, 파는 값은 그 분 종가 − 1칸(시험대의 시장가)이다. 평가도 같은 값 · 수수료로 한다.

  python3 -m sim.sapal_min sim/sapal_strats/x_daystop.py --params '{"inner": "m_base.py", "take": 0.5}'
  python3 -m sim.sapal_min sim/sapal_strats/x_daystop.py --params '{"inner": "k_final.py", "inner_params": {"size": 20}, "cut": 0.5}'

결과(2025-12-01 ~ 2026-12-24 262일, 233740, 계좌 대비 합 · 가장 나쁜 날):
  처음 규칙 그대로 −65.9% · −3.21% | +0.5% 벌면 그만 −64.9% · −3.21%(닿은 날 13일) | +0.1% −44.0% · −3.21%(157일)
  | −0.5% 잃으면 그만 −47.6% · −0.81%(멈춘 날 117일) | 둘 다 −46.8% · −0.81%
  최종 후보 묶음 20% 그대로 +17.5% · −3.21% | +0.5% 벌면 그만 +16.0% · −3.21% | −0.5% 잃으면 그만 −6.1% · −1.24%
벌면 그만은 잃는 날을 건드리지 못한다(크게 잃은 날은 목표에 닿은 적이 없는 날이다). 잃으면 그만은 가장 나쁜 날을 줄이지만
처음 규칙은 여전히 큰 손실이고, 최종 후보는 두면 돌아왔을 날까지 끊어 플러스가 마이너스가 된다. 플러스로 바꾼 조합은 없다.
"""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = {"inner": "m_base.py", "inner_params": {}, "take": None, "mode": "T", "cut": None}
FEE, MAX_LOTS = 0.00015, 100          # 시험대(sim/sapal_min.py)와 같은 값. web/sim/build_sapal.py가 돌 때마다 맞는지 본다
_MOD = {}


def _inner(name):
    if name not in _MOD:
        spec = importlib.util.spec_from_file_location("daystop_inner_" + name.replace(".", "_"), os.path.join(HERE, os.path.basename(name)))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _MOD[name] = m
    return _MOD[name]


class S:
    def __init__(self, p):
        m = _inner(p["inner"])
        self.inner = m.make(dict(getattr(m, "PARAMS", {}), **(p.get("inner_params") or {})))
        self.take, self.mode, self.cut = p.get("take"), p.get("mode") or "T", p.get("cut")

    def start(self, day):
        self.inner.start(day)
        self.stop, self.liq, self.hit, self.hit_m, self.peak, self.trough = False, False, None, None, 0.0, 0.0

    def on_bar(self, ctx):
        t, c = ctx.day.tick, ctx.bar[4]
        s = c - t                                                     # 지금 판다면 받는 값
        un = sum((s - L["buy"] - (L["buy"] + s) * FEE) / L["buy"] * L["size"] / MAX_LOTS * 100 for L in ctx.lots())
        tot = ctx.pnl + un
        self.peak, self.trough = max(self.peak, tot), min(self.trough, tot)
        if not self.stop:
            if self.take is not None and (tot if self.mode == "T" else ctx.pnl) >= self.take:
                self.stop, self.liq, self.hit, self.hit_m = True, self.mode == "T", "take", ctx.m
            elif self.cut is not None and tot <= -self.cut:
                self.stop, self.liq, self.hit, self.hit_m = True, True, "cut", ctx.m
        if self.stop:
            if self.liq:
                for L in ctx.lots():
                    ctx.sell(L["id"])                                 # 이 분에 산 묶음은 다음 분에 팔린다(시험대의 규칙)
            return
        self.inner.on_bar(ctx)


def make(p):
    return S(dict(PARAMS, **p))
