"""f6 · 기계학습으로 고르는 사팔사팔: 체결마다 '지금 사면 T초 안에(또는 +g칸 익절로) 얼마 남나'를 나무 모형(GBM)으로 맞혀, 높게 나올 때만 산다.

모형: sim/sapal_strats/f6_models/<model>_all.json(찾는 날 전부로 배움) · <model>_fold<k>.json(날짜를 3묶음으로 나눠 그 날이 든 묶음을 빼고 배움).
  fold=True이면 그날을 보지 않은 묶음 모형을 쓴다 → 찾는 날 안에서의 정직한(처음 보는 날) 성적. 채점 날에는 fold=False(전체 모형).
특징: f6_feat.features(그 순간까지의 체결 · 끝난 분의 값만). 라벨(배울 때): 시험대와 똑같은 보수적 체결로 센 한 묶음의 손익 %.
  thr    예측 손익(%, 그날 첫 값 대비 한 묶음)이 이보다 커야 산다
  g      익절 칸(999 = 익절 주문 없음)     T   산 뒤 T초가 지나면 시장가로 판다
  gap    마지막으로 산 뒤 몇 초는 다시 사지 않는다      size   한 번에 몇 묶음
  every  체결 몇 개마다 모형을 계산하나(1 = 모두)       codes  이 종목들에서만(빈 목록 = 모두)
  tod_max  장 시작 뒤 몇 분까지만 산다(0 = 끝까지)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f6_feat as FF  # noqa: E402

PARAMS = {"model": "m999_180", "fold": False, "thr": 0.35, "g": 999, "T": 180, "gap": 0, "size": 1, "every": 1, "codes": [], "tod_max": 0}
_CACHE = {}
_PRED = {}
MDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f6_models")


def _model(name):
    if name not in _CACHE:
        _CACHE[name] = FF.Forest(os.path.join(MDIR, name + ".json"))
    return _CACHE[name]


def pick(model, fold, d):
    if fold:
        for k in range(3):
            m = _model("%s_fold%d" % (model, k))
            if d in m.meta.get("dates", []):
                return m
        return None                      # 배울 때 없던 날(채점 날)에는 묶음 모형이 없다 → 사지 않는다
    return _model(model + "_all")


class GBM:
    def __init__(self, prm):
        self.p = prm

    def start(self, day):
        p = self.p
        self.m = pick(p["model"], p["fold"], day.d) if (not p["codes"] or day.code in p["codes"]) else None
        self.last = -10 ** 9

    def on(self, ctx):
        p = self.p
        t = ctx.t
        if ctx._lots:
            for L in ctx.lots():
                if t >= L["t"] + p["T"]:
                    ctx.sell(L["id"])
        if self.m is None or ctx.i % p["every"]:
            return
        if len(ctx._lots) >= ctx.max_lots or t - self.last < p["gap"]:
            return
        f = ctx.feats()
        if p["tod_max"] and f["tod"] > p["tod_max"]:
            return
        key = (id(self.m), ctx.day.code, ctx.day.d, ctx.i)          # 같은 날을 여러 설정으로 돌릴 때 예측을 다시 세지 않는다(값은 같다)
        y = _PRED.get(key)
        if y is None:
            y = _PRED[key] = self.m.predict(FF.features(ctx.day, ctx.i, f))
        if y <= p["thr"]:
            return
        self.last = t
        for _ in range(p["size"]):
            lid = ctx.buy()
            if lid is None:
                break
            if p["g"] < 999:
                ctx.limit_sell(lid, ctx._lots[lid][0] + p["g"])


def make(prm):
    return GBM(prm)
