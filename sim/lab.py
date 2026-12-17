"""'어떤 행동을 넣으면 이익이 나는가'를 찾아볼 때 쓰는 실험용 계산기(2026-12-17). 결과와 읽는 법은 docs/handoff.md §4-3.

틱(실제 체결) 계산: 하루치 signal_sim.prepare() 결과를 받아 (손익 원, 부가 정보)를 돌려준다. 장 끝에 남은 것은 마지막 체결가 − 1칸에 정리.
  sim_sig    기본 규칙 + 조건(손절, 시간 손절, 이동평균, 고점 회피, 시간대). 조건이 없으면 signal_sim.run()과 같은 값이다.
  sim_pool   물타기(한 덩어리): 1단위 매수 → step칸 내려올 때마다 직전 수량 × mult 추가 → 전체를 평균 단가 + g칸에 매도.
  sim_pool2  sim_pool + 장중 최악의 평가 손익, 물타기를 다 쓴 뒤의 손절(cut).
  sim_dip    눌림 매수(지정가): 최근 고점에서 dn칸 아래에 매수, 산 값 + g칸에 매도.
  sim_trail  추세 따라가기: 저점에서 up칸 오르면 사고, 산 뒤 최고가에서 trail칸 내려오면 판다.
  oracle     미래를 다 아는 사람이 1단위로 반복 매매할 때의 최대 이익(보수적 체결). 넘을 수 없는 상한선이다.
1분봉 근사: pool_bars(물타기). 봉 안의 순서를 모르므로 불리한 순서(hl)와 유리한 순서(lh)를 같이 본다.
  같은 19일을 틱으로 계산한 값과 설정별로 크게 다르다. 설정 하나의 값이 아니라 여러 설정·여러 날의 분포만 본다.
무너지는 날을 막는 실험(§4-4): features(쉬는 날을 고를 때 쓰는 값), pool_bars2·sim_pool3(시작 시각, 진입 조건, 끝까지 탄 뒤 그날 중단, 손절),
  pool_carry(장 끝에 팔지 않고 버티기).
사지 말아야 할 때 쉬기(§4-7): load_bars_tv, rest_mask(쉬는 시간 표시) → sim_sig·sim_pool3의 blocked, pool_bars2의 enter_ok·add_ok.
틱띠기 + RSI 타점 물타기 탈출(§4-8, 사용자가 말한 구조): rsi_events, sim_scalp_rescue.
물린 것 처리(§4-9): sim_sig2(손절, 시간 정리, 손절 뒤 쉬기, 본전 탈출).

cons=True 보수적(주문 1초 지연, 시장가는 그 뒤 1초 안의 가장 불리한 값, 지정가는 지나가야 체결) / False 낙관적.
"""
import collections
import csv
import math
import os
import statistics

from . import signal_sim as S
from . import ticks as T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TICK, FEE = 5, 0.00015


def load(data_dir=None, code="122630"):
    """(날짜 리스트, prepare() 결과 리스트). 자료가 깨진 날은 뺀다."""
    raw = T.load_days(data_dir or os.path.join(ROOT, "collect", "data"), code)
    names = [d for d, (_, rows) in raw.items() if not T.broken(rows)]
    return names, [S.prepare(raw[d][1]) for d in names]


def moving_avg(day, w):
    """체결마다: 직전 w초 동안의 (초별 마지막 값) 평균."""
    secs, lv = day[0], day[1]
    s0, s1 = secs[0], secs[-1]
    per, j, cur = [], 0, lv[0]
    for s in range(s0, s1 + 1):
        while j < len(secs) and secs[j] <= s:
            cur = lv[j]
            j += 1
        per.append(cur)
    pre = [0]
    for x in per:
        pre.append(pre[-1] + x)
    out = []
    for s in secs:
        k = s - s0 + 1
        a = max(0, k - w)
        out.append((pre[k] - pre[a]) / (k - a))
    return out


