"""팀 5(§4-55)가 같이 쓰는 자료 읽기 · 비용 · 채점. 날짜를 잘못 맞춰 그날 뒤의 값이 섞이는 것을 막으려고 한곳에 모았다.

잠금: 환경 변수 T5_ROLE=explore(기본)이면 일봉 · 수급은 2019-11 ~ 2025-06, 1시간봉은 2025-06 ~ 2026-09만 돌려준다. T5_ROLE=verify면 전부(그 앞뒤가 처음 보는 기간). 해외 자료(world)는 자르지 않는다.

자료(collect/newinfo.py가 받음, collect/data/newinfo/)
  etfday(code)      국내 ETF 일봉, 상장일부터 → [(날, 시가, 고가, 저가, 종가, 거래량, 외국인 보유 %)]. 수정주가(분배금을 되돌려 고친 값)라 옛 값의 호가 칸은 정확하지 않다
  hour(code)        1시간봉 → {날: {'0900': (시가, 고가, 저가, 종가), … '1400'}}. 'HH00' 봉은 HH:00 ~ HH+1:00. HH시의 값 = price_at(H, 날, 'HH00') = 그 봉의 시가. 15:00 뒤는 없다(종가는 close_raw(H, D, 날)로. 분배금을 주는 ETF는 일봉과 단위가 다르다). 키움 1분봉과 값이 같음을 확인했다(2025-12 ~ )
  flow(idx)         KOSPI · KOSDAQ · FUT 투자자별 순매수(억 원; FUT는 계약 금액) → {날: (개인, 외국인, 기관)}. 확정값은 장 뒤에 나온다
  etfflow(code)     ETF별 외국인 · 기관 · 개인 순매수(주) → {날: (외국인, 기관, 개인, 거래량)}. 확정값은 장 뒤
  world(name)       해외 일봉 → {그 나라 날짜: (시가, 고가, 저가, 종가)}. world_hour(name)  해외 1시간봉(한국 시각) → [(YYYYMMDDHHMM, 시가, 고가, 저가, 종가)]
그 시각에 알 수 있는 값
  asof(dic, day)            day보다 앞선 날짜의 마지막 값(그날 아침 9시에 아는 값: 전날까지의 수급, 그날 새벽에 끝난 미국 장)
  known_hour(rows, stamp)   stamp(YYYYMMDDHHMM, 한국 시각)까지 '끝난' 1시간봉만
비용(시험대 sim/day_eval.py와 같다)
  buy_open(o, vol5)  9시 1분쯤 매수, buy_mid(p)  장중 매수(+1칸 또는 0.05% 가운데 큰 쪽), buy_close(c)  장 끝 매수, sell_mid(p) · sell_close(c)  장중 · 장 끝 매도. 시가 · 종가 단일가 매도는 그 값
  net(buy, sell)     수수료 양쪽 0.015%를 뺀 %. net2는 비용 두 배(사고판 값의 불리함과 수수료를 두 배)
채점
  score(L, name)     [(날, 손익%)] → 거래 수 · 날 수 · 평균 · 이김 · 날 단위 t · 합 · 좋은 3일 뺀 합 · 최악
  placebo(all, L)    같은 수의 날을 아무렇게나 골랐을 때 이만큼 나올 비율
  base(kind)         지금 추천의 날마다 손익 {날: %}(gen · pen, rethink 기준). add(kind, {날: 더한 %})  더했을 때의 복리 · 줄어든 폭
"""
import csv
import json
import math
import os
import random
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "collect", "data")
NEW = os.path.join(DATA, "newinfo")
ROLE = os.environ.get("T5_ROLE", "explore")     # explore(탐색자): 아래 기간만 보인다. verify(검증자 · 정리): 전부
SEE = {"day": ("20191101", "20250630"), "hour": ("20250601", "20260930")}


def _see(kind, d):
    return ROLE == "verify" or SEE[kind][0] <= d <= SEE[kind][1]


F = lambda x: float(x) if x not in ("", None) else float("nan")


