"""x5(산 날 키우기) 공통: 추천 구성(지금 규칙 + 밤 층 B, e4_common)은 그대로 두고, '산다'인 날에만 셋을 더한다(각각 끌 수 있다).

  add_k    오르면 더 산다: 9시 1분에 출렁임 비율(vw)만큼 산 뒤, 값이 9시 1분 값 + add_k × 직전 5일 하루 폭에 닿으면 그날 놀던 돈으로 더 사서 같이 종가에 판다(99 = 안 함).
           체결 = 닿은 값 × (1 + 호가 반 칸 + 0.05%)(정지 매수). 그날 고가가 닿은 값 이상이면 체결로 본다. 처음부터 다 사는 것이 아니라 오른 날에만 돈을 더 쓴다.
           add_to: 더 산 뒤의 합 한도(1.0 = 있는 돈 전부, 퇴직연금은 위험자산 0.7), add_vk: 합 한도를 add_vk × vw로도 막는다(99 = 안 막음).
  pre      9시 전에 미리 산다: 장 시작 전에 아는 것만으로 낸 '오늘 산다가 될 확률' P(go)(collect/data/team4/x5/pgo*.json, 만드는 법은 t4_x5_pgo.py)가 pre 이상이면
           시가 단일가에 산다(늦게 사는 비용이 없다). 9시에 판정해 '쉰다'면 9시 1분쯤 늦게 파는 비용을 내고 되판다. 1.01 = 안 함.
  ag       "rec" | "pen": 산 날을 기준선(추천 구성 / 퇴직연금)과 똑같이 두고 더한 것만 견줄 때(아래 AG).
  wk       산 날이 약하게 끝나면(종가가 그날 범위의 아래쪽 wk 안) 팔지 않고 다음 날 시가 단일가까지 든다(이미 든 것이라 사는 비용이 없다). 0 = 안 함.
  sz       넣는 돈의 출렁임 값: "v5"(지금 규칙, 직전 5일 폭) | "har"(직전 1 · 5 · 20일 폭과 VIX로 그날 폭을 예측한 값, collect/data/team4/x5/har_<종목>.json).

돈이 겹치지 않게: 더 사는 돈은 그날 9시의 현금에서 처음 산 몫을 뺀 것(밤 층은 아침 시가에 이미 팔렸다). 더 산 몫도 그날 종가에 팔리므로 밤 층의 돈과 겹치지 않는다.
시험대는 장중 정지 매수를 모르므로 장 끝 단계에서 '닿은 값에 산 거래'를 장부에 직접 넣고 종가에 판다(수수료 · 비용 두 배 · 세금은 시험대의 것을 그대로 씀).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C  # noqa: E402

from sim.day_eval import Buy, Sell, SLIP_K, CLOSE_EXTRA, half_tick, DATA  # noqa: E402

DIR = os.path.join(DATA, "team4", "x5")
BASE = dict(C.BASE, code="233740", frac=1.0, nb_k=99.0, nb_code="233740", nb_src="KOSDAQ", nb_vix=20.0, nb_frac=0.5,
            add_k=99.0, add_to=1.0, add_vk=99.0, pre=1.01, sz="v5", ag=None, wk=0.0)
# 산 날을 기준선과 똑같이 두려고 쓰는 해마다의 a · g: 추천 구성(e4_nbv --wf)과 퇴직연금(e4_pen_cdonly --wf)이 해마다 그 앞의 해들로 고른 값(2026-12-21 v5_gen_rec · v5_pen_cd의 pick).
# 고르는 데만 쓰는 2020 · 2021년에는 2022년 값을 쓴다. ag=None이면 a · g(GRID) → 없으면 rethink.json의 그해 값.
AG = {"rec": {"2020": (0.6, 99.0), "2021": (0.6, 99.0), "2022": (0.6, 99.0), "2023": (0.6, 0.5), "2024": (0.58, 0.5), "2025": (0.58, 0.5), "2026": (0.58, 0.5)},
      "pen": {"2020": (0.6, 99.0), "2021": (0.6, 99.0), "2022": (0.6, 99.0), "2023": (0.6, 0.8), "2024": (0.6, 0.5), "2025": (0.58, 0.5), "2026": (0.58, 0.5)}}
_F = {}


def _file(name):
    if name not in _F:
        p = os.path.join(DIR, name)
        _F[name] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _F[name]


class S(C.S):
    def __init__(self, p):
        super().__init__(p)
        self.t = None          # 그날: (날, 처음 산 비율, 처음 산 값(비용 1배 모형), 더 살 수 있는 비율, 그때의 가진 돈)

    def ag(self, V):
        if self.p["ag"]:
            return AG[self.p["ag"]].get(V.day[:4], (None, None))
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        return a, g

    def base_go(self, V):
        P = V.pup()
        a, g = self.ag(V)
        if not P or P.get("pup2") is None or a is None:
            return False
        return P["pup2"] >= a or (P["gap"] / P["vol5"] if P.get("vol5") else 0.0) >= g

    def base_w(self, V):
        c = self.p["code"]
        if not self.p["vt"]:
            return self.p["frac"]
        if self.p["sz"] == "har":
            h = _file("har_%s.json" % c).get(V.day)
            if h:
                return self.p["frac"] * min(1.0, h[1] / h[0])
        return self.p["frac"] * V.vw(c)

    def pgo(self, V):
        x = _file("pgo.json").get(V.day)
        a, g = self.ag(V)
        if not x or a is None:
            return 0.0
        n = len(x["ps"])
        return sum(1 for p, z in zip(x["ps"], x["gs"]) if p >= a or z >= g) / n

    # ------------------------------------------------ 장 시작 전
    def at_preopen(self, day, V):
        out = super().at_preopen(day, V)
        self.t = None
        if self.p["pre"] <= 1 and self.pgo(V) >= self.p["pre"]:
            out = [x for x in out if x.tag == "keep"] + [Buy(self.p["code"], self.base_w(V), None if self.p["wk"] else "close", tag="auc")]
        return out

    # ------------------------------------------------ 9시 시가 뒤
    def at_open(self, day, V):
        c = self.p["code"]
        held = [q for q in V.positions() if q["tag"] == "auc"]
        go = self.base_go(V)
        if not go:
            return [Sell(q["id"]) for q in held]
        E, w, o = V.equity(), self.base_w(V), V.open(c)
        free = V.book.cash / E
        px = o * (1 + (SLIP_K * (V.vol5(c) or 3.0) + half_tick(o)) / 100) if o else None      # 미리 샀든 9시 1분에 샀든 같은 기준값(9시 1분 모형 값)
        if held:
            out, rest = [], free
        else:
            out, rest = [Buy(c, w, None if self.p["wk"] else "close", tag="cal2")], free - w
        if self.p["add_k"] < 50 and o:
            cap = self.p["add_to"]
            if self.p["add_vk"] < 50:
                cap = min(cap, self.p["add_vk"] * w)
            if V.account == "pen":
                cap = min(cap, 0.7)
            self.t = (day, w, px, max(0.0, min(rest, cap - w)), E)
        return out

    # ------------------------------------------------ 장 끝: 더 산 몫을 넣고, 밤 층
    def at_close(self, day, V):
        t, held_over = self.t, 0.0
        weak = False
        if self.p["wk"]:
            b = V.bar(self.p["code"], 0)
            weak = b is not None and b[1] is not None and b[1] > b[2] and (b[3] - b[2]) / (b[1] - b[2]) < self.p["wk"]
            for q in V.positions():
                if q["tag"] in ("cal2", "auc") and q["held"] == 0:
                    if weak:
                        V.book.pos[q["id"]]["exit"] = ("open", 1)
                        held_over += q["w"]
                    else:
                        V.book.sell(q["id"], V.i, b[3], "close")
        if t and t[0] == day and t[3] > 0.005:
            c, B = self.p["code"], V.book
            b, v5 = V.bar(c, 0), V.vol5(c)
            if b and b[1] is not None and v5:
                L = t[2] * (1 + self.p["add_k"] * v5 / 100)
                if b[1] >= L:
                    px = L * (1 + B.k * (half_tick(L) + CLOSE_EXTRA) / 100)
                    alloc = min(t[3] * t[4], B.cash)
                    B.cash -= alloc
                    B.nid += 1
                    B.pos[B.nid] = {"id": B.nid, "code": c, "qty": alloc / (px * (1 + B.k * 0.015 / 100)), "px": px, "alloc": alloc, "w": t[3], "i0": V.i,
                                    "ph0": "open", "exit": "close", "stop": None, "take": None, "tag": "add"}
                    if weak:
                        B.pos[B.nid]["exit"] = ("open", 1)
                        held_over += t[3]
                    else:
                        B.sell(B.nid, V.i, b[3], "close")
        out = super().at_close(day, V)
        if held_over > 0:                                   # 이미 든 만큼은 밤 층이 또 사지 않는다
            for x in out:
                if isinstance(x, Buy) and x.tag == "nb":
                    x.w = max(0.0, x.w - held_over)
        return out


def make(p):
    return S(dict(BASE, **p))
