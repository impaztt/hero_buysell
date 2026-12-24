"""e3(시간 늘리기) 공통 계산: 기본 규칙(base_cal2) 위에 '이어 들기 · 며칠 들기 · 장 끝에 사서 밤 들기'를 얹는다.

기본값은 base_cal2와 같다(9시 1분쯤 사서 그날 종가에 판다). 바꿀 수 있는 것:
  hold      None → 그날 종가에 판다(기본). 정수 N → 신호가 난 날 뒤 N번째 날에 판다(아래 xmode의 때에).
            들고 있는 동안 새 신호가 나면 그날부터 다시 센다(파는 날 = 가장 늦은 것).
  hold_gap  크게 올라 시작해 산 날(간격 ÷ 하루 폭 ≥ g)의 N. 주지 않으면 hold.
  hold_pup  오를 가능성으로만 산 날의 N. 주지 않으면 hold.
  xmode     "xo"   N번째 날 아침 시가 단일가에 판다(장 시작 전에 정함, 비용 없음).
            "x901" N번째 날 9시 1분쯤 판다(그날 신호면 이어 든다). 늦게 파는 비용을 낸다.
            "xc"   N번째 날 종가에 판다(시험대는 장 끝 결정 비용을 물린다: 종가 − 반 칸 − 0.05%).
  xpup      들고 있는 날 아침 오를 가능성이 이것보다 낮고 신호가 아니면 9시 1분쯤 판다(None이면 안 함).
  xgap      들고 있는 날 아침 간격 ÷ 하루 폭이 이것보다 낮으면(크게 내려 시작) 9시 1분쯤 판다.
  stopk     손절 = stopk × 직전 5일 하루 폭(%), 산 값 대비. None이면 없음.
  add       들고 있을 때 새 신호가 나면 남은 자리만큼 더 산다.
  night     장 끝에 사서 다음 날 시가에 파는 밤 들기 조건(아래 night_ok), None이면 안 함.
  ncode     밤 들기 종목(None이면 code).
  nexit     밤 들기를 파는 때: ["open", 1] 다음 날 시가(기본) · ["close", 1] 다음 날 종가.
  tma       며칠 들기는 전날 종가가 tma일 평균 위일 때만(아니면 그날 종가에 판다). None이면 늘.
  xma       들고 있는 동안 전날 종가가 xma일 평균 아래로 내려가면 그날 아침 시가 단일가에 판다.
"""
from sim.day_eval import Buy, Sell

DEFAULT = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True,
           "hold": None, "hold_gap": "same", "hold_pup": "same", "xmode": "xo", "xpup": None, "xgap": None, "stopk": None, "add": False,
           "night": None, "ncode": None, "nexit": ["open", 1], "nfrac": 1.0, "nvt": True, "nma": 120, "nclv": 0.33, "nday": -2.0,
           "day": True, "tma": None, "xma": None, "xstrong": None}


def sig(V, p):
    """→ (산다?, 종류 "gap" | "pup" | None, 판단 값)"""
    P = V.pup()
    if not P or P.get("pup2") is None:
        return False, None, P
    plan = V.plan() or {}
    a = p["a"] if p["a"] is not None else plan.get("a")
    g = p["g"] if p["g"] is not None else plan.get("g")
    if a is None:
        return False, None, P
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    if gz >= g:
        return True, "gap", P
    if P["pup2"] >= a:
        return True, "pup", P
    return False, None, P


def prev_ma_ok(V, code, k):
    """전날 종가 > 전날까지 k일 평균? (장 시작 전에 안다) 자료가 모자라면 None."""
    xs = V.hist(code, k, "c")
    if any(x is None for x in xs):
        return None
    return xs[-1] > sum(xs) / k


def ma(V, code, k):
    xs = V.hist(code, k - 1, "c")
    c = V.close(code)
    if c is None or any(x is None for x in xs):
        return None
    return (sum(xs) + c) / k


