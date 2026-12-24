"""e1(들어가는 날 늘리기) 공통: 지금 규칙(base_cal2)에 '더 들어가는 날'을 붙인다.

더하는 날(켜고 끔)
  pre   긴 연휴 앞날(설 · 추석 · 연말 등). 'wk2' = 다음 거래일까지 쉬는 평일이 2일 이상, 'pre4' = 달력으로 4일 이상 쉬고(금요일 제외) 또는 5일 이상
  tom   그달 첫 거래일
  이 둘은 장 시작 전에 아는 날이라 시가 단일가(at_preopen)에 산다(9시 1분 비용 없음). 그날 판정도 산다면 따로 사지 않는다.
  휴장일은 KRX가 미리 알리므로 다음 거래일을 자료의 달력(V.D.days)에서 읽는다(그 날의 값은 보지 않는다).
  tier  지금 규칙이 쉬는 날 가운데 오를 가능성 ≥ a2 또는 간격 ≥ g2 × 하루 폭이면 w2만큼(확신에 따라 나누기)
  kospi 지금 규칙이 쉬는 날 코스피 판단(pup_122630) pup2 ≥ ka이면 kcode를 산다
  alt   지금 규칙이 쉬는 날 중 오를 가능성 ≥ a2이면 덜 출렁이는 alt_code를 산다(tier와 같이 쓰지 않음)
"""
import datetime as dt
from sim.day_eval import Buy

BASE = {"code": "233740", "a": None, "g": None, "frac": 1.0, "vt": True,
        "pre": None, "pre_w": 1.0, "tom": False, "tom_w": 1.0, "skip_frimon": False,
        "a2": None, "g2": None, "w2": 0.5, "alt_code": None,
        "ka": None, "kcode": "122630", "kw": 1.0, "cal_at": "preopen"}
BASE_GRID = {"a": [0.50, 0.52, 0.55, 0.58, 0.60, 1.01], "g": [0.4, 0.5, 0.6, 0.8, 99.0]}


def _d(s):
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))


def next_day(V):
    j = V.i + 1
    return V.D.days[j] if j < len(V.D.days) else None


def prev_day(V):
    return V.D.days[V.i - 1] if V.i >= 1 else None


def is_pre(V, kind):
    nd = next_day(V)
    if nd is None:
        return False
    a, b = _d(V.day), _d(nd)
    gap = (b - a).days
    if kind == "pre4":
        return (gap >= 4 and a.weekday() != 4) or gap >= 5
    if kind == "wk2":
        wk = sum(1 for k in range(1, gap) if (a + dt.timedelta(days=k)).weekday() < 5)
        return wk >= 2
    return False


def is_frimon(V):
    nd = next_day(V)
    if nd is None:
        return False
    a, b = _d(V.day), _d(nd)
    return a.weekday() == 4 and (b - a).days == 4


def is_tom(V):
    p = prev_day(V)
    return p is not None and p[:6] != V.day[:6]


class S:
    def __init__(self, p):
        self.p = p
        self.cal_today = None

    def w(self, V, code, frac=None):
        f = self.p["frac"] if frac is None else frac
        return f * (V.vw(code) if self.p["vt"] else 1.0)

    def at_preopen(self, day, V):
        self.cal_today = None
        p = self.p
        why = None
        if p["pre"] and is_pre(V, p["pre"]):
            why, wm = "pre", p["pre_w"]
        elif p["tom"] and is_tom(V):
            why, wm = "tom", p["tom_w"]
        if why:
            self.cal_today = why
            if p["cal_at"] == "open":
                self.cal_w = wm
                return []
            return [Buy(p["code"], self.w(V, p["code"]) * wm, "close", tag=why)]
        return []

    def at_open(self, day, V):
        p = self.p
        if self.cal_today:
            if p["cal_at"] == "open":
                return [Buy(p["code"], self.w(V, p["code"]) * self.cal_w, "close", tag=self.cal_today)]
            return []
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        if p["skip_frimon"] and is_frimon(V):
            return []
        plan = V.plan() or {}
        a = p["a"] if p["a"] is not None else plan.get("a")
        g = p["g"] if p["g"] is not None else plan.get("g")
        if a is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if P["pup2"] >= a or gz >= g:
            return [Buy(p["code"], self.w(V, p["code"]), "close", tag="cal2")]
        # 지금 규칙이 쉬는 날
        out = []
        if p["a2"] is not None or p["g2"] is not None:
            a2 = p["a2"] if p["a2"] is not None else 9.0
            g2 = p["g2"] if p["g2"] is not None else 99.0
            if P["pup2"] >= a2 or gz >= g2:
                code = p["alt_code"] or p["code"]
                w = self.w(V, code) * (p["w2"] if not p["alt_code"] else 1.0)
                out.append(Buy(code, w, "close", tag="tier"))
                return out
        if p["ka"] is not None:
            K = V.pupk()
            if K and K.get("pup2") is not None and K["pup2"] >= p["ka"]:
                out.append(Buy(p["kcode"], self.w(V, p["kcode"]) * p["kw"], "close", tag="kospi"))
        return out


def make(p):
    return S(dict(BASE, **p))
