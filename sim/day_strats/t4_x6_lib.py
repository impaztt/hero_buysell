"""x6(시장 국면 · 위험) 공통 부품: 지금 규칙(낮 층)은 그대로 두고, 국면에 따라 '밤 층의 크기'와 '노는 돈이 있을 곳'을 바꾼다.

국면은 모두 그날 판단 시각에 아는 값이다: VIX · S&P500은 한국 날짜보다 앞선 미국 거래일 종가, 국내 지수는 전날 종가(밤 층의 z만 그날 종가).

층
  낮 층   base_cal2와 같다(pup2 ≥ a 또는 간격 ≥ g × 하루 폭이면 9시 1분에 code를 frac × 출렁임 비율로 사서 종가에).
          size "v5"(지금) · "v5vix"(min(1, √(하루 폭 비율 × VIX 비율)), VIX 비율 = 앞 2년 가운데 값 ÷ 지금 VIX) · "one"(줄이지 않음)
  밤 층   코스닥 지수가 직전 5일 폭의 nb_k배 넘게 빠진 날 장 끝에 nb_code를 사서 다음 날 시가 단일가에.
          넣는 돈 = nb_vt이면 출렁임 비율 × (VIX < v1: 0, v1 ~ v2: f1, ≥ v2: f2). f1 = f2 = 0.5, v1 = 20이면 지금 추천의 밤 층 B와 같다.
  들고 있기 hold(종목 목록)를 국면 문(gate)이 열린 동안 hold_w만큼 나눠 들고, 문이 닫히면 다음 시가 단일가에 판다.
          낮 · 밤 층에 돈이 모자라면 필요한 몫만 판다(slices조각으로 나눠 들고 조각째 판다). 뺀 몫은 다음 날 시가에 다시 산다.
          rest_cd = 1이면 문이 닫힌 동안 그 몫을 CD · KOFR ETF에 둔다. keep_cd는 늘 CD에 두는 몫(퇴직연금 0.3).
"""
import bisect
import csv
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim.day_eval import Buy, Sell, DATA  # noqa: E402
import e4_common as C  # noqa: E402

BASE = {"code": "233740", "frac": 1.0, "a": None, "g": None, "vt": True, "size": "v5",
        "nb_k": 0.8, "nb_code": "233740", "nb_vt": True, "v1": 20.0, "v2": 25.0, "f1": 0.5, "f2": 0.5,
        "hold": "", "gate": "never", "hold_w": 1.0, "slices": 4, "rest_cd": 0, "keep_cd": 0.0}
_L = {}


def _series(name):
    if name not in _L:
        with open(os.path.join(DATA, "long", name + ".csv"), encoding="utf-8") as f:
            R = [(r["date"], float(r["c"])) for r in csv.DictReader(f)]
        R.sort()
        _L[name] = ([r[0] for r in R], [r[1] for r in R])
    return _L[name]


def past(name, day, n):
    """day보다 앞선 날짜의 종가 n개(오래된 것부터)."""
    ds, cs = _series(name)
    j = bisect.bisect_left(ds, day)
    return cs[max(0, j - n):j]


def vix(day):
    x = past("VIX", day, 1)
    return x[0] if x else None


_VR = {}


def vix_ref(year):
    """앞 2년 VIX 종가의 가운데 값."""
    if year not in _VR:
        ds, cs = _series("VIX")
        lo = str(int(year) - 2)
        v = [c for d, c in zip(ds, cs) if lo <= d[:4] < year]
        _VR[year] = st.median(v) if len(v) > 60 else None
    return _VR[year]


_G = {}


