#!/usr/bin/env python3
"""팀 9 · pick(무엇을 살까)의 공통 계산. 주문 없음. 있던 파일을 고치지 않고 시험대(sim/day_eval.py)의 자료 · 비용을 그대로 쓴다.

  사는 날 = 지금 규칙(base_cal2): pup2 ≥ a 또는 간격 ≥ g × vol5 (a · g는 rethink.json의 그해 값, 2020년은 2021년 값).
  종목 c를 그날 9시 1분쯤 사서 종가 단일가에 판 순수익 net(c, d) = 시험대와 같은 식(수수료 한쪽 0.015%, 사는 값 = 시가 × (1 + (0.027 × vol5 + 반 칸)%)).
  넣는 돈 = 몫 × vw(c) (min(1, 앞 2년 하루 폭 가운데 값 ÷ 직전 5일 하루 폭)).
  잠근 기간: 환경 변수 DAY_EVAL_LOCK(탐색자는 20250630) 뒤의 날은 어떤 함수도 돌려주지 않는다.

import할 때 계산하지 않는다. load()를 불러야 자료를 읽는다.
"""
import math
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

LOCK = os.environ.get("DAY_EVAL_LOCK") or "20250630"      # 탐색자의 기본값. 검증자는 DAY_EVAL_LOCK=99999999
OUT = os.path.join(ROOT, "collect", "data", "team9", "pick")
CHUNKS = (("2022", "20220101", "20221231"), ("2023", "20230101", "20231231"), ("2024", "20240101", "20241231"), ("2025H1", "20250101", "20250630"))
_S = {}


def load():
    if "D" not in _S:
        from sim import day_eval as DE
        _S["DE"] = DE
        _S["D"] = DE.load_data()
    return _S["D"]


def plan(D, year):
    p = D.plan.get(year) or D.plan.get("2021")
    return p["a"], p["g"]


def go(D, d):
    """→ None(쉬는 날) 또는 다리 'P'(오를 가능성만) · 'G'(간격만) · 'PG'(둘 다)"""
    P = D.pup.get(d)
    if not P or P.get("pup2") is None:
        return None
    a, g = plan(D, d[:4])
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    p, q = P["pup2"] >= a, gz >= g
    return ("PG" if p and q else "P" if p else "G") if (p or q) else None


def buy_days(D, a="20220101", b="99999999"):
    b = min(b, LOCK)
    return [(d, go(D, d)) for d in D.days if a <= d <= b and go(D, d)]


def net(D, code, d, costx=1.0, min_amt=None):
    """9시 1분쯤 사서 종가 단일가에 판 순수익 %(넣은 돈 대비). 살 수 없으면 None."""
    DE = _S["DE"]
    if d > LOCK or code not in D.o:
        return None
    i = D.pos[d]
    o, c = D.o[code][i], D.c[code][i]
    am = D.amt[code][i]
    if o != o or c != c or am != am or am < (DE.MIN_AMT if min_amt is None else min_amt):
        return None
    v5 = D.vol5[code][i]
    v5 = v5 if v5 == v5 else 3.0
    px = o * (1 + costx * (DE.SLIP_K * v5 + DE.half_tick(o)) / 100)
    return (c * (1 - costx * DE.FEE / 100)) / (px * (1 + costx * DE.FEE / 100)) * 100 - 100


def vw(D, code, d):
    i = D.pos[d]
    ref, cur = D.vw_ref(code, d[:4]), D.vol5[code][i]
    return 1.0 if not ref or cur != cur or not cur else min(1.0, ref / cur)


def hist_close(D, code, d, n):
    """오늘 앞의 n + 1개 종가(오래된 것부터). 모자라면 None."""
    i = D.pos[d]
    if i - n - 1 < 0 or code not in D.c:
        return None
    x = [D.c[code][j] for j in range(i - n - 1, i)]
    return None if any(v != v for v in x) else x


def series(D, rule, a="20220101", b="99999999", costx=1.0, cap=1.0):
    """rule(d, leg) → [(종목, 넣는 비율)] (vw를 곱한 뒤의 값). → {날: 계좌 %} (사는 날만. 살 수 없는 종목은 그 몫을 쉰다)."""
    out = {}
    for d, leg in buy_days(D, a, b):
        tot, r = 0.0, 0.0
        for code, w in rule(d, leg) or []:
            w = min(w, cap - tot)
            if w <= 0:
                continue
            x = net(D, code, d, costx)
            if x is None:
                continue
            tot += w
            r += w * x
        out[d] = r
    return out