def sim_sig(day, up, g, n_lots=100, stop=0, cons=True, ma=None, ma_side=0, t_from=0, t_to=10 ** 9, maxage=0, nh=0, blocked=None, dump=None):
    """기본 규칙 + 조건. ma_side +1: 이동평균 위에서만 매수, −1: 아래에서만. nh: 그날 고가에서 nh칸 이상 내려와 있을 때만 매수.
    maxage: 산 지 maxage초가 지나도 안 팔리면 시장가로 판다.
    blocked: rest_mask()의 쉬는 초 표시 — 그동안은 사지 않는다. dump: 조건이 선 초 리스트 — 그 순간 들고 있던 것을 전부 시장가로 판다."""
    secs, lv, hi, lo, _ = day
    th = 1 if cons else 0
    lots = {}          # 매수 칸 → (매도 주문이 살아나는 초, 산 초)
    pnl, buys, wins, cuts = 0.0, 0, 0, 0
    low = dayhi = lv[0]
    min_b = max_b = 0
    oldest = 10 ** 9
    di_, dumps = 0, (dump or [])
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if p > dayhi:
            dayhi = p
        if di_ < len(dumps) and t >= dumps[di_]:
            while di_ < len(dumps) and t >= dumps[di_]:
                di_ += 1
            s = min(p - 1, lo[i]) if cons else p
            for b in [b for b, a in lots.items() if a[0] <= t]:
                del lots[b]
                pnl += (s - b) * TICK - s * TICK * FEE
                cuts += 1
            min_b, max_b = (min(lots), max(lots)) if lots else (0, 0)
            oldest = min((a[1] for a in lots.values()), default=10 ** 9)
        if lots:
            if p - th >= min_b + g:
                for b in [b for b, a in lots.items() if b + g <= p - th and a[0] <= t]:
                    del lots[b]
                    pnl += g * TICK - (b + g) * TICK * FEE
                    wins += 1
                min_b, max_b = (min(lots), max(lots)) if lots else (0, 0)
            if lots and ((stop and max_b - p >= stop) or (maxage and t - oldest >= maxage)):
                for b in [b for b, a in lots.items() if a[0] <= t and ((stop and b - p >= stop) or (maxage and t - a[1] >= maxage))]:
                    s = min(p - 1, lo[i]) if cons else p
                    del lots[b]
                    pnl += (s - b) * TICK - s * TICK * FEE
                    cuts += 1
                min_b, max_b = (min(lots), max(lots)) if lots else (0, 0)
                oldest = min((a[1] for a in lots.values()), default=10 ** 9)
        if p - low >= up:
            ok = t_from <= t < t_to and (not ma_side or (p - ma[i]) * ma_side >= 0) and (not nh or dayhi - p >= nh) and not (blocked and blocked[t])
            if ok:
                b = max(p + 1, hi[i]) if cons else p
                if b not in lots and len(lots) < n_lots:
                    lots[b] = (t + 2 if cons else t, t)
                    pnl -= b * TICK * FEE
                    buys += 1
                    min_b, max_b = min(lots), max(lots)
                    oldest = min(oldest, t)
            low = p
        elif p < low:
            low = p
    last = lv[-1] - 1
    pnl += sum((last - b) * TICK - last * TICK * FEE for b in lots)
    return pnl, {"buys": buys, "wins": wins, "cuts": cuts, "left": len(lots)}


def sim_pool(day, up, g, step, mult, max_adds, cons=True):
    """물타기(한 덩어리). 신호에 1단위 매수 → 마지막 매수가에서 step칸 내려올 때마다 직전 수량 × mult를 지정가로 추가 매수(최대 max_adds번)
    → 전체를 평균 단가 + g칸에 한 번에 매도 → 비운 뒤 다음 신호를 기다린다."""
    secs, lv, hi, lo, _ = day
    th = 1 if cons else 0
    pnl, cycles, peak_units, holding = 0.0, 0, 0.0, False
    qty = cost = last_q = 0.0
    adds = sell_px = act = add_px = 0
    low = lv[0]
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if holding:
            if t >= act and p - th >= sell_px:
                pnl += (qty * sell_px - cost) * TICK - qty * sell_px * TICK * FEE
                holding, low = False, p
                cycles += 1
            elif adds < max_adds and t >= act and p + th <= add_px:
                q = last_q * mult
                qty += q
                cost += q * add_px
                pnl -= q * add_px * TICK * FEE
                last_q, adds = q, adds + 1
                sell_px = math.ceil(cost / qty + g - 1e-9)
                act = t + 2 if cons else t
                add_px -= step
                peak_units = max(peak_units, qty)
        elif p - low >= up:
            b = max(p + 1, hi[i]) if cons else p
            qty, cost, last_q, adds = 1.0, float(b), 1.0, 0
            pnl -= b * TICK * FEE
            sell_px, add_px = b + g, b - step
            act = t + 2 if cons else t
            holding, low = True, p
            peak_units = max(peak_units, 1.0)
        elif p < low:
            low = p
    left = 0.0
    if holding:
        last = lv[-1] - 1
        pnl += (qty * last - cost) * TICK - qty * last * TICK * FEE
        left = qty
    return pnl, {"cycles": cycles, "peak": peak_units, "left": left}


def pool_units(mult, max_adds):
    return sum(mult ** k for k in range(max_adds + 1))


def sim_dip(day, dn, g, n_lots=100, cons=True):
    """눌림 매수(지정가). 최근 고점에서 dn칸 아래에 매수 주문을 걸어 두고, 체결되면 산 값 + g칸에 매도. 체결될 때마다 다음 매수는 dn칸 더 아래."""
    secs, lv, hi, lo, _ = day
    th = 1 if cons else 0
    lots = {}
    pnl, buys, wins = 0.0, 0, 0
    ref = lv[0]
    buy_px, buy_act = ref - dn, secs[0]
    min_b = 0
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if lots and p - th >= min_b + g:
            for b in [b for b, a in lots.items() if b + g <= p - th and a <= t]:
                del lots[b]
                pnl += g * TICK - (b + g) * TICK * FEE
                wins += 1
            min_b = min(lots) if lots else 0
        if p > ref:
            ref, buy_px = p, p - dn
            buy_act = t + 2 if cons else t
        elif t >= buy_act and p + th <= buy_px:
            if buy_px not in lots and len(lots) < n_lots:
                lots[buy_px] = t + 2 if cons else t
                pnl -= buy_px * TICK * FEE
                buys += 1
                min_b = min(lots)
            ref = buy_px
            buy_px = ref - dn
            buy_act = t + 2 if cons else t
    last = lv[-1] - 1
    pnl += sum((last - b) * TICK - last * TICK * FEE for b in lots)
    return pnl, {"buys": buys, "wins": wins, "left": len(lots)}


