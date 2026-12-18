"""f6(기계학습) 공용: 그 순간(체결 i)에 알 수 있는 값만으로 만든 특징, 그리고 배운 나무 모형(JSON)을 순수 파이썬으로 계산.

특징은 day.lv[:i+1] · day.secs[:i+1]와 sim.sapal.Feats.at(i)(끝난 분의 값 + 지금 값)만 읽는다.
day.hi · day.lo(체결 뒤 1초의 값)와 i 뒤의 값은 읽지 않는다.
"""
import bisect
import json
import math

FEATS_BASE = ["rsi5", "rsi14", "rng_pos", "from_open", "vwap", "ret30", "vola", "vol1", "tod", "ema20", "pctb", "macd", "stoch", "hi_gap", "ret5"]
EV_BACK = (1, 3, 10, 30, 100)
SEC_BACK = (5, 15, 60, 180, 600)
NAMES = (["tk_pct"] + ["re%d" % k for k in EV_BACK] + ["rs%d" % s for s in SEC_BACK] +
         ["n10", "n60", "up30", "pos20", "dt", "dir1", "atbid", "pos5m", "rng5m", "pos15m", "rng15m"] + FEATS_BASE)


def features(day, i, f):
    """day: sapal_eval.Day, i: 체결 번호, f: Feats.at(i)의 dict → NAMES 순서의 값 목록."""
    secs, lv = day.secs, day.lv
    p, t = lv[i], secs[i]
    tk = 100.0 / p                                    # 한 칸이 지금 값의 몇 %
    out = [tk]
    for k in EV_BACK:
        out.append((p - lv[i - k if i >= k else 0]) * tk)
    for s in SEC_BACK:
        j = bisect.bisect_right(secs, t - s, 0, i + 1) - 1
        out.append((p - lv[j if j >= 0 else 0]) * tk)
    rate = i / max(1.0, t - secs[0])                  # 지금까지 1초에 몇 건
    n10 = i - bisect.bisect_right(secs, t - 10, 0, i + 1) + 1
    n60 = i - bisect.bisect_right(secs, t - 60, 0, i + 1) + 1
    out.append(n10 / (rate * 10 + 1))
    out.append(n60 / (rate * 60 + 1))
    a = i - 29 if i >= 29 else 1
    up = sum(1 for j in range(a, i + 1) if lv[j] > lv[j - 1]) if i >= 1 else 0
    dn = sum(1 for j in range(a, i + 1) if lv[j] < lv[j - 1]) if i >= 1 else 0
    out.append((up - dn) / (up + dn) if up + dn else 0.0)
    w = lv[i - 19 if i >= 19 else 0:i + 1]
    mx, mn = max(w), min(w)
    out.append((p - mn) / (mx - mn) if mx > mn else 0.5)
    out.append(min(60.0, t - secs[i - 1]) if i else 60.0)
    out.append(1.0 if i and p > lv[i - 1] else -1.0 if i and p < lv[i - 1] else 0.0)
    w = lv[i - 3 if i >= 3 else 0:i + 1]
    out.append(1.0 if p == min(w) and max(w) > p else 0.0)
    F = day.F
    m = (t - F.t0) // 60
    for span in (5, 15):
        if m >= 1:
            hh = max(max(F.hi_m[max(0, m - span):m]), p)
            ll = min(min(F.lo_m[max(0, m - span):m]), p)
        else:
            hh = ll = p
        out.append((p - ll) / (hh - ll) if hh > ll else 0.5)
        out.append((hh - ll) * tk)
    for k in FEATS_BASE:
        if k == "vola" and m < 1:
            # sim.sapal.Feats.at은 첫 분(m = 0)에 vola = rg[0](첫 분 전체의 고 - 저)를 돌려준다 → 아직 오지 않은 체결이 섞인다.
            # 여기서는 지금까지의 범위(첫 체결부터 i까지의 고 - 저 ÷ 지금 값 %)로 바꾼다.
            out.append((F.mx[i] - F.mn[i]) / p * 100)
        else:
            out.append(float(f[k]))
    return out


class Forest:
    """sklearn HistGradientBoosting을 옮긴 JSON: {"base": 값, "trees": [[[특징, 기준, 왼쪽, 오른쪽, 값], ...], ...]}.
    마디: 특징 < 0이면 잎(값), 아니면 x[특징] <= 기준이면 왼쪽. 결측은 없다."""

    def __init__(self, path):
        d = json.load(open(path, encoding="utf-8"))
        self.base = d["base"]
        self.trees = d["trees"]
        self.kind = d.get("kind", "reg")
        self.meta = d.get("meta", {})

    def raw(self, x):
        s = self.base
        for tr in self.trees:
            n = 0
            while True:
                fe, th, l, r, v = tr[n]
                if fe < 0:
                    s += v
                    break
                n = l if x[fe] <= th else r
        return s

    def predict(self, x):
        s = self.raw(x)
        if self.kind == "clf":
            return 1.0 / (1.0 + math.exp(-s))
        return s
