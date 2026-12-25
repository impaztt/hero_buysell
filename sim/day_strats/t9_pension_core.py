"""팀 9 · pension(퇴직연금 전용 설계) 첫 바퀴의 시험용 전략. 주문 없음. 탐색 결과이지 추천이 아니다.

지금 규칙(base_cal2: 오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭 → 9시 1분쯤 사서 종가 단일가)의 판정은 그대로 두고 퇴직연금 계좌에서 바꿀 수 있는 것만 바꾼다.

PARAMS
  codes      [[종목, 몫], …]  낮 층에 살 종목과 몫(× 그 종목의 출렁임 비율 vw). 기본 229200 70%                         (P4 살 종목)
  judge      "open"      지금 그대로(9시 시가 뒤 판정 → 9시 1분쯤 산다)
             "pre_stale" 어제의 판정이 '산다'였으면 오늘 시가 단일가에 산다(장 시작 전에 미리 넣는 주문)                    (P3 N1)
             "pre_nq"    간밤 나스닥 종합 등락 ≥ k × 직전 20일 |등락| 평균이면 시가 단일가에 산다                           (P3 N2)
             "pre_nq_pup" 간밤 나스닥 > 0 이고 어제의 오를 가능성 ≥ 그해 기준 − da 이면 시가 단일가에 산다                   (P3 N3)
  keep, keep_code   늘 두는 몫과 종목(퇴직연금의 30%). 한 번 사서 그대로 둔다(시험대가 60거래일마다 팔면 다음 날 시가 단일가에 다시 산다) (P5)
  park, park_n, park_w   쉰 날이 park_n일 이어지면 다음 날 시가 단일가에 park 종목을 park_w만큼 사 두고, '산다'인 날 9시 1분에 판다 (P6)
                         (park은 judge "open"에서만. 판 돈으로 같은 9시 1분에 낮 층을 사는 것은 '매도 대금을 바로 쓸 수 있다'는 가정이다)
미리 넣는 판(pre_*)은 그날의 시가 · 판정 값을 쓰지 않는다: 어제까지의 판단 값(V.pup_hist)과 그날보다 앞선 미국 날짜의 나스닥 종가만 본다.

  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t9_pension_core.py --account pen
  … --params '{"judge":"pre_nq","k":1.0}'   … --params '{"park":"357870","park_n":3}'   … --params '{"codes":[["229200",0.35],["091160",0.35]]}'
"""
import bisect
import csv
import os

from sim.day_eval import Buy, Sell, DATA

PARAMS = {"codes": [["229200", 0.7]], "vt": True, "a": None, "g": None, "judge": "open", "k": 1.0, "da": 0.03,
          "keep": 0.3, "keep_code": "357870", "park": None, "park_n": 3, "park_w": 0.7}
GRID = {}

_NQ = None


def nq_before(day, n=20):
    """한국 날 day의 아침에 아는 간밤 나스닥 종합: (등락 %, 그 앞 n일 |등락| 평균 %). 자료가 없으면 None."""
    global _NQ
    if _NQ is None:
        p = os.path.join(DATA, "long", "NASDAQ.csv")
        if not os.path.exists(p):
            _NQ = ([], [])
        else:
            with open(p, encoding="utf-8") as f:
                R = [(r["date"], float(r["c"])) for r in csv.DictReader(f) if float(r["c"]) > 0]
            _NQ = ([r[0] for r in R], [r[1] for r in R])
    ks, cs = _NQ
    j = bisect.bisect_left(ks, day) - 1          # day보다 앞선 마지막 미국 날짜(그 장은 한국 day의 새벽에 끝났다)
    if j < n + 1:
        return None
    r = (cs[j] / cs[j - 1] - 1) * 100
    ab = [abs(cs[i] / cs[i - 1] - 1) * 100 for i in range(j - n, j)]
    return r, sum(ab) / len(ab)


class S:
    def __init__(self, p):
        self.p = p
        self.rest = 0            # 어제까지 이어진 쉰 날 수

    def _ag(self, V):
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        return a, (99.0 if g is None else g)

    def _buys(self, V, exit_="close"):
        out = []
        for code, frac in self.p["codes"]:
            w = frac * (V.vw(code) if self.p["vt"] else 1.0)
            out.append(Buy(code, w, exit_, tag="day"))
        return out

    def _has(self, V, tag):
        return [q for q in V.positions() if q["tag"] == tag]

    def at_preopen(self, day, V):
        p, out = self.p, []
        if p["keep"] and p["keep_code"] and not self._has(V, "keep"):
            out.append(Buy(p["keep_code"], p["keep"], None, tag="keep"))
        j = p["judge"]
        if j == "open":
            if p["park"] and self.rest >= p["park_n"] and not self._has(V, "park"):
                out.append(Buy(p["park"], p["park_w"], None, tag="park"))
            return out
        a, g = self._ag(V)
        if a is None:
            return out
        go = False
        y2, yg, yv = V.pup_hist(1, "pup2")[-1:], V.pup_hist(1, "gap")[-1:], V.pup_hist(1, "vol5")[-1:]
        y2 = y2[0] if y2 else None
        if j == "pre_stale":
            if y2 is not None:
                gz = (yg[0] / yv[0]) if yv and yv[0] else 0.0
                go = y2 >= a or gz >= g
        else:
            q = nq_before(day)
            if q is not None:
                if j == "pre_nq":
                    go = q[0] >= p["k"] * q[1]
                elif j == "pre_nq_pup":
                    go = q[0] > 0 and y2 is not None and y2 >= a - p["da"]
        return out + (self._buys(V) if go else [])

    def at_open(self, day, V):
        if self.p["judge"] != "open":
            return []
        P = V.pup()
        a, g = self._ag(V)
        if not P or P.get("pup2") is None or a is None:
            self.rest += 1
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if P["pup2"] >= a or gz >= g:
            self.rest = 0
            return [Sell(q["id"]) for q in self._has(V, "park")] + self._buys(V)
        self.rest += 1
        return []


def make(p):
    return S(dict(PARAMS, **p))