def stats(S, a="00000000", b="99999999"):
    xs = [v for d, v in sorted(S.items()) if a <= d <= b]
    if not xs:
        return None
    E = pk = 1.0
    m = 0.0
    for r in xs:
        E *= 1 + r / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    inv = [x for x in xs if abs(x) > 1e-12]
    sd = st.stdev(inv) if len(inv) > 2 else 0.0
    top = sorted(xs, reverse=True)
    E10 = 1.0
    for r in top[10:]:
        E10 *= 1 + r / 100
    return {"ret": (E - 1) * 100, "mdd": m * 100, "worst": min(xs), "n": len(inv), "mean": st.mean(inv) if inv else 0.0, "sd": sd,
            "t": st.mean(inv) / (sd / math.sqrt(len(inv))) if sd > 0 else 0.0, "win": sum(1 for x in inv if x > 0) / len(inv) * 100 if inv else 0.0,
            "ratio": (E - 1) * 100 / abs(m * 100) if m < 0 else float("inf"), "no10": (E10 - 1) * 100, "sum": sum(xs)}


def diff(S, B, a="00000000", b="99999999"):
    """(후보 − 기준)의 날마다 차이: 합(%p, 단순 합) · t · 다른 날 수"""
    ds = [d for d in sorted(set(S) | set(B)) if a <= d <= b]
    x = [S.get(d, 0.0) - B.get(d, 0.0) for d in ds]
    nz = [v for v in x if abs(v) > 1e-12]
    if len(nz) < 3 or st.stdev(nz) == 0:
        return {"sum": sum(x), "t": 0.0, "n": len(nz)}
    return {"sum": sum(x), "t": st.mean(nz) / (st.stdev(nz) / math.sqrt(len(nz))), "n": len(nz)}


def vol_matched(S, B):
    """후보의 날마다 값에 (기준의 표준편차 ÷ 후보의 표준편차)를 곱한 것(뒤에서 맞춘 값, 견줌용)."""
    ds = sorted(set(S) & set(B))
    a, b = [S[d] for d in ds if abs(S[d]) > 1e-12], [B[d] for d in ds if abs(B[d]) > 1e-12]
    if len(a) < 3 or st.stdev(a) == 0:
        return dict(S)
    k = st.stdev(b) / st.stdev(a)
    return {d: v * k for d, v in S.items()}


def chunks_better(S, B, key="ret"):
    n = k = 0
    for _, a, b in CHUNKS:
        x, y = stats(S, a, b), stats(B, a, b)
        if x and y and (x["n"] or y["n"]):
            n += 1
            k += x[key] > y[key]
    return k, n


def line(name, S, B):
    s, b0 = stats(S), stats(B)
    v = stats(vol_matched(S, B))
    df = diff(S, B)
    k, n = chunks_better(S, B)
    return "%-34s 합 %+7.1f%% 폭 %6.1f%% 나쁜날 %5.1f%% t %4.1f 이익날 %4.1f%% 합÷폭 %5.1f | 표준편차 맞춘 합 %+7.1f%% | 차이 합 %+6.1f%%p t %+4.1f | 토막 %d/%d | 10일 빼면 %+6.1f%%" % (
        name, s["ret"], s["mdd"], s["worst"], s["t"], s["win"], s["ratio"], v["ret"], df["sum"], df["t"], k, n, s["no10"])


def save(cid, S, B):
    """collect/data/team9/pick/<후보 id>.csv — d,base,cand(계좌 대비 %). 사는 날만."""
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, cid + ".csv"), "w", encoding="utf-8") as f:
        f.write("d,base,cand\n")
        for d in sorted(set(S) | set(B)):
            f.write("%s,%.6f,%.6f\n" % (d, B.get(d, 0.0), S.get(d, 0.0)))


def corr(x, y):
    n = len(x)
    if n < 3:
        return float("nan")
    mx, my = sum(x) / n, sum(y) / n
    vx, vy = sum((a - mx) ** 2 for a in x), sum((b - my) ** 2 for b in y)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / math.sqrt(vx * vy) if vx > 0 and vy > 0 else float("nan")


def us_ret(name):
    """{미국 날짜: 그날 등락 %} — collect/data/long/<name>.csv"""
    import csv
    p = os.path.join(ROOT, "collect", "data", "long", name + ".csv")
    R = []
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                c = float(r["c"])
            except (ValueError, KeyError):
                continue
            if c > 0:
                R.append((r["date"], c))
    R.sort()
    return [(R[i][0], (R[i][1] / R[i - 1][1] - 1) * 100) for i in range(1, len(R))]


def last_before(rows, d):
    """rows = [(날짜, 값)] 정렬됨. d보다 앞(같은 날 제외)의 마지막 값. 한국 d일 아침에는 미국 d일 장이 아직 열리지 않았다."""
    import bisect
    j = bisect.bisect_left(rows, (d, -1e18)) - 1
    return rows[j] if j >= 0 else None
