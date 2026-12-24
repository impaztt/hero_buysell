"""e4(쉬는 날 쓰기) 공통: 지금 규칙(base_cal2)을 그대로 두고, 그 규칙이 돈을 쓰지 않는 때(쉬는 날 · 모든 밤)에 따로 매매를 붙인다.

겹치지 않게 하는 원칙
  · 하는 날 9시 1분에 base가 사려면 돈이 있어야 하므로, 맡겨 둔 종목(park)은 그때 판다(9시 1분 값, 늦게 사는 비용 그대로).
  · 밤 매매(nb)는 장 끝에 사서 다음 날 시가 단일가에 판다. base는 그 뒤 9시 1분에 사므로 시간이 겹치지 않는다.
  · 맡겨 두기(park)는 장 시작 전 시가 단일가에 산다(그날 판정을 모를 때). exit=None으로 들고 있다가 하는 날 · 밤 매매 때 판다.

PARAMS 열쇠
  code, frac, a, g, vt          base_cal2와 같다(code: 일반 233740, 퇴직연금 229200 · frac 0.7)
  park                          맡겨 둘 종목 코드(None이면 안 함). 퇴직연금에서 채권형(tab 6)이 아니면 위험자산 70% 한도 안에서만
  park2                         park가 위험자산일 때 나머지를 맡길 채권형(예: CD 357870, None이면 현금)
  park_rebuy                    하는 날 base를 사고 남은 돈을 9시 1분에 다시 맡길지
  park_trend                    0이면 늘. n>0이면 park 종목 종가가 n일 평균 위일 때만(장 시작 전, 어제까지의 값)
  nb_k                          밤 반등: 오늘 nb_code 종가 − 어제 종가 < −nb_k × 직전 5일 하루 폭이면 장 끝에 사서 다음 날 시가에 판다(99 = 안 함)
  nb_code, nb_frac, nb_vt       밤 반등 종목 · 비율(× 출렁임 비율)
  nb_src                        "self"(nb_code의 등락), "KOSDAQ"(코스닥 지수 등락 ÷ 지수 자체의 5일 폭), "BOTH"(코스닥 · 코스피 둘 다)
  nb_park_close                 밤 반등 때 맡긴 것을 장 끝에 팔고 남은 돈을 장 끝에 다시 맡길지
  nb_vix                        밤 반등을 VIX(그날 앞의 미국 장 종가)가 이 값 이상일 때만(0 = 안 봄)
  keep, keep_code               늘 CD에 두는 몫(하는 날 · 밤 반등에도 팔지 않음, 60거래일마다 시험대가 팔면 다음 날 다시 삼). 퇴직연금 0.3
"""
import bisect
import json
import os

from sim.day_eval import Buy, Sell, DATA

_VIX = None


def vix_before(day):
    """한국 날 day의 장 끝에 알 수 있는 가장 늦은 VIX 종가 = day보다 앞선 미국 날의 종가(collect/data/dayraw.json)."""
    global _VIX
    if _VIX is None:
        p = os.path.join(DATA, "long", "VIX.csv")     # collect/naver_index.py가 날마다 받는다(S&P500 거래일에 맞춤)
        if os.path.exists(p):
            import csv
            S = {r["date"]: [float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])] for r in csv.DictReader(open(p, encoding="utf-8"))}
        else:
            from sim.uscal import align
            R = json.load(open(os.path.join(DATA, "dayraw.json"), encoding="utf-8"))["S"]
            S = align(R["vix"], sorted(R["spx"]))
        ks = sorted(S)
        _VIX = (ks, [S[k][3] for k in ks])
    ks, vs = _VIX
    j = bisect.bisect_left(ks, day) - 1
    return vs[j] if j >= 0 else None

BASE = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True,
        "park": None, "park2": None, "park_rebuy": True, "park_trend": 0,
        "nb_k": 99.0, "nb_code": "233740", "nb_frac": 1.0, "nb_vt": True, "nb_src": "self", "nb_park_close": False,
        "nb_exit": "open", "keep": 0.0, "keep_code": None, "nb_vix": 0.0}


CDPOOL = ["459580", "357870", "423160", "449170", "481050", "455890"]   # CD · KOFR · 머니마켓만(단기채권은 2022년 금리 오름에 잃어 뺐다)


def pick_park(V, pk):
    """park가 목록이면 그 가운데 직전 20일 거래대금이 가장 큰 것(그날 살 수 있는 것)."""
    if isinstance(pk, (list, tuple)):
        ok = set(V.codes())
        c = [(V.amt(x) or 0, x) for x in pk if x in ok]
        return max(c)[1] if c else None
    return pk


def _idx_z(V, name):
    """지수의 오늘 등락(%) ÷ 직전 5일 하루 폭(%). 장 끝에만."""
    t, y = V.index(name, 0), V.index(name, 1)
    if not t or not y or t[3] is None:
        return None
    rng = []
    for j in range(1, 6):
        b = V.index(name, j)
        if b and b[1] is not None and b[0]:
            rng.append((b[1] - b[2]) / b[0] * 100)
    if len(rng) < 3:
        return None
    return (t[3] / y[3] - 1) * 100 / (sum(rng) / len(rng))


def _bond(V, code):
    m = V.meta(code)
    return bool(m) and m["tab"] == 6