def _gate_wf():
    """해마다의 문: 그 앞의 해들(1972 ~)에서 S&P500(달러)을 그 문으로만 들었을 때의 샤프가 가장 높은 것(바꿀 때 0.05%)."""
    ds, c = _series("SPX")
    n = len(c)
    lr = [0.0] + [math.log(c[i] / c[i - 1]) for i in range(1, n)]
    cs, q1, q2 = [0.0], [0.0], [0.0]
    for i in range(n):
        cs.append(cs[-1] + c[i])
        q1.append(q1[-1] + lr[i])
        q2.append(q2[-1] + lr[i] ** 2)
    rv = [None if i < 20 else math.sqrt(max(0.0, (q2[i + 1] - q2[i - 19]) / 20 - ((q1[i + 1] - q1[i - 19]) / 20) ** 2)) for i in range(n)]
    W = {k: [0] * n for k in ("always", "sp200", "spv", "sp200v")}
    for i in range(274, n):
        up = c[i] > (cs[i + 1] - cs[i - 199]) / 200
        w = rv[i - 249:i + 1]
        calm = sum(x <= rv[i] for x in w) / 250 < 0.8
        W["always"][i], W["sp200"][i], W["spv"][i], W["sp200v"][i] = 1, int(up), int(calm), int(up and calm)
    out, acc = {}, {k: [0.0, 0.0, 0] for k in W}
    for i in range(1, n):
        y = ds[i][:4]
        if y not in out:
            f = {k: (a[0] / a[2]) / math.sqrt(max(1e-12, a[1] / a[2] - (a[0] / a[2]) ** 2)) for k, a in acc.items() if a[2] > 1000}
            out[y] = max(f, key=f.get) if f else "never"
        if y >= "1972":
            r = c[i] / c[i - 1] - 1
            for k in W:
                x = W[k][i - 1] * r - abs(W[k][i - 1] - W[k][i - 2]) * 0.0005
                a = acc[k]
                a[0] += x
                a[1] += x * x
                a[2] += 1
    y = str(int(ds[-1][:4]) + 1)
    f = {k: (a[0] / a[2]) / math.sqrt(a[1] / a[2] - (a[0] / a[2]) ** 2) for k, a in acc.items()}
    out.setdefault(y, max(f, key=f.get))
    return out


_GW = {}


def gate(name, day):
    """노는 돈을 들고 있을 국면인가. 이름: never · always · vixNN(VIX < NN) · sp200(S&P500이 200일 평균 위) · sp200v(그 위 + 20일 변동이 지난 1년의 80% 아래)
    · spv(20일 변동이 지난 1년의 80% 아래) · ks200 · ks120(코스피가 그 평균 위)
    · wf(always · sp200 · spv · sp200v 가운데 그 앞의 해들(1972 ~)에서 샤프가 가장 높은 것을 해마다 고름)."""
    k = (name, day)
    if k in _G:
        return _G[k]
    if name == "wf":
        if not _GW:
            _GW.update(_gate_wf())
        _G[k] = gate(_GW.get(day[:4], "never"), day)
        return _G[k]
    ok = False
    if name == "always":
        ok = True
    elif name.startswith("vix"):
        x = vix(day)
        ok = x is not None and x < float(name[3:])
    elif name.startswith("sp"):
        c = past("SPX", day, 275)
        ok = len(c) >= 275
        if ok and "200" in name:
            ok = c[-1] > sum(c[-200:]) / 200
        if ok and name.endswith("v"):
            r = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
            rv = [st.pstdev(r[i - 20:i]) for i in range(20, len(r) + 1)][-250:]
            ok = sum(x <= rv[-1] for x in rv) / len(rv) < 0.8
    elif name.startswith("ks"):
        n = int(name[2:])
        c = past("KOSPI", day, n)
        ok = len(c) == n and c[-1] > sum(c) / n
    _G[k] = ok
    return ok


