"""시뮬레이터용: '시작 날부터 끝 날까지 쭉 들고 있기'의 값(시가 · 종가)을 작게 담는다.

pack(rows, days) → [첫 날의 자리, 종가, 시가]. 종가는 전날 종가와의 로그 차이, 시가는 그날 종가와의 로그 차이를 K배 한 정수(2바이트, base64)다.
로그 값을 먼저 반올림하고 차이를 내므로 날이 쌓여도 오차가 커지지 않는다. 그날 값이 없으면(거래 정지) 앞 종가를 그대로 둔다.
table() → 여러 탭이 같이 쓰는 값: 지수 대용(코스닥 2배 · 1배, 2008 ~), 실제 ETF(2019 ~), CD금리 ETF(2019 ~).
"""
import array
import base64
import bisect
import csv
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "collect", "data")
K = 30000


def b64(v):
    a = array.array("h", v)
    if sys.byteorder == "big":
        a.byteswap()
    return base64.b64encode(a.tobytes()).decode()


def pack(rows, days):
    """rows {날: (시가, 종가)} → [첫 자리, 종가 열, 시가 열]. days보다 앞선 날은 버린다"""
    use = [d for d in days if d in rows]
    if not use:
        return None
    i0, L, c, o = bisect.bisect_left(days, use[0]), None, [], []
    for d in days[i0:]:
        if d in rows:
            op, cl = rows[d]
            n = round(math.log(cl) * K)
            c.append(0 if L is None else n - L)
            o.append(round(math.log(op) * K) - n)
            L = n
        else:
            c.append(0)
            o.append(0)
    return [i0, b64(c), b64(o)]


def ohlc(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            o, c = float(r["o"] or 0), float(r["c"] or 0)
            if c > 0:
                out[r["date"]] = (o if o > 0 else c, c)
    return out


def etf(code):
    return ohlc(os.path.join(DATA, "etf", code + ".csv"))


def cd():
    """CD금리 ETF(TIGER CD금리투자KIS 357870), 상장 전(~ 2020-07-07)은 TIGER 단기통안채(157450)로 어림해 이어 붙인다"""
    a, b = etf("157450"), etf("357870")
    cut = sorted(b)[0]
    last = max(d for d in a if d <= cut)
    k = b[cut][1] / a[last][1]
    return dict({d: (o * k, c * k) for d, (o, c) in a.items() if d < cut}, **b)


def table(last):
    """{'days': [...], 's': {이름: pack}} — last(YYYYMMDD)까지"""
    KQ = ohlc(os.path.join(DATA, "long", "KOSDAQ.csv"))
    ks = [d for d in sorted(KQ) if d >= "20071201"]

    def lev(k):                                               # 지수의 k배 대용(날마다 전날 종가에서 다시 맞춤). sim/longrun.py의 lev와 같은 식
        out, L = {}, 10000.0
        for a, b in zip(ks, ks[1:]):
            pc, (o, c) = KQ[a][1], KQ[b]
            out[b] = (L * (1 + k * (o / pc - 1)), L * (1 + k * (c / pc - 1)))
            L = out[b][1]
        return out
    days = [d for d in sorted(KQ) if "20080101" <= d <= last]
    S = {"kq2": lev(2), "kq1": lev(1), "cd": cd()}
    for c in ("233740", "229200", "233160", "122630"):
        p = os.path.join(DATA, "long", c + ".csv")
        S[c] = ohlc(p) if os.path.exists(p) else etf(c)
    return {"days": days, "s": {k: pack(v, days) for k, v in S.items()}}
