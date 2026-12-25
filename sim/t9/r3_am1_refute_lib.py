"""팀 9 셋째 바퀴 · am1 묶음 반박자의 공통 계산. 주문 없음 · 키움을 부르지 않음 · 읽기만.

검증자의 코드(sim/t9/r3_am1_r2_legsexit_am1.py) · 얼린 스크립트(sim/t9/r2_legsexit_am1.py) · 시험대(sim/day_eval.py · sim/exit_study.py)를
부르지 않고 원자료에서 따로 낸다. 맞대기는 r3_am1_refute_run.py가 읽기만으로 한다.

규칙(collect/data/team9/r3/am1_brief.md):
  사는 날 = pup2 ≥ a 또는 간격 ÷ vol5 ≥ g (a · g는 rethink.json의 그해 값, pup2 · 간격 · vol5는 pup_233740.json — 모든 종목에 같은 판정).
  넣는 돈 w = frac × min(1, 그 종목의 앞 두 해 vol5 가운데 값 ÷ 오늘 vol5).  vol5 = 직전 5거래일 (고 − 저) ÷ 시가 %의 평균.
  지금 규칙(base) = 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%)에 사서 일봉 종가(종가 단일가)에 판다. 수수료 한쪽 0.015%.
  후보(cand) = 09:05의 값 + 한 칸에 사서 10:00의 값 − 한 칸에 판다. '그 시각의 값' = 그 시각 또는 그 앞에 끝난 마지막 1분봉의 종가.
  1분봉의 시각은 시작 분(0904 봉 = 9:04:00 ~ 9:04:59) → 9:05:00에 아는 마지막 값은 0904 봉의 종가다.
  손익은 계좌 대비 % = w × 넣은 돈 대비 %.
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
FIND = ("20251201", "20260630")
LOCK = ("20260701", "20261224")
FEE_PCT, SLIP, MIN_AMT_EOK = 0.015, 0.027, 10.0
_cache = {}


def tick_of(p):
    return 5.0 if p >= 2000 else 1.0


def pnl(buy, sell, fee_pct=FEE_PCT):
    """buy에 사서 sell에 판 손익 %(수수료 양쪽)."""
    f = fee_pct / 100.0
    return (sell * (1.0 - f) / (buy * (1.0 + f)) - 1.0) * 100.0


def avg(xs):
    return sum(xs) / len(xs) if xs else 0.0


def tval(xs):
    if len(xs) < 3:
        return 0.0
    s = st.stdev(xs)
    return avg(xs) / (s / math.sqrt(len(xs))) if s > 0 else 0.0


def drawdown(xs):
    top = run = low = 0.0
    for x in xs:
        run += x
        if run > top:
            top = run
        if run - top < low:
            low = run - top
    return low


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return 0.0
    se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
    return (avg(a) - avg(b)) / se if se > 0 else 0.0


def corr(a, b):
    n = len(a)
    if n < 3:
        return 0.0
    ma, mb = avg(a), avg(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa > 0 and sb > 0 else 0.0


# ---------------------------------------------------------------- 원자료(읽을 때 날짜로 자른다)
def daily_rows(code, hi):
    key = ("daily", code, hi)
    if key not in _cache:
        rows = []
        with open(os.path.join(DATA, "etf", code + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["date"] > hi:
                    continue
                try:
                    o, h, l, c, v = float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"] or 0)
                except ValueError:
                    continue
                if o > 0 and c > 0:
                    rows.append((r["date"], o, h, l, c, v))
        rows.sort()
        _cache[key] = rows
    return _cache[key]


def judge_file():
    if "pup" not in _cache:
        with open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8") as f:
            _cache["pup"] = json.load(f)
    return _cache["pup"]


def thresholds():
    if "plan" not in _cache:
        with open(os.path.join(DATA, "rethink.json"), encoding="utf-8") as f:
            _cache["plan"] = json.load(f)["params"]["B"]
    return _cache["plan"]


def minute_bars(code, lo, hi):
    """{날: [(시작 HHMM, 시, 고, 저, 종, 량)]} — 실제 값."""
    key = ("min", code, lo, hi)
    if key not in _cache:
        out = {}
        with open(os.path.join(DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
            rd = csv.reader(f)
            next(rd)
            for tm, o, h, l, c, v in rd:
                d = tm[:8]
                if d < lo or d > hi:
                    continue
                out.setdefault(d, []).append((tm[8:12], float(o), float(h), float(l), float(c), float(v)))
        for d in out:
            out[d].sort()
        _cache[key] = out
    return _cache[key]


# ---------------------------------------------------------------- 날마다의 표(사는 날 · 쉬는 날 모두)
def day_table(code, lo, hi, frac=1.0, cx=1.0):
    """[lo, hi]의 모든 날: [{d, o, h, l, c, v5, w, px, go, leg, pup2, gz}]. cx = 9시 1분 비용 · 반 칸의 배수."""
    rows = daily_rows(code, hi)
    P, TH = judge_file(), thresholds()
    spans, turnover, v5_by_year = [], [], {}
    out = []
    for (d, o, h, l, c, v) in rows:
        v5 = avg(spans[-5:]) if len(spans) >= 3 else None
        amt = avg(turnover[-20:]) if len(turnover) >= 5 else None
        if v5 is not None:
            v5_by_year.setdefault(d[:4], []).append(v5)
        spans.append((h - l) / o * 100.0)
        turnover.append(c * v / 1e8)
        if d < lo or d > hi:
            continue
        y = int(d[:4])
        ref = v5_by_year.get(str(y - 2), []) + v5_by_year.get(str(y - 1), [])
        vv = v5 if v5 else 3.0
        vw = min(1.0, st.median(ref) / vv) if len(ref) >= 300 else None
        if vw is None:
            raise SystemExit("%s %s: 앞 두 해 vol5가 %d일뿐" % (code, d, len(ref)))
        px = o * (1.0 + cx * (SLIP * vv + 0.5 * tick_of(o) / o * 100.0) / 100.0)
        p, th = P.get(d), TH.get(d[:4])
        go, leg, pup2, gz = False, "", None, None
        if p and p.get("pup2") is not None and th:
            pup2 = p["pup2"]
            gz = p["gap"] / p["vol5"] if p.get("vol5") else 0.0
            a_ok, g_ok = pup2 >= th["a"], gz >= th["g"]
            leg = ("P" if a_ok else "") + ("G" if g_ok else "")
            go = (a_ok or g_ok) and amt is not None and amt >= MIN_AMT_EOK
        out.append({"d": d, "o": o, "h": h, "l": l, "c": c, "v5": vv, "w": frac * vw, "px": px, "go": go, "leg": leg, "pup2": pup2, "gz": gz})
    return out


def before(bars, hhmm):
    """hhmm 또는 그 앞에 끝난 마지막 봉 (시작 < hhmm). 없으면 None."""
    hit = None
    for b in bars:
        if b[0] >= hhmm:
            break
        hit = b
    return hit


def at_or_after(bars, hhmm, limit="1520"):
    """hhmm 또는 그 뒤에 시작하는 첫 봉(정규장 안). 없으면 None."""
    for b in bars:
        if b[0] >= hhmm:
            return b if b[0] < limit else None
    return None


def minutes(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[2:])


def one_day(g, bars, tb="0905", ts="1000", nt=1.0, cx=1.0, how="prev"):
    """→ dict(base, cand, same, real01, real01s, late, …) 모두 계좌 대비 %.
    how 'prev' = 그 앞에 끝난 마지막 봉의 종가(얼린 정의), 'next' = 그 시각에(또는 그 뒤 처음) 시작하는 봉의 시가.
    nt = 후보의 칸 수(사는 쪽 + nt칸, 파는 쪽 − nt칸. cx배 한다), cx = 비용 배수(수수료 · 9시 1분 비용 · 반 칸)."""
    fee = FEE_PCT * cx
    base = g["w"] * pnl(g["px"], g["c"], fee)
    k = g["o"] / bars[0][1]                              # 일봉(고친 값) ÷ 1분봉(실제 값)
    if how == "prev":
        bb, sb = before(bars, tb), before(bars, ts)
        pb, ps = (bb[4] if bb else None), (sb[4] if sb else None)
    else:
        bb, sb = at_or_after(bars, tb), at_or_after(bars, ts)
        pb, ps = (bb[1] if bb else None), (sb[1] if sb else None)
    row = {"d": g["d"], "w": g["w"], "base": base, "k": k, "first": bars[0][0], "leg": g["leg"], "go": g["go"]}
    if pb is None or ps is None:                         # 늦게 여는 날: 지금 규칙 그대로(얼린 정의)
        row.update(cand=base, same=base, late=True)
        return row
    buy, sell = pb + nt * cx * tick_of(pb), ps - nt * cx * tick_of(ps)
    row.update(late=False, pb=pb, ps=ps, cand=g["w"] * pnl(buy, sell, fee), same=g["w"] * pnl(g["px"] / k, sell, fee),
               raw=pnl(buy, sell, fee), raw_same=pnl(g["px"] / k, sell, fee),
               stale_b=minutes(tb) - minutes(bb[0]) - 1 if how == "prev" else minutes(bb[0]) - minutes(tb),
               stale_s=minutes(ts) - minutes(sb[0]) - 1 if how == "prev" else minutes(sb[0]) - minutes(ts))
    b01 = before(bars, "0901")                           # 0900 봉(9:01:00에 아는 마지막 값)
    if b01:
        r01 = b01[4] + tick_of(b01[4])
        row.update(p01=b01[4], real_base=g["w"] * pnl(r01, g["c"] / k, fee), real_same=g["w"] * pnl(r01, sell, fee),
                   m_o_01=(b01[4] / bars[0][1] - 1) * 100, m_01_b=(pb / b01[4] - 1) * 100)
    row.update(m_b_s=(ps / pb - 1) * 100, m_s_c=(g["c"] / k / ps - 1) * 100)
    return row


def run(code, lo, hi, tb="0905", ts="1000", nt=1.0, cx=1.0, how="prev", frac=1.0, which="go"):
    """which 'go' = 사는 날, 'rest' = 쉬는 날, 'all' = 모든 날. 1분봉 파일에 없는 날은 뺀다."""
    T = day_table(code, lo, hi, frac, cx)
    M = minute_bars(code, lo, hi)
    out = []
    for g in T:
        if which == "go" and not g["go"]:
            continue
        if which == "rest" and g["go"]:
            continue
        bars = M.get(g["d"])
        if not bars:
            continue
        out.append(one_day(g, bars, tb, ts, nt, cx, how))
    return out


def brief(xs):
    n = len(xs)
    return {"n": n, "sum": sum(xs), "mean": avg(xs), "t": tval(xs), "mdd": drawdown(xs), "worst": min(xs) if xs else 0.0,
            "sd": st.stdev(xs) if n > 1 else 0.0, "win": sum(x > 0 for x in xs)}


def fmt(name, s):
    return "  %-30s %3d일 합 %+7.2f%% · 한 번 평균 %+.3f%%(t %+.2f) · 이익 %2d일 · 폭 %+6.2f · 가장 나쁜 날 %+6.2f · 흔들림 %.2f" % (
        name, s["n"], s["sum"], s["mean"], s["t"], s["win"], s["mdd"], s["worst"], s["sd"])


def ratio_txt(c, b):
    return ("%.0f%%" % (100.0 * c / b)) if b > 0 else "기준 합 ≤ 0"


def line90(c, b):
    return c >= 0.9 * b if b > 0 else c >= b


def save_csv(name, rows, keys=("base", "cand")):
    p = os.path.join(OUT, name)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d"] + list(keys))
        for r in rows:
            w.writerow([r["d"]] + ["%.6f" % r[k] for k in keys])
    return p
