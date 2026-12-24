"""k2 탐색 도우미(numpy). 모양(조건)별로 '그 분에 샀다면'의 손익을 종목 · 기간별로 모은다.
  PYTHONPATH=. uv run --with numpy python sim/sapal_strats/k2_explore.py base
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import k2_study as KS  # noqa: E402

CODES = ["122630", "233740", "233160"]
SPLITS = [("12-03", "20251201", "20260331"), ("04-06", "20260401", "20260630")]
_T = {}


def T(code):
    if code not in _T:
        _T[code] = KS.load(code)
    return _T[code]


def stat(T, mask, ei, fwd=False):
    """조건에 맞는 분들의 묶음당 평균 손익(%), 건수, 이긴 비율, 날 묶음 t."""
    r = (T["F"] if fwd else T["R"])[:, ei]
    ok = mask & ~np.isnan(r)
    x = r[ok]
    if len(x) == 0:
        return (0.0, 0, 0.0, 0.0, 0)
    di = T["di"][ok]
    u, inv = np.unique(di, return_inverse=True)
    s = np.bincount(inv, weights=x)
    n = np.bincount(inv)
    dm = s / n
    tt = dm.mean() / (dm.std(ddof=1) / np.sqrt(len(dm))) if len(dm) > 2 and dm.std() > 0 else 0.0
    return (x.mean(), len(x), (x > 0).mean() * 100, tt, len(u))


def window(T, a, b, hm0=901, hm1=1510):
    hm = T["col"]["hm"]
    return (T["dstr"] >= a) & (T["dstr"] <= b) & (hm >= hm0) & (hm <= hm1)


def show(cond_fn, label, exits=None, fwd=False):
    exits = exits or ["g3", "g5", "g8", "g5T10", "g5T30", "p0.3s0.5T30", "p0.5s0.5", "p0.5s1.0", "p0.8s1.0", "p0.3T10"]
    print("==", label)
    for code in CODES:
        t = T(code)
        for sn, a, b in SPLITS:
            w = window(t, a, b)
            mk = w & cond_fn(t["col"])
            parts = []
            for e in exits:
                ei = t["exits"].index(e) if not fwd else ["f5", "f10", "f20", "f30"].index(e)
                mu, n, win, tt, nd = stat(t, mk, ei, fwd)
                parts.append("%s %+.3f(%.0f%%,t%+.1f)" % (e, mu, win, tt))
            print("  %s %s n=%5d d=%3d | %s" % (code, sn, mk[w].sum() if True else 0, stat(t, mk, 0)[4], " ".join(parts)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["base"]:
        show(lambda c: c["m"] >= 0, "모든 분")
