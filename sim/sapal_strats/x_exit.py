"""파는 법 껍데기(§4-64, 1분봉 시험대 sim/sapal_min.py): 사는 것은 안의 전략(기본 m_base.py)에 맡기고 파는 법만 바꾼다. 주문 없음.

  g      익절 지정가 칸 수. None이면 지정가를 걸지 않는다(아래 규칙이나 장 끝에만 판다)
  trail  산 뒤의 고점에서 trail칸 내려오면 판다. arm칸 이상 오른 적이 있을 때부터 본다
  stop   산 값에서 stop칸 내려가면 판다
  be     be칸 오른 적이 있으면 산 값 아래로 내려올 때 판다(본전 지키기)
  tmax   산 뒤 tmax분이 지나도 안 팔렸으면 판다
시험대에서 지정가가 아닌 매도는 '그 분 종가 − 한 칸'뿐이다: 선을 그 분 종가가 넘었을 때 그 값에 판다(선에 걸어 둔 주문보다 불리할 수도, 유리할 수도 있다).
"""
import importlib.util
import os

PARAMS = {"inner": "m_base.py", "inner_params": {}, "g": 5, "trail": None, "arm": 0, "stop": None, "be": None, "tmax": None}
FAR = 10 ** 6


def _load(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    spec = importlib.util.spec_from_file_location("x_exit_" + os.path.splitext(name)[0], path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class S:
    def __init__(self, p):
        self.p = p
        m = _load(p["inner"])
        ip = dict(getattr(m, "PARAMS", {}), **p["inner_params"])
        ip["g"] = p["g"] if p["g"] is not None else FAR
        self.inner = m.make(ip)

    def start(self, day):
        self.inner.start(day)
        self.hi = {}

    def on_bar(self, ctx):
        self.inner.on_bar(ctx)
        p, t = self.p, ctx.day.tick
        h, c = ctx.bar[2], ctx.bar[4]
        for L in ctx.lots():
            lid, b = L["id"], L["buy"]
            if L["m"] == ctx.m:                                  # 이 분에 산 묶음: 다음 분부터 본다
                self.hi[lid] = b
                continue
            hi = self.hi[lid] = max(self.hi.get(lid, b), h)
            out = False
            if p["stop"] is not None and c <= b - p["stop"] * t:
                out = True
            elif p["be"] is not None and hi >= b + p["be"] * t and c < b:
                out = True
            elif p["trail"] is not None and hi >= b + p["arm"] * t and c <= hi - p["trail"] * t:
                out = True
            elif p["tmax"] is not None and ctx.m - L["m"] >= p["tmax"]:
                out = True
            if out:
                ctx.sell(lid)
                self.hi.pop(lid, None)


def make(p):
    return S(p)
