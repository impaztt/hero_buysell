"""팀 9 셋째 바퀴 · legs 묶음 검증자의 계산(규칙 글만 보고 따로 짠 것). 주문 없음 · 키움을 부르지 않음 · 읽기만.

얼린 스크립트(sim/t9/r2_legsexit_*.py)와 그 갈래의 lib은 부르지 않는다. 시험대의 함수도 쓰지 않고 원자료를 직접 읽는다:
  일봉        collect/data/etf/<종목>.csv            (분배금으로 고친 값)
  1시간봉     collect/data/newinfo/hour/<종목>.csv   (실제 값, 시각 = 봉이 시작하는 시각)
  1분봉       collect/data/kiwoom_min_<종목>.csv     (실제 값, 2025-12 ~)
  판단 값     collect/data/pup_233740.json (pup2 · gap · vol5), 그해의 기준 collect/data/rethink.json (params.B의 a · g)

지금 규칙(글 그대로):
  사는 날    pup2 ≥ a 또는 gap ÷ vol5 ≥ g (둘 다 판단 파일의 값, 233740 기준. 모든 종목에 같은 판정)
  다리       P만 = pup2 ≥ a 이고 gap ÷ vol5 < g · G만 = 반대 · PG = 둘 다
  산 값      px = 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%)        vol5 = 그 종목 일봉의 직전 5거래일 (고 − 저) ÷ 시가 % 평균
  넣는 돈    w = frac × min(1, 앞 2년(달력 해 둘)의 vol5 가운데 값 ÷ 오늘 vol5)
  파는 값    종가 단일가(일봉 종가) 그대로. 수수료 한쪽 0.015%
  손익       계좌 대비 % = w × (판 값 × (1 − 수수료) ÷ (산 값 × (1 + 수수료)) − 1) × 100

후보의 '10:00의 값' = 1시간봉에서 9시에 시작하는 봉의 종가 × (그날 일봉 시가 ÷ 그날 첫 1시간봉의 시가).
  그 봉이 없으면(늦게 여는 날) 종가 그대로. 시각으로 파는 값 = 그 값 − 한 칸(실제 값에서 한 칸을 뺀 뒤 일봉 시가에 맞춘다).
비용 두 배(cost=2): 수수료 · 늦게 사는 비용(0.027) · 호가(살 때 반 칸, 팔 때 한 칸)를 모두 두 배로.
"""
import csv
import json
import math
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "r3")
FEE, SLIP = 0.015, 0.027


def tick_of(p):
    return 5.0 if p >= 2000 else 1.0


# ------------------------------------------------------------------ 원자료
def daily(code):
    """[(d, o, h, l, c)] — 시가 · 종가가 0보다 큰 줄만."""
    R = []
    with open(os.path.join(DATA, "etf", code + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                o, h, l, c = float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])
            except ValueError:
                continue
            if o > 0 and c > 0:
                R.append((r["date"], o, h, l, c))
    R.sort()
    return R


def hours(code):
    """{날: {시작 시각: (시, 고, 저, 종)}} 실제 값. 15시 뒤 줄(종가 하나만 든 줄)은 뺀다."""
    R = {}
    with open(os.path.join(DATA, "newinfo", "hour", code + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["time"] >= "1500":
                continue
            R.setdefault(r["date"], {})[r["time"]] = (float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))
    return R


def minutes(code):
    """{날: {시작 분 HHMM: (시, 고, 저, 종)}} 실제 값."""
    R = {}
    p = os.path.join(DATA, "kiwoom_min_%s.csv" % code)
    if not os.path.exists(p):
        return R
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            R.setdefault(r["tm"][:8], {})[r["tm"][8:12]] = (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]))
    return R


_J = {}


def _judge_files():
    if not _J:
        _J["pup"] = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
        _J["ag"] = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    return _J["pup"], _J["ag"]


def leg_of(d):
    """그날의 다리: 'P' · 'G' · 'PG' · ''(쉰다) · None(판단 값 없음)."""
    pup, ag = _judge_files()
    P, Y = pup.get(d), ag.get(d[:4])
    if not P or P.get("pup2") is None or not Y:
        return None
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    p, g = P["pup2"] >= Y["a"], gz >= Y["g"]
    return "PG" if (p and g) else "P" if p else "G" if g else ""


# ------------------------------------------------------------------ 산 날
def bought(code, frac=1.0, a="20240101", b="99999999", cost=1.0):
    """지금 규칙이 산 날: [{d, leg, o, c, v5, px, w, tk, base(계좌 대비 %), fee}]"""
    D = daily(code)
    rng = [(h - l) / o * 100 for (_, o, h, l, _) in D]
    v5 = {D[i][0]: sum(rng[i - 5:i]) / 5 for i in range(5, len(D))}
    ref = {}

    def ref_of(y):
        if y not in ref:
            lo = str(int(y) - 2)
            xs = [v for d, v in v5.items() if lo <= d[:4] < y]
            ref[y] = st.median(xs) if xs else None
        return ref[y]

    fee = FEE * cost / 100
    out = []
    for (d, o, h, l, c) in D:
        if not (a <= d <= b) or d not in v5:
            continue
        leg = leg_of(d)
        if not leg:
            continue
        tk = tick_of(o)
        px = o * (1 + cost * (SLIP * v5[d] + 0.5 * tk / o * 100) / 100)
        r = ref_of(d[:4])
        w = frac * (min(1.0, r / v5[d]) if r else 1.0)
        out.append({"d": d, "leg": leg, "o": o, "c": c, "v5": v5[d], "px": px, "w": w, "tk": tk, "fee": fee,
                    "base": w * pnl(px, c, fee)})
    return out