def sim_trail(day, up, trail, cons=True):
    """추세 따라가기(1단위). 저점에서 up칸 오르면 사고, 산 뒤 최고가에서 trail칸 내려오면 판다."""
    secs, lv, hi, lo, _ = day
    pnl, trades, holding = 0.0, 0, False
    low = lv[0]
    b = peak = act = 0
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if holding:
            if p > peak:
                peak = p
            elif t >= act and peak - p >= trail:
                s = min(p - 1, lo[i]) if cons else p
                pnl += (s - b) * TICK - s * TICK * FEE
                holding, low = False, p
                trades += 1
        elif p - low >= up:
            b = max(p + 1, hi[i]) if cons else p
            pnl -= b * TICK * FEE
            peak, act = b, (t + 2 if cons else t)
            holding, low = True, p
        elif p < low:
            low = p
    if holding:
        last = lv[-1] - 1
        pnl += (last - b) * TICK - last * TICK * FEE
    return pnl, {"trades": trades}


def oracle(day):
    """미래를 다 아는 사람이 1단위로 사고팔기를 반복할 때의 최대 이익(원). 살 때는 그 뒤 1초 최고가(적어도 +1칸),
    팔 때는 그 뒤 1초 최저가(많아야 −1칸), 수수료 포함."""
    _, lv, hi, lo, _ = day
    cash, hold = 0.0, -1e18
    for i, p in enumerate(lv):
        b, s = max(p + 1, hi[i]) * TICK, min(p - 1, lo[i]) * TICK
        hold, cash = max(hold, cash - b * (1 + FEE)), max(cash, hold + s * (1 - FEE))
    return cash


def sim_pool2(day, up, g, step, mult, max_adds, cons=True, cut=0):
    """sim_pool + 장중 최악의 평가 손익, 탄약이 다 떨어져 있던 시간(초), cut: 마지막 물타기 값에서 cut칸 더 내려오면 전부 손절."""
    secs, lv, hi, lo, _ = day
    th = 1 if cons else 0
    pnl, cycles, peak_units, holding, cuts = 0.0, 0, 0.0, False, 0
    qty = cost = last_q = 0.0
    adds = sell_px = act = add_px = 0
    low = lv[0]
    worst, empty_sec, last_t = 0.0, 0, secs[0]
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if holding:
            if adds >= max_adds:
                empty_sec += t - last_t
            m = pnl + (qty * p - cost) * TICK
            if m < worst:
                worst = m
            if t >= act and p - th >= sell_px:
                pnl += (qty * sell_px - cost) * TICK - qty * sell_px * TICK * FEE
                holding, low = False, p
                cycles += 1
            elif adds < max_adds and t >= act and p + th <= add_px:
                q = last_q * mult
                qty += q
                cost += q * add_px
                pnl -= q * add_px * TICK * FEE
                last_q, adds = q, adds + 1
                sell_px = math.ceil(cost / qty + g - 1e-9)
                act = t + 2 if cons else t
                add_px -= step
                peak_units = max(peak_units, qty)
            elif cut and adds >= max_adds and t >= act and p <= add_px + step - cut:
                s = min(p - 1, lo[i]) if cons else p
                pnl += (qty * s - cost) * TICK - qty * s * TICK * FEE
                holding, low = False, p
                cuts += 1
        elif p - low >= up:
            b = max(p + 1, hi[i]) if cons else p
            qty, cost, last_q, adds = 1.0, float(b), 1.0, 0
            pnl -= b * TICK * FEE
            sell_px, add_px = b + g, b - step
            act = t + 2 if cons else t
            holding, low = True, p
            peak_units = max(peak_units, 1.0)
        elif p < low:
            low = p
        last_t = t
    left = 0.0
    if holding:
        last = lv[-1] - 1
        pnl += (qty * last - cost) * TICK - qty * last * TICK * FEE
        left = qty
    return pnl, {"cycles": cycles, "peak": peak_units, "left": left, "worst": worst, "empty": empty_sec, "cuts": cuts}


def load_bars(path):
    """collect/kiwoom_minute.py가 받은 1분봉 CSV → {날짜: [(시, 고, 저, 종)]} (09:00 ~ 15:19)."""
    days = collections.OrderedDict()
    for r in csv.DictReader(open(path)):
        if "0900" <= r["tm"][8:12] < "1520":
            days.setdefault(r["tm"][:8], []).append((int(r["o"]), int(r["h"]), int(r["l"]), int(r["c"])))
    return days