class S:
    def __init__(self, p):
        self.p = p
        self._kq = None

    # ------------------------------------------------ 지금 규칙(base_cal2와 같은 판정)
    def base_go(self, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return False
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        if a is None:
            return False
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        return P["pup2"] >= a or gz >= g

    def base_w(self, V):
        return self.p["frac"] * (V.vw(self.p["code"]) if self.p["vt"] else 1.0)

    # ------------------------------------------------ 맡겨 두기
    def _free(self, V):
        E = V.equity()
        return (V.book.cash / E) if E > 0 else 0.0

    def _risky_used(self, V):
        E = V.equity()
        tot = 0.0
        for q in V.positions():
            if not _bond(V, q["code"]):
                p = V.book.pos[q["id"]]
                tot += p["qty"] * V.book._q(p, V.i, V.phase) / E
        return tot

    def park_orders(self, V, free=None):
        """지금 남는 돈을 맡기는 주문."""
        out = []
        pk = pick_park(V, self.p["park"])
        if not pk:
            return out
        free = self._free(V) if free is None else free
        if free < 0.01:
            return out
        ok = True
        n = self.p["park_trend"]
        if n and not V.bar(pk, 1):
            ok = False
        if n:
            h = [x for x in V.hist(pk, n) if x is not None]
            last = V.bar(pk, 1)
            ok = len(h) >= n * 0.8 and last is not None and last[3] >= sum(h) / len(h)
        if _bond(V, pk) or V.account != "pen":
            w1 = free if ok else 0.0
        else:
            w1 = max(0.0, min(free, 0.7 - self._risky_used(V))) if ok else 0.0
        if w1 > 0.01:
            out.append(Buy(pk, w1 * 0.9995, None, tag="park"))
        rest = free - w1
        p2 = pick_park(V, self.p["park2"])
        if p2 and rest > 0.01:
            out.append(Buy(p2, rest * 0.9995, None, tag="park2"))
        return out

    def sell_park(self, V):
        return [Sell(q["id"]) for q in V.positions() if q["tag"] in ("park", "park2")]

    # ------------------------------------------------ 밤 반등
    def nb_go(self, V):
        k = self.p["nb_k"]
        if k >= 50:
            return False
        if self.p["nb_src"] in ("KOSDAQ", "BOTH"):
            names = ("KOSDAQ",) if self.p["nb_src"] == "KOSDAQ" else ("KOSDAQ", "KOSPI")
            for nm in names:
                z = _idx_z(V, nm)
                if z is None or not z < -k:
                    return False
            r, v5 = -1.0, 0.0      # 아래 비교를 통과시키려는 값
        else:
            c = self.p["nb_code"]
            t, y, v5 = V.bar(c, 0), V.bar(c, 1), V.vol5(c)
            if not t or not y or t[3] is None or not v5:
                return False
            r = (t[3] / y[3] - 1) * 100
        if self.p["nb_src"] not in ("KOSDAQ", "BOTH") and not r < -k * v5:
            return False
        if self.p["nb_vix"] > 0:
            vx = vix_before(V.day)
            if vx is None or vx < self.p["nb_vix"]:
                return False
        return True

    def nb_w(self, V):
        c = self.p["nb_code"]
        w = self.p["nb_frac"] * (V.vw(c) if self.p["nb_vt"] else 1.0)
        if V.account == "pen" and not _bond(V, c):
            w = min(w, 0.7)
        return w

    # ------------------------------------------------ 세 때
    def at_preopen(self, day, V):
        out = []
        free = self._free(V)
        kc = pick_park(V, self.p["keep_code"] or CDPOOL)
        if self.p["keep"] > 0 and kc and not any(q["tag"] == "keep" for q in V.positions()):
            w = min(self.p["keep"], free) * 0.9995
            if w > 0.005:
                out.append(Buy(kc, w, None, tag="keep"))
                free -= w
        return out + self.park_orders(V, free)

    def at_open(self, day, V):
        if not self.base_go(V):
            return []
        out = self.sell_park(V)
        wb = self.base_w(V)
        out.append(Buy(self.p["code"], wb, "close", tag="cal2"))
        pk = pick_park(V, self.p["park"])
        p2 = pick_park(V, self.p["park2"])
        if pk and self.p["park_rebuy"]:
            # 판 뒤의 남는 돈 = 1 − wb − (그 밖의 포지션). 맡긴 것만 있었다고 보고 어림한다.
            others = sum(1 for q in V.positions() if q["tag"] not in ("park", "park2"))
            if others == 0:
                rest = 1.0 - wb
                if not _bond(V, pk):
                    # 위험자산(미국 · 금 등)은 하는 날 남은 돈에 다시 넣지 않는다(다음 날 시가에). 채권형 park2만 넣는다.
                    if p2 and rest > 0.01:
                        out.append(Buy(p2, rest * 0.999, None, tag="park2"))
                elif rest > 0.01:
                    out.append(Buy(pk, rest * 0.999, None, tag="park"))
        return out

    def at_close(self, day, V):
        if not self.nb_go(V):
            return []
        out = self.sell_park(V)
        w = self.nb_w(V)
        ex = ("open", 1) if self.p["nb_exit"] == "open" else ("close", 1)
        out.append(Buy(self.p["nb_code"], w, ex, tag="nb"))
        pk = pick_park(V, self.p["park"])
        if pk and self.p["nb_park_close"] and 1.0 - w > 0.01 and _bond(V, pk):
            out.append(Buy(pk, (1.0 - w) * 0.999, None, tag="park"))
        return out


def make(p):
    return S(dict(BASE, **p))
