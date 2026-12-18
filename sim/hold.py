"""고른 날에 시가에 사서 종가까지 들고 가는 계산(틱띠기가 아니다). 날을 고르는 값(오를 확률)은 밖에서 준다.

  hold_day(rows, stop)  하루치 체결 [(HHMMSS, 가격, 수량)] → 손익 %(수수료 왕복 0.03% 뺌)
    · 산다: 그날 첫 체결가(시가 동시호가에 시장가로 참여했다고 본다). after를 주면 그만큼(분) 뒤의 체결가에 한 칸 불리하게
    · 판다: 시가보다 stop% 넘게 내려간 체결이 나오면 그 값보다 한 칸 아래에 바로 판다. 안 나오면 마지막 체결가보다 한 칸 아래.
  plan_day(rows, vol5, …)  같은 날을 장중에 운용한다: 평균가 아래로 내려가면 정리하고 평균가 위로 올라오면 다시 산다. 거래 목록을 같이 돌려준다(§4-17).
  plan_bars(g, o, c, vol5, …)  같은 운용을 1분봉으로 계산한다(틱이 없는 종목에 쓴다. web/build.py).
  일봉으로 어림할 때(daily_pct): 저가가 손절선 아래면 −stop − 0.15%, 아니면 종가 ÷ 시가.
"""
import math

TICK, FEE2 = 5, 0.03


def hold_day(rows, stop=0.0, tick=TICK, after=0):
    """after: 장이 열리고 그만큼(분) 지난 뒤의 첫 체결가에 한 칸 불리하게 산다(0이면 시가). 손절선은 시가 기준."""
    o = rows[0][1]
    line = o * (1 - stop / 100.0) if stop else 0
    buy, t0 = (o, 0) if not after else (None, None)
    if after:
        first = rows[0][0] // 10000 * 3600 + rows[0][0] // 100 % 100 * 60 + rows[0][0] % 100
        first -= first % 60                                           # 장이 열린 분의 0초
        for k, (t, p, _) in enumerate(rows):
            if t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100 >= first + after * 60:
                buy, t0 = p + tick, k
                break
        if buy is None:
            return 0.0, "none"
    for _, p, _ in rows[t0:]:
        if stop and p <= line:
            return (min(p, line) - tick) / buy * 100 - 100 - FEE2, "stop"
    return (rows[-1][1] - tick) / buy * 100 - 100 - FEE2, "close"


def _sec(t):
    return t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100


def plan_day(rows, vol5=0.0, after=0, stop_k=0.0, vexit=None, reent=0, tick=TICK):
    """고른 날의 장중 운용(§4-17). 하루치 체결 → (손익 %, 거래 목록). 손익은 넣은 돈 대비, 거래마다 수수료 왕복 0.03%를 뺀다.

    after   : 장이 열리고 그만큼(초) 뒤의 체결가에 한 칸 불리하게 산다. 0이면 시가(동시호가)에 산다.
    stop_k  : 손절선 = 시가 × (1 − stop_k × vol5%). vol5는 직전 5일 평균 하루 폭(%). 체결가가 닿으면 한 칸 아래에 바로 판다.
    vexit   : (분, x) — 장 시작 뒤 그 분부터, 1분봉 종가가 그날 평균가(거래량 가중)보다 x% 넘게 아래면 다음 체결에 한 칸 불리하게 판다.
    reent   : 팔고 난 뒤 1분봉 종가가 평균가 위(그리고 손절선 위)로 올라오면 다시 사는 횟수. 장 끝 40분 전부터는 다시 사지 않는다.
    남은 것은 마지막 체결가(종가 동시호가)보다 한 칸 아래에 판다.
    거래 목록: [{"buy_t", "buy", "sell_t", "sell", "pct", "why"}] — why: 손절 / 평균가 / 종가
    """
    o = rows[0][1]
    first = _sec(rows[0][0])
    first -= first % 60                                           # 장이 열린 분의 0초
    line = o * (1 - stop_k * vol5 / 100.0) if stop_k and vol5 else 0
    no_buy_after = _sec(rows[-1][0]) - 40 * 60
    trades, pos, pend, re, started = [], None, None, 0, False
    cv = cpv = 0.0
    cur, last_p = 0, o

    def sell(t, price, why):
        trades.append({"buy_t": pos[0], "buy": pos[1], "sell_t": t, "sell": price, "pct": price / pos[1] * 100 - 100 - FEE2, "why": why})

    for k, (t, p, v) in enumerate(rows):
        s = _sec(t)
        m = (s - first) // 60
        if m != cur:                                              # 1분봉이 끝났다: 그 종가(last_p)와 평균가를 본다
            vw = cpv / cv if cv else last_p
            if pos is not None:
                if vexit and cur >= vexit[0] and last_p < vw * (1 - vexit[1] / 100.0):
                    pend = "sell"
            elif started and re < reent and s < no_buy_after and last_p > vw and last_p > line:
                pend = "buy"
            cur = m
        if k == len(rows) - 1:
            break
        if not started:
            if s >= _sec(rows[0][0]) + after:
                pos, started = (t, o if not after else p + tick), True
        elif pend == "sell" and pos is not None:
            sell(t, p - tick, "평균가")
            pos = None
        elif pend == "buy" and pos is None:
            pos, re = (t, p + tick), re + 1
        pend = None
        if pos is not None and line and p <= line:
            sell(t, min(p, line) - tick, "손절")
            pos = None
        cv += abs(v)
        cpv += p * abs(v)
        last_p = p
    if pos is not None:
        sell(rows[-1][0], rows[-1][1] - tick, "종가")
    return sum(x["pct"] for x in trades), trades


def plan_bars(g, o, c, vol5=0.0, stop_k=0.0, vexit=None, reent=0, tick=TICK):
    """plan_day와 같은 규칙을 1분봉으로 계산한다(틱이 없는 종목 · 날에 쓴다). g: ride.grid()의 (시, 고, 저, 종, 량, 평균가), o · c: 그날 시가 · 종가(동시호가).
    장중 체결은 다음 1분봉 시가에 한 칸 불리하게. → (손익 %, [{"k_in", "buy", "k_out", "sell", "pct", "why"}]) — k는 장 시작 뒤 분."""
    O, H, Lo, C, V, vw = g
    nb = len(C)
    line = o * (1 - stop_k * vol5 / 100.0) if stop_k and vol5 else 0
    legs, pos, bp, k_in, re, pend = [], True, o, 0, 0, None

    def sell(k, price, why):
        legs.append({"k_in": k_in, "buy": bp, "k_out": k, "sell": price, "pct": price / bp * 100 - 100 - FEE2, "why": why})

    for k in range(nb):
        if pend == "sell":
            sell(k, O[k] - tick, "평균가")
            pos = False
        elif pend == "buy":
            bp, pos, k_in, re = O[k] + tick, True, k, re + 1
        pend = None
        if pos:
            if line and Lo[k] <= line:
                sell(k, min(line, O[k]) - tick, "손절")
                pos = False
                continue
            if vexit and k >= vexit[0] and k < nb - 1 and C[k] < vw[k] * (1 - vexit[1] / 100.0):
                pend = "sell"
        elif re < reent and k < nb - 30 and C[k] > vw[k] and C[k] > line:
            pend = "buy"
    if pos:
        sell(nb, c, "종가")
    return sum(x["pct"] for x in legs), legs


def daily_pct(o, low, c, stop=0.0):
    if stop and (low / o - 1) * 100 <= -stop:
        return -stop - 0.15
    return math.log(c / o) * 100 - FEE2