def pool_bars(bars, u, g, step, mult, max_adds, order="hl", fee=0.00015, cut=0):
    """u: 그날의 '한 칸'(원). order hl: 봉 안에서 고가 먼저(물타기에 불리), lh: 저가 먼저(유리).
    비어 있으면 곧바로 1단위 진입(한 칸 불리하게). 추가 매수는 지정가, 매도는 주문가를 한 칸 지나가야 체결.
    반환: (손익 원, 왕복 수, 끝까지 탔는지, 장중 최악의 평가 손익, 손절 수)"""
    G, STEP = g * u, step * u
    st = {"pnl": 0.0, "hold": False, "qty": 0.0, "cost": 0.0, "lq": 0.0, "adds": 0, "sell": 0.0, "add": 0.0}
    cycles, full, worst, cuts = 0, False, 0.0, 0

    def enter(px):
        st.update(hold=True, qty=1.0, cost=px, lq=1.0, adds=0, sell=px + G, add=px - STEP)
        st["pnl"] -= px * fee

    for o, h, l, c in bars:
        if not st["hold"]:
            enter(o + u)
        cur = o
        for x in ((h, l, c) if order == "hl" else (l, h, c)):
            if x > cur:
                while st["hold"] and x - u >= st["sell"]:
                    s = st["sell"]
                    st["pnl"] += st["qty"] * s - st["cost"] - st["qty"] * s * fee
                    st["hold"] = False
                    cycles += 1
                    if s + 2 * u <= x:
                        enter(s + 2 * u)
            elif x < cur:
                while st["hold"] and st["adds"] < max_adds and x + u <= st["add"]:
                    q = st["lq"] * mult
                    a = st["add"]
                    st["qty"] += q
                    st["cost"] += q * a
                    st["pnl"] -= q * a * fee
                    st["lq"], st["adds"] = q, st["adds"] + 1
                    st["sell"] = st["cost"] / st["qty"] + G
                    st["add"] = a - STEP
                    if st["adds"] >= max_adds:
                        full = True
                if st["hold"]:
                    if cut and st["adds"] >= max_adds and x <= st["add"] + STEP - cut * u:
                        s = st["add"] + STEP - cut * u - u
                        st["pnl"] += st["qty"] * s - st["cost"] - st["qty"] * s * fee
                        st["hold"] = False
                        cuts += 1
                    else:
                        worst = min(worst, st["pnl"] + st["qty"] * x - st["cost"])
            cur = x
    if st["hold"]:
        s = bars[-1][3] - u
        st["pnl"] += st["qty"] * s - st["cost"] - st["qty"] * s * fee
    return st["pnl"], cycles, full, worst, cuts


# ── 무너지는 날을 막는 실험 (docs/handoff.md §4-4) ──

def features(B):
    """{날짜: 장 시작 전·초반에 알 수 있는 값}. vol5 직전 5일 평균 고저 폭(%), vol1 전날 고저 폭, gap 밤사이 간격, prev_ret 전날 등락,
    or30 첫 30분 고저 폭, dir30 첫 30분 등락(이 둘은 30분이 지나야 안다)."""
    names, out = list(B), {}
    rng = []
    for i, n in enumerate(names):
        bars = B[n]
        o = bars[0][0]
        f = {"or30": (max(b[1] for b in bars[:30]) - min(b[2] for b in bars[:30])) / o * 100, "dir30": (bars[29][3] / o - 1) * 100}
        if i:
            pb = B[names[i - 1]]
            f["gap"] = (o / pb[-1][3] - 1) * 100
            f["prev_ret"] = (pb[-1][3] / pb[0][0] - 1) * 100
            f["vol5"] = statistics.mean(rng[-5:])
            f["vol1"] = rng[-1]
        rng.append((max(b[1] for b in bars) - min(b[2] for b in bars)) / o * 100)
        out[n] = f
    return out