def _rows(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def etfday(code):
    return [(r["date"], F(r["open"]), F(r["high"]), F(r["low"]), F(r["close"]), F(r["volume"]), F(r["foreign_pct"])) for r in _rows(NEW, "etfday", code + ".csv") if F(r["open"]) > 0 and F(r["volume"]) > 0 and _see("day", r["date"])]


def hour(code):
    o = {}
    for r in _rows(NEW, "hour", code + ".csv"):
        if r["time"] < "1500" and _see("hour", r["date"]):
            o.setdefault(r["date"], {})[r["time"]] = (F(r["open"]), F(r["high"]), F(r["low"]), F(r["close"]))
    return o


def price_at(H, day, hhmm):
    b = H.get(day, {}).get(hhmm)
    if b:
        return b[0]
    if hhmm == "1500" and "1400" in H.get(day, {}):
        return H[day]["1400"][3]
    return None


def close_raw(H, D, day):
    """1시간봉과 같은 단위의 그날 종가. 분배금을 주는 ETF(069500 · 091160 등)는 일봉이 고친 값이라 1시간봉(실제 값)과 어긋난다 → 그날 시가끼리의 비율로 맞춘다. D = {날: etfday 줄}"""
    x, h = D.get(day), H.get(day, {}).get("0900")
    return x[4] * h[0] / x[1] if x and h else None


def flow(idx):
    return {r["date"]: (F(r["person"]), F(r["foreign"]), F(r["inst"])) for r in _rows(NEW, "flow", idx + ".csv") if _see("day", r["date"])}


def program(idx):
    """프로그램매매 순매수(백만 원) KOSPI 2002-08 ~ · KOSDAQ 2003-01 ~ → {날: (지수, 차익, 비차익, 합)}. 장 뒤에 확정되므로 그날 판단에는 asof로 전날까지만"""
    return {r["date"]: (F(r["index"]), F(r["arb"]), F(r["nonarb"]), F(r["all"])) for r in _rows(NEW, "program", "day_" + idx + ".csv") if _see("day", r["date"])}


def etfflow(code):
    return {r["date"]: (F(r["foreign"]), F(r["inst"]), F(r["person"]), F(r["volume"])) for r in _rows(NEW, "etfflow", code + ".csv") if _see("day", r["date"])}


def world(name):
    return {r["date"]: (F(r["open"]), F(r["high"]), F(r["low"]), F(r["close"])) for r in _rows(NEW, "world", name + ".csv")}


def world_hour(name):
    return [(r["date"] + r["time"], F(r["open"]), F(r["high"]), F(r["low"]), F(r["close"])) for r in _rows(NEW, "world_hour", name + ".csv")]


def asof(dic, day, n=1):
    """day보다 앞선 마지막 n개 (날짜, 값). 하나면 그대로, 여럿이면 옛것부터."""
    import bisect
    ks = _keys(dic, sorted)
    i = bisect.bisect_left(ks, day)
    L = [(k, dic[k]) for k in ks[max(0, i - n):i]]
    return (L[0] if L else None) if n == 1 else L


_KEYS = {}


def _keys(x, f):
    """날짜 목록을 기억해 두되, 같은 객체이고 길이가 그대로일 때만 쓴다(객체도 함께 붙들어 id가 다시 쓰이지 않게). 2026-12-22 고침: 전에는 버려진 사전의 옛 목록을 돌려줄 수 있었다."""
    k = _KEYS.get(id(x))
    if k is None or k[0] is not x or k[1] != len(x):
        k = _KEYS[id(x)] = (x, len(x), f(x))
        if len(_KEYS) > 400:
            _KEYS.pop(next(iter(_KEYS)))
    return k[2]


def known_hour(rows, stamp):
    import bisect
    ks = _keys(rows, lambda z: [r[0] for r in z])
    h, d = int(stamp[8:10]), stamp[:8]
    lim = d + "%02d%s" % (h - 1, stamp[10:]) if h > 0 else d + "0000"      # 봉이 끝나는 때(시작 + 1시간) ≤ stamp
    return rows[:bisect.bisect_right(ks, lim)]


tick = lambda p: 1.0 if p < 2000 else 5.0
buy_open = lambda o, vol5: o * (1 + 0.027 * vol5) + tick(o) / 2
buy_mid = lambda p: p + max(tick(p), p * 0.0005)
sell_mid = lambda p: p - max(tick(p), p * 0.0005)
buy_close = lambda c: c + tick(c) / 2 + c * 0.0005
sell_close = lambda c: c - tick(c) / 2 - c * 0.0005
net = lambda b, s: (s / b - 1) * 100 - 0.03
net2 = lambda ref_b, b, ref_s, s: ((2 * s - ref_s) / (2 * b - ref_b) - 1) * 100 - 0.06


def vol5(D, i):
    """D = etfday, i번째 날 아침에 아는 직전 5일 평균 하루 폭(비율)."""
    if i < 6:
        return None
    return st.mean((D[k][2] - D[k][3]) / D[k - 1][4] for k in range(i - 5, i))


def score(L, name="", show=True):
    if len(L) < 3:
        if show:
            print("%-28s %d번(너무 적음)" % (name, len(L)))
        return None
    dd = {}
    for d, r in L:
        dd.setdefault(d, []).append(r)
    v, m = [st.mean(x) for x in dd.values()], [r for _, r in L]
    sd = st.stdev(v) if len(v) > 2 else 0
    o = {"n": len(L), "days": len(v), "mean": st.mean(m), "win": sum(x > 0 for x in m) / len(m), "t": st.mean(v) / sd * math.sqrt(len(v)) if sd else 0.0,
         "sum": sum(v), "minus3": sum(sorted(v)[:-3]), "worst": min(v)}
    if show:
        print("%-28s %4d번 %4d일 한 번 %+.3f 이김 %2.0f%% t %+.1f 날마다 합 %+.1f 좋은 3일 빼면 %+.1f 최악 %+.1f" % (name, o["n"], o["days"], o["mean"], o["win"] * 100, o["t"], o["sum"], o["minus3"], o["worst"]))
    return o


def placebo(pool, L, n=5000, seed=1):
    """pool: 고를 수 있었던 모든 (날, 손익). L: 고른 것. → 아무 날이나 같은 수만큼 골라도 평균이 이만큼 좋을 비율(작을수록 신호가 진짜). 날로 묶어 뽑는다."""
    def by_day(z):
        o = {}
        for d, r in z:
            o.setdefault(d, []).append(r)
        return [st.mean(v) for v in o.values()]
    rnd, x, y = random.Random(seed), by_day(pool), by_day(L)
    m = st.mean(y)
    return sum(st.mean(rnd.sample(x, len(y))) >= m for _ in range(n)) / n


def base(kind="gen"):
    return {d: r for d, r in json.load(open(os.path.join(DATA, "team5", "base.json")))[kind]}


def add(kind, extra, a="20220101", b="99999999", show=True, name=""):
    B, e, p, m, w = base(kind), 1.0, 1.0, 0.0, 0.0
    b0, p0, m0 = 1.0, 1.0, 0.0
    for d in sorted(B):
        if a <= d <= b:
            r = B[d] + extra.get(d, 0.0)
            e *= 1 + r / 100; p = max(p, e); m = min(m, e / p - 1); w = min(w, r)
            b0 *= 1 + B[d] / 100; p0 = max(p0, b0); m0 = min(m0, b0 / p0 - 1)
    o = {"base": (b0 - 1) * 100, "base_mdd": m0 * 100, "new": (e - 1) * 100, "mdd": m * 100, "worst": w}
    if show:
        print("%-20s %s ~ 지금 추천 %+.1f%%(폭 %.1f) → %+.1f%%(폭 %.1f, 최악일 %.1f)" % (name, a, o["base"], o["base_mdd"], o["new"], o["mdd"], o["worst"]))
    return o
