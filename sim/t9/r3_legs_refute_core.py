"""팀 9 셋째 바퀴 · legs 묶음 반박자의 계산(검증자 · 얼린 쪽의 코드를 부르지 않고 원자료에서 따로 짠 것). 주문 없음 · 키움을 부르지 않음 · 읽기만.

원자료:
  일봉      collect/data/etf/<종목>.csv           date,o,h,l,c,v      (분배금으로 고친 값. 233740 · 122630은 실제 값과 같다)
  1시간봉   collect/data/newinfo/hour/<종목>.csv  date,time(시작 시각),open,high,low,close,volume   (실제 값, 1500 줄은 종가 하나)
  1분봉     collect/data/kiwoom_min_<종목>.csv    tm(시작 분),o,h,l,c,v                              (실제 값, 2025-12 ~)
  판단 값   collect/data/pup_233740.json (그날 9시 시가까지로 낸 pup2 · gap · vol5)   그해의 기준 collect/data/rethink.json params.B

지금 규칙(반박자가 읽은 대로):
  산다       pup2 ≥ a 또는 gap ÷ vol5 ≥ g                      다리 P = 앞만 · G = 뒤만 · PG = 둘 다 · "" = 쉰다
  산 값      px = 시가 × (1 + x × (0.027 × v5 + 호가 반 칸 %) ÷ 100)   v5 = 그 종목 일봉의 직전 5거래일 (고 − 저) ÷ 시가 % 평균
  넣는 돈    w = frac × min(1, 앞 두 달력 해의 v5 가운데 값 ÷ 오늘 v5)
  종가 매도  (종가 × (1 − x × 0.015%)) ÷ (px × (1 + x × 0.015%)) − 1      x = 비용 배수
  시각 매도  (그 시각의 실제 값 − x × 한 칸) × k        k = 일봉 시가 ÷ 그날 첫 장중 봉의 시가(분배금 맞춤)

모든 날(쉬는 날도)을 같은 식으로 낸다: 쉬는 날은 '샀다면'의 값이다(우연 비교 · 쉬는 날에 같은 처리에 쓴다).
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
FEE_PCT, SLIP_K = 0.015, 0.027
FIND = ("20240101", "20251231")
LOCK = ("20260102", "20261224")
H1, H2 = ("20260101", "20260630"), ("20260701", "20261231")


def tick(p):
    return 5.0 if p >= 2000 else 1.0


_mem = {}


def daily(code):
    k = ("d", code)
    if k not in _mem:
        R = []
        with open(os.path.join(DATA, "etf", code + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    o, h, l, c = (float(r[x]) for x in "ohlc")
                except ValueError:
                    continue
                if o > 0 and c > 0:
                    R.append((r["date"], o, h, l, c))
        R.sort()
        _mem[k] = R
    return _mem[k]


def hour_raw(code):
    """{날: {시작 시각 'HH00': (시, 고, 저, 종)}} — 1500 줄(종가 하나)은 뺀다."""
    k = ("h", code)
    if k not in _mem:
        R = {}
        with open(os.path.join(DATA, "newinfo", "hour", code + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["time"] < "1500":
                    R.setdefault(r["date"], {})[r["time"]] = (float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))
        _mem[k] = R
    return _mem[k]


def min_raw(code):
    """{날: {시작 분 'HHMM': (시, 고, 저, 종)}}"""
    k = ("m", code)
    if k not in _mem:
        R = {}
        p = os.path.join(DATA, "kiwoom_min_%s.csv" % code)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    R.setdefault(r["tm"][:8], {})[r["tm"][8:12]] = (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]))
        _mem[k] = R
    return _mem[k]


def judge_vals():
    if "j" not in _mem:
        _mem["j"] = (json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8")),
                     json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"])
    return _mem["j"]


def leg(d, shift_vals=None):
    """그날의 다리. shift_vals를 주면 그 날(다른 날)의 판단 값으로 오늘의 다리를 매긴다(깃발 밀기용)."""
    pup, ag = judge_vals()
    P, Y = pup.get(shift_vals or d), ag.get(d[:4])
    if not P or P.get("pup2") is None or not Y:
        return None
    gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
    p, g = P["pup2"] >= Y["a"], gz >= Y["g"]
    return "PG" if (p and g) else "P" if p else "G" if g else ""


def days(code="233740", frac=1.0, a=LOCK[0], b=LOCK[1], cost=1.0):
    """기간의 모든 거래일(일봉이 있는 날): [{d, leg, go, o, h, l, c, v5, px, w, tk, fee, base(계좌 대비 %), raw(넣은 돈 대비 %)}]"""
    D = daily(code)
    rng = [(h - l) / o * 100 for (_, o, h, l, _) in D]
    v5 = {D[i][0]: sum(rng[i - 5:i]) / 5 for i in range(5, len(D))}
    refs = {}

    def ref(y):
        if y not in refs:
            xs = [v for d, v in v5.items() if str(int(y) - 2) <= d[:4] < y]
            refs[y] = st.median(xs) if len(xs) >= 60 else None
        return refs[y]

    fee = cost * FEE_PCT / 100
    out = []
    for i, (d, o, h, l, c) in enumerate(D):
        if not a <= d <= b or d not in v5:
            continue
        lg = leg(d)
        tk = tick(o)
        px = o * (1 + cost * (SLIP_K * v5[d] + 0.5 * tk / o * 100) / 100)
        r = ref(d[:4])
        w = frac * (min(1.0, r / v5[d]) if r else 1.0)
        raw = (c * (1 - fee) / (px * (1 + fee)) - 1) * 100
        out.append({"d": d, "i": i, "leg": lg, "go": bool(lg), "o": o, "h": h, "l": l, "c": c, "v5": v5[d], "px": px, "w": w, "tk": tk, "fee": fee,
                    "raw": raw, "base": w * raw, "prev": D[i - 1][0], "prev2": D[i - 2][0]})
    return out


def kfac(code, g, src="hour"):
    """분배금 맞춤 배율: 일봉 시가 ÷ 그날 첫 장중 봉의 시가. 봉이 없으면 None."""
    B = (hour_raw(code) if src == "hour" else min_raw(code)).get(g["d"])
    if not B:
        return None
    f = B[min(B)][0]
    return g["o"] / f if f > 0 else 1.0


def value_at(code, g, T="1000", src="hour", align=True):
    """T시의 값(T 바로 앞에 끝나는 봉의 종가) → (맞춘 값, 실제 값, 배율) 또는 None.
    hour: 시작 시각 T − 1시간인 봉의 종가(9시 봉이 그날 첫 봉이 아니면 없는 것으로 본다 = 늦게 여는 날 · 자료 구멍).
    min : 시작 분 T − 1분인 봉의 종가(첫 봉이 9:05 뒤면 없는 것으로 본다)."""
    if src == "hour":
        B = hour_raw(code).get(g["d"])
        st_ = "%02d00" % (int(T[:2]) - 1)
        if not B or st_ not in B or min(B) != "0900":
            return None
    else:
        B = min_raw(code).get(g["d"])
        m = int(T[:2]) * 60 + int(T[2:]) - 1
        st_ = "%02d%02d" % divmod(m, 60)
        if not B or st_ not in B or min(B) > "0905":
            return None
    k = (g["o"] / B[min(B)][0] if B[min(B)][0] > 0 else 1.0) if align else 1.0
    return B[st_][3] * k, B[st_][3], k


def pnl(px, sell, fee):
    return (sell * (1 - fee) / (px * (1 + fee)) - 1) * 100


def sell_at(g, v, cost=1.0, part=1.0, ticks=1.0, raw_px=None):
    """시각 매도의 계좌 대비 %. raw_px를 주면 그 실제 값에 판 것으로(불리한 체결 가정용)."""
    adj, raw, k = v
    rp = raw if raw_px is None else raw_px
    s = (rp - cost * ticks * tick(rp)) * k
    return g["w"] * (part * pnl(g["px"], s, g["fee"]) + (1 - part) * g["raw"])


def rule_rows(G, code="233740", legs=("P",), thr=0.0, T="1000", src="hour", cost=1.0, part=1.0, flag=None, align=True):
    """G(산 날 또는 아무 날의 줄)에 '그 다리의 날이 T시에 값 ≥ px × (1 + thr × v5 %)이면(thr None이면 조건 없이) T시 값 − 한 칸에 part만큼 판다'.
    flag(g) → bool을 주면 다리 대신 그 깃발로 고른다. → [(d, base, cand)], 걸린 날 [{…}]"""
    rows, hit = [], []
    for g in G:
        cand = g["base"]
        on = flag(g) if flag else (g["leg"] in legs)
        if on:
            v = value_at(code, g, T, src, align)
            if v and (thr is None or v[0] >= g["px"] * (1 + thr * g["v5"] / 100)):
                cand = sell_at(g, v, cost, part)
                hit.append(dict(g, v=v[0], vraw=v[1], k=v[2], cand=cand))
        rows.append((g["d"], g["base"], cand))
    return rows, hit


# ------------------------------------------------------------------ 셈 · 파일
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


def dsum(rows, lo="0", hi="9"):
    return sum(y - x for (d, x, y) in rows if lo <= d <= hi)


def nch(rows, lo="0", hi="9"):
    return sum(abs(y - x) > 1e-9 for (d, x, y) in rows if lo <= d <= hi)


def brief(rows):
    if not rows:
        return "날 없음"
    df = [y - x for (_, x, y) in rows]
    ch = [x for x in df if abs(x) > 1e-9]
    return "%d일 기준 %+.2f → 후보 %+.2f · 차이 %+.2f%%p(t %+.2f) · 바뀐 날 %d(이김 %d · 짐 %d) · 가장 나쁜 날 %+.2f → %+.2f · 폭 %+.2f → %+.2f · 상 %+.2f(%d) · 하 %+.2f(%d)" % (
        len(rows), sum(r[1] for r in rows), sum(r[2] for r in rows), sum(df), tstat(df), len(ch), sum(x > 0 for x in ch), sum(x < 0 for x in ch),
        min(r[1] for r in rows), min(r[2] for r in rows), mdd([r[1] for r in rows]), mdd([r[2] for r in rows]),
        dsum(rows, *H1), nch(rows, *H1), dsum(rows, *H2), nch(rows, *H2))


def write(name, rows):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name + ".csv")
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for (d, x, y) in rows:
            w.writerow([d, "%.6f" % x, "%.6f" % y])
    return p


def read(path):
    R = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            R[r["d"]] = (float(r["base"]), float(r["cand"]))
    return R