def pool_bars2(bars, u, g, step, mult, max_adds, order="hl", cut=0, start=0, stop_after_full=False, enter_ok=None, add_ok=None):
    """lab.pool_bars + 진입 조건(enter_ok(i, 값)), 시작 봉(start), 끝까지 탄 뒤 빠져나오면 그날 중단(stop_after_full), 손절(cut, 하면 그날 중단).
    반환: (손익 원, 왕복 수, 끝까지 탔는지, 손절 수, 한 번이라도 들어갔는지)"""
    G, STEP = g * u, step * u
    s = {"pnl": 0.0, "hold": False, "qty": 0.0, "cost": 0.0, "lq": 0.0, "adds": 0, "sell": 0.0, "add": 0.0, "stop": False, "in": False}
    cycles, full, cuts = 0, False, 0

    def enter(i, px):
        if s["stop"] or i < start or (enter_ok and not enter_ok(i, px)):
            return
        s.update(hold=True, qty=1.0, cost=px, lq=1.0, adds=0, sell=px + G, add=px - STEP)
        s["in"] = True
        s["pnl"] -= px * FEE

    for i, (o, h, l, c) in enumerate(bars):
        if not s["hold"]:
            enter(i, o + u)
        cur = o
        for x in ((h, l, c) if order == "hl" else (l, h, c)):
            if x > cur:
                while s["hold"] and x - u >= s["sell"]:
                    p = s["sell"]
                    s["pnl"] += s["qty"] * p - s["cost"] - s["qty"] * p * FEE
                    s["hold"] = False
                    cycles += 1
                    if stop_after_full and s["adds"] >= max_adds:
                        s["stop"] = True
                    if p + 2 * u <= x:
                        enter(i, p + 2 * u)
            elif x < cur:
                while s["hold"] and s["adds"] < max_adds and x + u <= s["add"] and (add_ok is None or add_ok(i)):
                    q, a = s["lq"] * mult, s["add"]
                    s["qty"] += q
                    s["cost"] += q * a
                    s["pnl"] -= q * a * FEE
                    s["lq"], s["adds"] = q, s["adds"] + 1
                    s["sell"] = s["cost"] / s["qty"] + G
                    s["add"] = a - STEP
                    if s["adds"] >= max_adds:
                        full = True
                if s["hold"] and cut and s["adds"] >= max_adds and x <= s["add"] + STEP - cut * u:
                    p = s["add"] + STEP - cut * u - u
                    s["pnl"] += s["qty"] * p - s["cost"] - s["qty"] * p * FEE
                    s["hold"], s["stop"] = False, True
                    cuts += 1
            cur = x
    if s["hold"]:
        p = bars[-1][3] - u
        s["pnl"] += s["qty"] * p - s["cost"] - s["qty"] * p * FEE
    return s["pnl"], cycles, full, cuts, s["in"]


def sim_pool3(day, up, g, step, mult, max_adds, cons=True, cut=0, start_sec=0, stop_after_full=False, blocked=None, block_adds=True):
    """틱 계산. lab.sim_pool2 + 시작 시각(start_sec) + 끝까지 탄 뒤 빠져나오면 그날 중단. 손절하면 그날 중단.
    blocked: rest_mask()의 쉬는 초 표시 — 그동안은 새로 시작하지 않고, block_adds면 물타기도 하지 않는다.
    반환: (손익 원, 왕복 수, 끝까지 탔는지, 손절 수)"""
    secs, lv, hi, lo, _ = day
    th = 1 if cons else 0
    pnl, cycles, holding, cuts, full, stopped = 0.0, 0, False, 0, False, False
    qty = cost = last_q = 0.0
    adds = sell_px = act = add_px = 0
    low = lv[0]
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if holding:
            if t >= act and p - th >= sell_px:
                pnl += (qty * sell_px - cost) * TICK - qty * sell_px * TICK * FEE
                holding, low = False, p
                cycles += 1
                if stop_after_full and adds >= max_adds:
                    stopped = True
            elif adds < max_adds and t >= act and p + th <= add_px and not (blocked and block_adds and blocked[t]):
                q = last_q * mult
                qty += q
                cost += q * add_px
                pnl -= q * add_px * TICK * FEE
                last_q, adds = q, adds + 1
                sell_px = math.ceil(cost / qty + g - 1e-9)
                act = t + 2 if cons else t
                add_px -= step
                if adds >= max_adds:
                    full = True
            elif cut and adds >= max_adds and t >= act and p <= add_px + step - cut:
                s = min(p - 1, lo[i]) if cons else p
                pnl += (qty * s - cost) * TICK - qty * s * TICK * FEE
                holding, low, stopped = False, p, True
                cuts += 1
        elif p - low >= up:
            if not stopped and t >= start_sec and not (blocked and blocked[t]):
                b = max(p + 1, hi[i]) if cons else p
                qty, cost, last_q, adds = 1.0, float(b), 1.0, 0
                pnl -= b * TICK * FEE
                sell_px, add_px = b + g, b - step
                act = t + 2 if cons else t
                holding = True
            low = p
        elif p < low:
            low = p
    if holding:
        last = lv[-1] - 1
        pnl += (qty * last - cost) * TICK - qty * last * TICK * FEE
    return pnl, cycles, full, cuts


