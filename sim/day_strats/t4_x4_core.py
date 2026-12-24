"""x4(노는 시간 채우기 · 밤) 공통: 지금 추천(낮 층 + 밤 층 B)을 그대로 두고, 돈이 비는 밤에만 층을 더 얹는다.

낮 층 · 밤 층 B · CD 맡기기는 e4_common.S 그대로(같은 돈을 두 번 쓰지 않는다: 밤 매매는 장 끝에 사서 다음 날 시가 단일가에 팔고, 낮 층은 9시 1분에 산다).
더하는 밤 층(하룻밤에 하나만, 위에서부터 먼저 맞는 것)
  B  코스닥 지수 급락 × VIX(e4_nbv와 같음). us_boost > 1이면 미국도 단기 과매도일 때 넣는 돈을 그만큼 곱한다(비율 합 ≤ 1).
  U  미국 단기 과매도(S&P500 또는 나스닥100의 RSI2 < us_r, 그날 아침에 이미 아는 값) 그리고 코스피가 그날 범위의 아래쪽(종가 위치 < clv)에서 끝남 → u_code를 u_frac × 출렁임 비율.
  T  코스피 지수 종가가 tr_n일 평균보다 tr_th% 넘게 위(강한 상승 추세) → tr_code(KODEX 레버리지)를 tr_frac × 출렁임 비율.
  999 · 0 은 안 씀.
"""
import bisect
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C  # noqa: E402
from sim.day_eval import Buy, DATA  # noqa: E402

BASE = dict(C.BASE, code="233740", frac=1.0, nb_k=0.8, nb_code="233740", nb_src="KOSDAQ", nb_vix=20.0, nb_frac=0.5,
            us_boost=1.0, us_r=0.0, clv=0.0, u_code="233740", u_frac=0.5,
            tr_th=999.0, tr_n=120, tr_code="122630", tr_frac=0.5, tr_vixmax=999.0, ub_r=20.0)
_US = {}


def _us(name):
    if name not in _US:
        with open(os.path.join(DATA, "long", name + ".csv"), encoding="utf-8") as f:
            R = [(r["date"], float(r["c"])) for r in csv.DictReader(f) if r["date"] >= "19950101"]
        ks, rs, a, b, pc = [], [], 0.0, 0.0, None
        for d, c in R:
            ch = c - pc if pc is not None else 0.0
            a += (max(ch, 0.0) - a) / 2
            b += (max(-ch, 0.0) - b) / 2
            pc = c
            ks.append(d)
            rs.append(100 * a / (a + b) if a + b > 0 else 50.0)
        _US[name] = (ks, rs)
    return _US[name]


def us_rsi2(day):
    """한국 날 day의 장 끝에 아는 가장 늦은(day보다 앞선 미국 날) S&P500 · 나스닥100 RSI2 가운데 낮은 쪽."""
    out = []
    for n in ("SPX", "NDX"):
        ks, rs = _us(n)
        j = bisect.bisect_left(ks, day) - 1
        if j >= 0:
            out.append(rs[j])
    return min(out) if out else 50.0


_KS = {}


def ks_trend(V, n):
    """코스피 지수 오늘 종가 ÷ n일 평균(오늘 포함) − 1, %. 장 끝에만."""
    D = V.D
    if id(D) not in _KS:
        ks = sorted(D.idx["KOSPI"])
        _KS[id(D)] = (ks, [D.idx["KOSPI"][k][3] for k in ks])
    ks, cs = _KS[id(D)]
    j = bisect.bisect_right(ks, V.day)
    if j < n or ks[j - 1] != V.day:
        return None
    w = cs[j - n:j]
    return (cs[j - 1] / (sum(w) / n) - 1) * 100


class S(C.S):
    def _nw(self, V, code, frac):
        w = frac * (V.vw(code) if self.p["nb_vt"] else 1.0)
        m = V.meta(code)
        if V.account == "pen" and m and m["tab"] != 6:
            w = min(w, 0.7)
        return min(w, 1.0)

    def extra(self, V):
        """밤 층 U · T → (code, w, tag) 또는 None"""
        p = self.p
        if p["us_r"] > 0 and us_rsi2(V.day) < p["us_r"]:
            t = V.index("KOSPI", 0)
            if t and t[1] is not None and t[1] > t[2] and (t[3] - t[2]) / (t[1] - t[2]) < p["clv"]:
                return p["u_code"], self._nw(V, p["u_code"], p["u_frac"]), "nU"
        if p["tr_th"] < 900:
            x = ks_trend(V, p["tr_n"])
            if x is not None and x > p["tr_th"]:
                vx = C.vix_before(V.day)
                if vx is None or vx < p["tr_vixmax"]:
                    return p["tr_code"], self._nw(V, p["tr_code"], p["tr_frac"]), "nT"
        return None

    def at_close(self, day, V):
        if self.nb_go(V):
            out = self.sell_park(V)
            w = self.nb_w(V)
            if self.p["us_boost"] != 1.0 and us_rsi2(day) < self.p["ub_r"]:
                w = min(1.0 if V.account != "pen" else 0.7, w * self.p["us_boost"])
            out.append(Buy(self.p["nb_code"], w, ("open", 1), tag="nb"))
            return out
        x = self.extra(V)
        if not x or x[1] <= 0:
            return []
        return self.sell_park(V) + [Buy(x[0], x[1], ("open", 1), tag=x[2])]


def make(p):
    return S(dict(BASE, **p))