def pnl(px, sell, fee):
    return (sell * (1 - fee) / (px * (1 + fee)) - 1) * 100


def val_at(H, g, start="0900"):
    """그 날의 '시작 시각 start인 1시간봉의 종가'를 그날 일봉 시가에 맞춘 값 → (맞춘 값, 실제 값, 배율). 봉이 없으면 None."""
    B = H.get(g["d"])
    if not B or start not in B:
        return None
    first = B[min(B)]
    k = g["o"] / first[0] if first[0] > 0 else 1.0
    return B[start][3] * k, B[start][3], k


def val_min(M, g, at="0959"):
    """1분봉으로 본 같은 값: at 분에 시작하는 봉의 종가 × (일봉 시가 ÷ 그날 첫 1분봉의 시가).
    첫 봉이 9:00 ~ 9:05에 없으면(늦게 여는 날) None. 9:02에 여는 날(첫 봉 0902)은 그 봉의 시가에 맞춘다."""
    B = M.get(g["d"])
    if not B or at not in B or min(B) > "0905":
        return None
    f = B[min(B)]
    k = g["o"] / f[0] if f[0] > 0 else 1.0
    return B[at][3] * k, B[at][3], k


def sell_time(g, v, cost=1.0, part=1.0):
    """시각 매도의 계좌 대비 %: (실제 값 − 한 칸)을 일봉 시가에 맞춰 판다. part < 1이면 나머지는 종가."""
    adj, raw, k = v
    s = (raw - cost * tick_of(raw)) * k
    x = pnl(g["px"], s, g["fee"])
    y = pnl(g["px"], g["c"], g["fee"])
    return g["w"] * (part * x + (1 - part) * y)


# ------------------------------------------------------------------ 통계 · 파일
def write(name, rows):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name + ".csv")
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for (d, x, y) in rows:
            w.writerow([d, "%.6f" % x, "%.6f" % y])
    return p


def read_csv(path):
    R = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            R[r["d"]] = (float(r["base"]), float(r["cand"]))
    return R


def tstat(xs):
    n = len(xs)
    if n < 2:
        return 0.0
    sd = st.stdev(xs)
    return (sum(xs) / n) / (sd / math.sqrt(n)) if sd > 0 else 0.0


def mdd(xs):
    peak = cum = worst = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


def brief(rows):
    """[(d, base, cand)] → 한 줄 요약."""
    df = [y - x for (_, x, y) in rows]
    ch = [x for x in df if abs(x) > 1e-9]
    if not rows:
        return "날 없음"
    return "%d일 기준 %+.2f → 후보 %+.2f · 차이 %+.2f%%p(t %+.2f) · 바뀐 날 %d(이김 %d · 짐 %d, 바뀐 날 평균 %+.3f t %+.2f) · 가장 나쁜 날 %+.2f → %+.2f · 폭 %+.2f → %+.2f" % (
        len(rows), sum(r[1] for r in rows), sum(r[2] for r in rows), sum(df), tstat(df), len(ch), sum(x > 0 for x in ch), sum(x < 0 for x in ch),
        (sum(ch) / len(ch) if ch else 0.0), tstat(ch), min(r[1] for r in rows), min(r[2] for r in rows),
        mdd([r[1] for r in rows]), mdd([r[2] for r in rows]))


def compare(mine, theirs):
    """내 날마다 값 [(d, base, cand)]과 얼린 쪽 {d: (base, cand)} → (같이 있는 날, 나만, 저쪽만, base 최대 차, cand 최대 차, 가장 다른 날들)."""
    M = {d: (x, y) for (d, x, y) in mine}
    both = sorted(set(M) & set(theirs))
    only_m, only_t = sorted(set(M) - set(theirs)), sorted(set(theirs) - set(M))
    db = max((abs(M[d][0] - theirs[d][0]) for d in both), default=0.0)
    dc = max((abs(M[d][1] - theirs[d][1]) for d in both), default=0.0)
    worst = sorted(both, key=lambda d: -max(abs(M[d][0] - theirs[d][0]), abs(M[d][1] - theirs[d][1])))[:5]
    return both, only_m, only_t, db, dc, [(d, M[d], theirs[d]) for d in worst]


# ------------------------------------------------------------------ 후보(시각 매도) 한 벌
def apply(code="233740", frac=1.0, a="20240101", b="20251231", cost=1.0, legs=("P",), k=None, start="0900", part=1.0, src="hour"):
    """legs에 든 다리의 산 날에, start에 시작하는 1시간봉의 종가(= 한 시간 뒤의 값)에서 판다.
    k가 None이면 조건 없이, 숫자면 그 값 ≥ px × (1 + k × vol5 %)일 때만. src="min"이면 같은 시각을 1분봉(끝나기 1분 전 봉의 종가)으로.
    → [(d, base, cand)], 걸린 날의 자세한 줄 [{d, leg, px, v, raw, k, base, cand}]"""
    G = bought(code, frac, a, b, cost)
    H = hours(code) if src == "hour" else minutes(code)
    at = "%02d59" % int(start[:2])
    rows, hit = [], []
    for g in G:
        cand = g["base"]
        if g["leg"] in legs:
            v = val_at(H, g, start) if src == "hour" else val_min(H, g, at)
            if v and (k is None or v[0] >= g["px"] * (1 + k * g["v5"] / 100)):
                cand = sell_time(g, v, cost, part)
                hit.append({"d": g["d"], "leg": g["leg"], "px": g["px"], "v": v[0], "raw": v[1], "k": v[2], "c": g["c"], "w": g["w"], "base": g["base"], "cand": cand})
        rows.append((g["d"], g["base"], cand))
    return rows, hit