def pool_carry(B, g, step, mult, max_adds, order="hl", fee=FEE):
    """장 끝에 팔지 않고 평균 단가 + g칸이 올 때까지 며칠이고 들고 가는 물타기(1분봉 근사).
    덩어리마다 손익%(원 손익 ÷ (최대 주식 수 × 시작한 날 시가))를 더한다. 마지막에 들고 있는 것은 평가손으로 따로 낸다."""
    units = pool_units(mult, max_adds)
    s = {"hold": False, "qty": 0.0, "cost": 0.0, "lq": 0.0, "adds": 0, "sell": 0.0, "add": 0.0, "fees": 0.0, "u": 0.0, "G": 0.0, "S": 0.0, "cap": 1.0}
    realized, pools, stuck, longest, run, worst, cur = 0.0, 0, 0, 0, 0, 0.0, None

    def enter(px, ud, day_open):
        s.update(hold=True, qty=1.0, cost=px, lq=1.0, adds=0, u=ud, G=g * ud, S=step * ud, cap=units * day_open, fees=px * fee)
        s["sell"], s["add"] = px + s["G"], px - s["S"]

    for n in B:
        bars = B[n]
        day_open = bars[0][0]
        ud = day_open / 11053.0
        full_at_open = s["hold"] and s["adds"] >= max_adds
        for o, h, l, c in bars:
            if not s["hold"]:
                enter(o + ud, ud, day_open)
                pools += 1
                cur = o
            for x in ((o, h, l, c) if order == "hl" else (o, l, h, c)):
                if x > cur:
                    while s["hold"] and x - s["u"] >= s["sell"]:
                        p = s["sell"]
                        realized += (s["qty"] * p - s["cost"] - s["fees"] - s["qty"] * p * fee) / s["cap"] * 100
                        s["hold"] = False
                        if p + 2 * ud <= x:
                            enter(p + 2 * ud, ud, day_open)
                            pools += 1
                elif x < cur:
                    while s["hold"] and s["adds"] < max_adds and x + s["u"] <= s["add"]:
                        q, a = s["lq"] * mult, s["add"]
                        s["qty"] += q
                        s["cost"] += q * a
                        s["fees"] += q * a * fee
                        s["lq"], s["adds"] = q, s["adds"] + 1
                        s["sell"], s["add"] = s["cost"] / s["qty"] + s["G"], a - s["S"]
                    if s["hold"]:
                        worst = min(worst, (s["qty"] * x - s["cost"] - s["fees"]) / s["cap"] * 100)
                cur = x
        if full_at_open and s["hold"] and s["adds"] >= max_adds:
            stuck += 1
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    open_pct = (s["qty"] * cur - s["cost"] - s["fees"]) / s["cap"] * 100 if s["hold"] else 0.0
    return {"realized": realized, "open": open_pct, "pools": pools, "stuck_days": stuck, "longest": longest, "worst": worst,
            "open_qty": s["qty"] if s["hold"] else 0.0, "open_avg": s["cost"] / s["qty"] if s["hold"] else 0.0, "last": cur}


# ── 사지 말아야 할 때 쉬기 (docs/handoff.md §4-7) ──

def load_bars_tv(path):
    """{날짜: [(그 1분이 시작하는 초, 시, 고, 저, 종, 거래량)]} (09:00 ~ 15:19). 키움 분봉의 시각은 그 1분의 시작이다(틱과 대조해 확인)."""
    raw = collections.OrderedDict()
    for r in csv.DictReader(open(path)):
        raw.setdefault(r["tm"][:8], []).append((r["tm"][8:12], int(r["o"]), int(r["h"]), int(r["l"]), int(r["c"]), int(r["v"])))
    days = collections.OrderedDict()
    for d, bars in raw.items():
        close = "1620" if any("1600" <= b[0] < "1700" for b in bars) else "1520"      # 1시간 늦게 닫는 날(수능일)
        keep = [(int(b[0][:2]) * 3600 + int(b[0][2:]) * 60,) + b[1:] for b in bars if "0900" <= b[0] < close]
        if keep:
            days[d] = keep
    return days


def rest_mask(tv, rules=("volfall", "trendfall", "lowbreak"), cool=30):
    """사지 말아야 할 때를 초 단위로 표시한다. 조건은 §4-6의 통계에서 온 것이고, 끝난 봉만 쓴다(조건은 그 1분이 끝난 뒤부터 효력).
      volfall   직전 5분 거래량이 그 앞 60분의 5분 평균의 2배 이상이고, 5분에 0.3% 이상 내림
      trendfall 30분에 0.5% 이상 내리고 거래량이 1.5배 이상
      lowbreak  종가가 직전 30분 저가 아래
      belowvwap 종가가 그날 평균가(VWAP) 아래 — 아래에 있는 동안만(cool과 무관)
    조건이 서면 그때부터 cool분 동안 쉰다. 반환: (쉬는 초 bytearray(86400), 조건이 선 초 리스트, 봉마다 '그 1분에 쉬는가' 리스트)"""
    mask, trig, n = bytearray(86400), [], len(tv)
    cv, cpv = [0.0], [0.0]
    for _, o, h, l, c, v in tv:
        cv.append(cv[-1] + v)
        cpv.append(cpv[-1] + v * (h + l + c) / 3.0)
    for i in range(n):
        t_end = tv[i][0] + 60
        c = tv[i][4]
        vr = None
        if i >= 19:
            j0 = max(0, i - 64)
            base = (cv[i - 4] - cv[j0]) / ((i - 4 - j0) / 5.0)
            vr = (cv[i + 1] - cv[i - 4]) / base if base > 0 else None
        hit = False
        if "volfall" in rules and vr is not None and vr >= 2 and c <= tv[i - 5][4] * 0.997:
            hit = True
        if "trendfall" in rules and i >= 30 and vr is not None and vr >= 1.5 and c <= tv[i - 30][4] * 0.995:
            hit = True
        if "lowbreak" in rules and i >= 10 and c < min(x[3] for x in tv[max(0, i - 30):i]):
            hit = True
        if hit:
            trig.append(t_end)
            for k in range(t_end, min(86400, t_end + cool * 60)):
                mask[k] = 1
        if "belowvwap" in rules and cv[i + 1] > 0 and c < cpv[i + 1] / cv[i + 1]:
            for k in range(t_end, min(86400, t_end + 60)):
                mask[k] = 1
    return mask, trig, [bool(mask[x[0]]) for x in tv]