class S:
    def __init__(self, p):
        self.p = dict(DEFAULT, **p)
        self.due = None        # 들고 있는 것을 팔 날의 번호
        self.today_sig = False
        self.last = None

    def _w(self, V, code, frac, vt):
        return frac * (V.vw(code) if vt else 1.0)

    def _mine(self, V, tag):
        return [x for x in V.positions() if x["tag"] == tag]

    def _n(self, kind):
        p = self.p
        k = p["hold_gap"] if kind == "gap" else p["hold_pup"]
        return p["hold"] if k == "same" else k

    def at_preopen(self, day, V):
        p = self.p
        if p["xma"] and self._mine(V, "h") and prev_ma_ok(V, p["code"], p["xma"]) is False:
            self.due = None
            return [Sell(x["id"]) for x in self._mine(V, "h")]
        if p["xmode"] == "xo" and self.due is not None and V.i >= self.due:
            self.due = None
            return [Sell(x["id"]) for x in self._mine(V, "h")]
        return []

    def at_open(self, day, V):
        p = self.p
        go, kind, P = sig(V, p)
        self.today_sig = go
        out = []
        held = self._mine(V, "h")
        if held and not go and P:
            bad = False
            if p["xpup"] is not None and P.get("pup2") is not None and P["pup2"] < p["xpup"]:
                bad = True
            if p["xgap"] is not None and P.get("vol5") and P["gap"] / P["vol5"] < p["xgap"]:
                bad = True
            if p["xmode"] == "x901" and self.due is not None and V.i >= self.due:
                bad = True
            if bad:
                out += [Sell(x["id"]) for x in held]
                held = []
                self.due = None
        if not held and self.due is not None and p["xmode"] != "xc":
            self.due = None
        if go and p["day"]:
            self.last = V.i
            n = self._n(kind)
            if n is not None and p["tma"] and not prev_ma_ok(V, p["code"], p["tma"]):
                n = None
            w = self._w(V, p["code"], p["frac"], p["vt"])
            stop = p["stopk"] * (V.vol5(p["code"]) or 3.0) if p["stopk"] else None
            if held:
                if n is not None:
                    self.due = max(self.due or 0, V.i + n)
                if not p["add"]:
                    return out
            if n is None:
                if not held:
                    out.append(Buy(p["code"], w, "close", stop=stop, tag="d"))
            else:
                self.due = max(self.due or 0, V.i + n)
                out.append(Buy(p["code"], w, None, stop=stop, tag="h"))
        return out

    def night_ok(self, V):
        p = self.p
        code = p["ncode"][0] if isinstance(p["ncode"], (list, tuple)) else (p["ncode"] or p["code"])
        b = V.bar(code, 0)
        if not b or b[3] is None:
            return False
        o, h, l, c, _ = b
        rule = p["night"]
        if rule == "all":
            return True
        if rule == "sig":            # 오늘 신호가 난 날
            return self.today_sig
        if rule == "nosig":
            return not self.today_sig
        if rule == "weak":           # 종가가 그날 범위 아래쪽
            return h > l and (c - l) / (h - l) <= p["nclv"]
        if rule == "down":           # 그날 낮이 nday% 아래로 내림
            return (c / o - 1) * 100 <= p["nday"]
        if rule == "ma":             # 종가가 nma일 평균 위
            m = ma(V, code, p["nma"])
            return m is not None and c > m
        if rule == "ma_weak":
            m = ma(V, code, p["nma"])
            return m is not None and c > m and h > l and (c - l) / (h - l) <= p["nclv"]
        if rule == "ma_up":
            m = ma(V, code, p["nma"])
            return m is not None and c > m and c > o
        if rule == "sig_ma":
            m = ma(V, code, p["nma"])
            return self.today_sig and m is not None and c > m
        if rule == "sig_weak":
            return self.today_sig and h > l and (c - l) / (h - l) <= p["nclv"]
        if rule == "sig_notstrong":
            return self.today_sig and h > l and (c - l) / (h - l) < 1 - p["nclv"]
        if rule == "notstrong":      # 종가가 범위 위쪽이 아닌 날
            return h > l and (c - l) / (h - l) < 1 - p["nclv"]
        return False

    def at_close(self, day, V):
        p = self.p
        out = []
        if p["xmode"] == "xc" and self.due is not None and V.i >= self.due:
            out += [Sell(x["id"]) for x in self._mine(V, "h")]
            self.due = None
        elif p["xstrong"] is not None and self._mine(V, "h"):
            b = V.bar(p["code"], 0)
            if b and b[3] is not None and b[1] > b[2] and (b[3] - b[2]) / (b[1] - b[2]) >= p["xstrong"]:
                out += [Sell(x["id"]) for x in self._mine(V, "h")]
                self.due = None
        if p["night"] and not [x for x in self._mine(V, "h") if not out] and not self._mine(V, "n"):
            if self.night_ok(V):
                codes = p["ncode"] if isinstance(p["ncode"], (list, tuple)) else [p["ncode"] or p["code"]]
                for code in codes:
                    out.append(Buy(code, self._w(V, code, p["nfrac"], p["nvt"]) / len(codes), tuple(p["nexit"]), tag="n"))
        return out


def make(p):
    return S(p)
