"""팀 9 · day(2026-12-25) — 지금 규칙 그대로 사되, 전날 외국인이 크게 판 다음 날은 낮 몫을 줄인다. 주문 없음. 찾는 기간의 후보일 뿐 통과한 것이 아니다.

  판정    지금과 같다: 오를 가능성 pup2 ≥ a 또는 간격 ≥ g × vol5(a · g는 rethink.json의 그해 값)
  넣는 돈  frac × vw × m.  m = fz_mult (fz < fz_cut일 때), 아니면 1
           fz = (코스닥 외국인 순매수 z + 선물 외국인 순매수 z) ÷ 2,  z = 전날 값 ÷ 직전 60일(그날 포함) 표준편차
           수급은 장 뒤에 확정되므로 그날 아침에는 전날까지의 값만 쓴다(collect/data/newinfo/flow/KOSDAQ.csv · FUT.csv)
  band > 0이면 pup2가 기준에서 band 안인 날(간격 다리로 사는 날 제외)은 위든 아래든 band_w만큼만 산다(H6, 기본 꺼짐)

찾는 기간(~ 2025-06-30)에서 본 것(sim/t9/day_size.py flow, collect/data/team9/day/flow.txt):
  산 날 가운데 fz < −0.5인 날은 2021 ~ 2025-06 45일 평균 −0.32%(그 밖 87일 +1.41%), 2019 ~ 2020 25일 −1.09%(그 밖 54일 +1.21%).
  다만 변수를 고른 뒤에 만든 값이고(두 기간 모두 본 뒤), 미리 보지 않은 지수 대용 2008 ~ 2018에서는 같은 방향이되 약했다(t −0.1 ~ −0.8), 2024 ~ 2025-06에는 차이가 줄었다.

  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t9_day_flowsize.py --from 20210101
  … --params '{"fz_mult": 1.0}'   지금 규칙과 같은 값이 나와야 한다
  … --account pen --params '{"code":"229200","frac":0.7}'
"""
import bisect
import csv
import os
import statistics as st

from sim.day_eval import Buy

PARAMS = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True, "fz_cut": -0.5, "fz_mult": 0.5, "band": 0.0, "band_w": 0.5, "use": "both"}
GRID = {"fz_cut": [-1.0, -0.5, 0.0], "fz_mult": [0.0, 0.5, 1.0]}
NEW = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "collect", "data", "newinfo", "flow")


def _read(name):
    out = {}
    with open(os.path.join(NEW, name + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["foreign"] not in ("", None):
                out[r["date"]] = float(r["foreign"])
    return out, sorted(out)


class S:
    def __init__(self, p):
        self.p = p
        self.F = None           # 처음 쓸 때 읽는다(import할 때는 자료를 읽지 않는다)

    def z(self, name, day, n=60):
        X, ks = self.F[name]
        j = bisect.bisect_left(ks, day) - 1         # day보다 앞선 마지막 날(전날까지의 확정값)
        if j < n:
            return None
        w = [X[k] for k in ks[j - n + 1:j + 1]]
        sd = st.pstdev(w)
        return X[ks[j]] / sd if sd else None

    def fz(self, day):
        if self.F is None:
            self.F = {"KOSDAQ": _read("KOSDAQ"), "FUT": _read("FUT")}
        a, b = self.z("KOSDAQ", day), self.z("FUT", day)
        u = self.p.get("use", "both")
        if u == "spot":
            return a
        if u == "fut":
            return b
        return None if a is None or b is None else (a + b) / 2

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        if a is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        m = None
        if gz >= g:
            m = 1.0
        elif self.p["band"] and abs(P["pup2"] - a) < self.p["band"]:
            m = self.p["band_w"]
        elif P["pup2"] >= a:
            m = 1.0
        if not m:
            return []
        if self.p["fz_mult"] != 1.0:
            f = self.fz(day)
            if f is not None and f < self.p["fz_cut"]:
                m *= self.p["fz_mult"]
        w = self.p["frac"] * m * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)
        return [Buy(self.p["code"], w, "close", tag="cal2")] if w > 0 else []


def make(p):
    return S(dict(PARAMS, **p))