# ── 틱띠기 + RSI 타점 물타기 탈출 (docs/handoff.md §4-8) ──

def rsi_events(tv, tf=1, n=14, th=30):
    """끝난 tf분봉 종가로 RSI(n)를 내고, 기준을 아래로 지난 순간("down")과 다시 위로 지난 순간("turn")을 [(효력이 생기는 초, 종류, RSI)]로 돌려준다."""
    closes = [(tv[i][0] + 60, tv[i][4]) for i in range(tf - 1, len(tv), tf)]
    out, au, ad, prev = [], 0.0, 0.0, None
    for k in range(1, len(closes)):
        d = closes[k][1] - closes[k - 1][1]
        u, dn = (d, 0.0) if d > 0 else (0.0, -d)
        if k <= n:
            au += u / n
            ad += dn / n
            if k < n:
                continue
        else:
            au, ad = (au * (n - 1) + u) / n, (ad * (n - 1) + dn) / n
        r = 100.0 if ad == 0 else 100 - 100 / (1 + au / ad)
        if prev is not None:
            if prev > th >= r:
                out.append((closes[k][0], "down", r))
            elif prev <= th < r:
                out.append((closes[k][0], "turn", r))
        prev = r
    return out


def sim_scalp_rescue(day, events, up, g, n_lots=100, mode="turn", k=2.0, g_exit=3, max_stage=2, min_under=20, min_lots=5,
                     max_units=1000, cons=True, blocked=None):
    """사용자가 말한 구조. 틱띠기는 signal_sim과 같다(신호에 1주 매수 → 산 값 + g칸 매도, 안 팔려도 신호마다 또 매수, 최대 n_lots).
    물린 것은 그대로 두다가 RSI 타점(events 중 mode와 같은 종류)이 오면: 그 순간 min_under칸 넘게 물린 것들을 한 덩어리로 묶고,
    그 수량의 k배를 시장가로 더 사서, 전체를 평균 단가 + g_exit칸에 한 번에 판다(탈출). 탈출 전까지 타점마다 최대 max_stage번 더 탄다.
    틱띠기는 그동안에도 계속한다. 들고 있는 전체가 max_units주를 넘지 않게 한다. 장 끝에 남은 것은 정리.
    반환: (손익 원, {buys, wins, rescues 물탄 횟수, escapes 탈출 횟수, left 장 끝에 남은 주식 수, peak 가장 많이 들고 있던 주식 수})"""
    secs, lv, hi, lo, _ = day
    th = 1 if cons else 0
    lots = {}                                   # 틱띠기: 매수 칸 → 매도 주문이 살아나는 초
    pq = pc = 0.0                               # 묶은 덩어리: 수량, 매수 금액(칸 × 수량)
    psell = pact = stage = 0
    pnl, buys, wins, rescues, escapes, peak = 0.0, 0, 0, 0, 0, 0.0
    low = lv[0]
    min_b = 0
    ev = [e for e in events if e[1] == mode]
    ei = 0
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if pq and t >= pact and p - th >= psell:                    # 탈출
            pnl += (pq * psell - pc) * TICK - pq * psell * TICK * FEE
            pq = pc = 0.0
            stage = 0
            escapes += 1
        if lots and p - th >= min_b + g:                             # 틱띠기 익절
            for b in [b for b, a in lots.items() if b + g <= p - th and a <= t]:
                del lots[b]
                pnl += g * TICK - (b + g) * TICK * FEE
                wins += 1
            min_b = min(lots) if lots else 0
        fire = False
        while ei < len(ev) and ev[ei][0] <= t:
            ei += 1
            fire = True
        if fire and stage < max_stage:                               # RSI 타점: 물린 것을 묶고 물을 탄다
            stuck = [b for b in lots if b - p >= min_under]
            if (len(stuck) >= min_lots or pq) and (stuck or pq):
                base_q = pq + len(stuck)
                held = pq + len(lots)
                m = min(k * base_q, max_units - held)
                if m > 0:
                    bp = max(p + 1, hi[i]) if cons else p
                    for b in stuck:
                        del lots[b]
                    pq, pc = base_q + m, pc + sum(stuck) + m * bp
                    pnl -= m * bp * TICK * FEE
                    psell = math.ceil(pc / pq + g_exit - 1e-9)
                    pact = t + 2 if cons else t
                    stage += 1
                    rescues += 1
                    min_b = min(lots) if lots else 0
        if p - low >= up:                                            # 틱띠기 매수
            if not (blocked and blocked[t]):
                b = max(p + 1, hi[i]) if cons else p
                if b not in lots and len(lots) < n_lots and pq + len(lots) < max_units:
                    lots[b] = t + 2 if cons else t
                    pnl -= b * TICK * FEE
                    buys += 1
                    min_b = min(lots)
            low = p
        elif p < low:
            low = p
        if pq + len(lots) > peak:
            peak = pq + len(lots)
    last = lv[-1] - 1
    pnl += sum((last - b) * TICK - last * TICK * FEE for b in lots)
    if pq:
        pnl += (pq * last - pc) * TICK - pq * last * TICK * FEE
    return pnl, {"buys": buys, "wins": wins, "rescues": rescues, "escapes": escapes, "left": pq + len(lots), "peak": peak}