class S(C.S):
    """낮 층 판정(base_go)은 e4_common의 것(= base_cal2)을 그대로 쓴다."""

    def __init__(self, p):
        C.S.__init__(self, dict(C.BASE, **p))
        self.codes = [c for c in str(p["hold"]).split(",") if c]

    # 넣는 돈
    def scale(self, V, code):
        if self.p["size"] == "one" or not self.p["vt"]:
            return 1.0
        s = V.vw(code)
        if self.p["size"] == "v5vix":
            ref, cur = V.D.vw_ref(code, V.day[:4]), V.vol5(code)
            vr, vc = vix_ref(V.day[:4]), vix(V.day)
            if ref and cur and vr and vc:
                s = min(1.0, math.sqrt((ref / cur) * (vr / vc)))
        return s

    def night_f(self, day):
        x = vix(day)
        if x is None or x < self.p["v1"]:
            return 0.0
        return self.p["f1"] if x < self.p["v2"] else self.p["f2"]

    def raise_cash(self, V, need):
        """현금이 need(가진 돈 대비)만큼 되도록 들고 있는 조각(먼저 hold, 다음 CD)을 판다."""
        out, free, E = [], self._free(V), V.equity()
        q = [x for x in V.positions() if x["tag"] in ("hold", "rcd")]
        q.sort(key=lambda x: (x["tag"] != "rcd", x["id"]))       # CD부터(값이 덜 드는 것)
        for x in q:
            if free >= need - 1e-6:
                break
            p = V.book.pos[x["id"]]
            free += p["qty"] * V.book._q(p, V.i, V.phase) / E * 0.999
            out.append(Sell(x["id"]))
        return out

    def risky_room(self, V, need):
        """퇴직연금: 위험자산 한도 0.7 안에서 need를 새로 사려면 팔아야 하는 hold 조각."""
        if V.account != "pen":
            return []
        out, used, E = [], self._risky_used(V), V.equity()
        for x in V.positions():
            if used + need <= 0.7 + 1e-6:
                break
            if x["tag"] == "hold":
                p = V.book.pos[x["id"]]
                used -= p["qty"] * V.book._q(p, V.i, V.phase) / E
                out.append(Sell(x["id"]))
        return out

    def need(self, V, w):
        a, b = self.raise_cash(V, w), self.risky_room(V, w)
        seen, out = set(), []
        for s in a + b:
            if s.pid not in seen:
                seen.add(s.pid)
                out.append(s)
        return out

    # 세 때
    def at_preopen(self, day, V):
        out = []
        free = self._free(V)
        kc = C.pick_park(V, C.CDPOOL)
        if self.p["keep_cd"] > 0 and kc and not any(q["tag"] == "keep" for q in V.positions()):
            w = min(self.p["keep_cd"], free) * 0.9995
            if w > 0.005:
                out.append(Buy(kc, w, None, tag="keep"))
                free -= w
        on = gate(self.p["gate"], day) if self.codes else False
        hold = [q for q in V.positions() if q["tag"] == "hold"]
        if hold and not on:
            out += [Sell(q["id"]) for q in hold]
            E = V.equity()
            free += sum(V.book.pos[q["id"]]["qty"] * V.book._q(V.book.pos[q["id"]], V.i, V.phase) / E for q in hold) * 0.999
            hold = []
        n = max(1, int(self.p["slices"]))
        if on:
            rcd = [q for q in V.positions() if q["tag"] == "rcd"]
            if rcd:
                out += [Sell(q["id"]) for q in rcd]
                E = V.equity()
                free += sum(V.book.pos[q["id"]]["qty"] * V.book._q(V.book.pos[q["id"]], V.i, V.phase) / E for q in rcd) * 0.999
            ok = [c for c in self.codes if V.amt(c) is not None and V.amt(c) >= V.min_amt]
            for c in ok:
                have = sum(1 for q in hold if q["code"] == c)
                u = self.p["hold_w"] / len(ok) / n
                for _ in range(n - have):
                    w = min(u, free)
                    if w < 0.3 * u or w < 0.01:
                        break
                    out.append(Buy(c, w * 0.9995, None, tag="hold"))
                    free -= w
        elif self.p["rest_cd"] and kc and free > 0.02:
            u = 1.0 / n
            while free > 0.02:
                w = min(u, free)
                out.append(Buy(kc, w * 0.9995, None, tag="rcd"))
                free -= w
        return out

    def at_open(self, day, V):
        if not self.base_go(V):
            return []
        w = self.p["frac"] * self.scale(V, self.p["code"])
        return self.need(V, w) + [Buy(self.p["code"], w, "close", tag="cal2")]

    def at_close(self, day, V):
        f = self.night_f(day)
        if f <= 0 or self.p["nb_k"] >= 50:
            return []
        z = C._idx_z(V, "KOSDAQ")
        if z is None or not z < -self.p["nb_k"]:
            return []
        w = f * (self.scale(V, self.p["nb_code"]) if self.p["nb_vt"] else 1.0)
        if V.account == "pen":
            w = min(w, 0.7)
        return self.need(V, w) + [Buy(self.p["nb_code"], w, ("open", 1), tag="nb")]


def make(p):
    return S(dict(BASE, **p))