# ── 물린 것을 어떻게 처리할까 (docs/handoff.md §4-9) ──

def _marks(lots):
    """(가장 낮은 매도 칸, 가장 비싸게 산 칸, 가장 오래된 매수 초, 목표를 안 낮춘 것 중 가장 비싸게 산 칸, 그중 가장 오래된 매수 초)"""
    if not lots:
        return 0, -10 ** 9, 10 ** 12, -10 ** 9, 10 ** 12
    plain = [(b, a[1]) for b, a in lots.items() if not a[3]]
    return (min(a[2] for a in lots.values()), max(lots), min(a[1] for a in lots.values()),
            max((b for b, _ in plain), default=-10 ** 9), min((x for _, x in plain), default=10 ** 12))


def sim_sig2(day, up, g, n_lots=100, cons=True, blocked=None, stop=0, maxage=0, cut_cool=0, be_under=0, be_age=0, be_g=0):
    """기본 규칙(틱띠기) + 물린 것 처리. 아무 옵션도 없으면 sim_sig와 같은 값이다.
      stop      산 값에서 stop칸 내려오면 시장가 손절
      maxage    산 지 maxage초가 지나도 안 팔리면 시장가 정리
      cut_cool  손절·정리를 한 뒤 cut_cool초 동안 새로 사지 않는다
      be_under / be_age / be_g  산 값에서 be_under칸 내려간 적이 있거나 산 지 be_age초가 지난 묶음은
                매도 주문을 산 값 + be_g칸으로 낮춘다(본전 탈출. 수수료까지 본전은 약 +4칸)
    반환: (손익 원, {buys, wins 원래 목표로 익절, be 낮춘 목표로 탈출, cuts 손절·정리, left})"""
    secs, lv, hi, lo, _ = day
    th = 1 if cons else 0
    lots = {}                   # 매수 칸 → [매도 주문이 살아나는 초, 산 초, 매도 칸, 목표를 낮췄는가]
    pnl, buys, wins, bes, cuts = 0.0, 0, 0, 0, 0
    low = lv[0]
    min_t, max_b, oldest, max_plain, old_plain = _marks(lots)
    no_buy = 0
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if lots:
            dirty = False
            if p - th >= min_t:
                for b in [b for b, a in lots.items() if a[2] <= p - th and a[0] <= t]:
                    a = lots.pop(b)
                    pnl += (a[2] - b) * TICK - a[2] * TICK * FEE
                    if a[3]:
                        bes += 1
                    else:
                        wins += 1
                dirty = True
            # 손절·시간 정리·본전 낮추기는 그럴 묶음이 있을 수 있을 때만 훑는다(가장 비싸게 산 것, 가장 오래된 것 기준)
            if lots and ((stop and max_b - p >= stop) or (maxage and t - oldest >= maxage)):
                out = [b for b, a in lots.items() if a[0] <= t and ((stop and b - p >= stop) or (maxage and t - a[1] >= maxage))]
                if out:
                    s = min(p - 1, lo[i]) if cons else p
                    for b in out:
                        del lots[b]
                        pnl += (s - b) * TICK - s * TICK * FEE
                    cuts += len(out)
                    if cut_cool:
                        no_buy = t + cut_cool
                    dirty = True
            if lots and ((be_under and max_plain - p >= be_under) or (be_age and t - old_plain >= be_age)):
                for b, a in lots.items():
                    if not a[3] and ((be_under and b - p >= be_under) or (be_age and t - a[1] >= be_age)):
                        a[2], a[3] = b + be_g, True
                        if cons:
                            a[0] = max(a[0], t + 2)
                dirty = True
            if dirty:
                min_t, max_b, oldest, max_plain, old_plain = _marks(lots)
        if p - low >= up:
            if t >= no_buy and not (blocked and blocked[t]):
                b = max(p + 1, hi[i]) if cons else p
                if b not in lots and len(lots) < n_lots:
                    lots[b] = [t + 2 if cons else t, t, b + g, False]
                    pnl -= b * TICK * FEE
                    buys += 1
                    min_t, max_b, oldest, max_plain, old_plain = _marks(lots)
            low = p
        elif p < low:
            low = p
    last = lv[-1] - 1
    pnl += sum((last - b) * TICK - last * TICK * FEE for b in lots)
    return pnl, {"buys": buys, "wins": wins, "be": bes, "cuts": cuts, "left": len(lots)}
