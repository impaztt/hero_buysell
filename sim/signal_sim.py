"""오르는 신호에 사서 몇 칸 위에 파는 매매 시뮬레이터(실제 체결 단위).

전략
  체결가가 직전 저점에서 up칸 이상 올라오면 한 묶음 매수(시장가), 사자마자 산 값 + g칸에 매도 주문.
  앞서 산 묶음이 안 팔렸어도 신호가 다시 나오면 또 산다(최대 n_lots묶음, 같은 값에는 한 묶음만).
  신호가 한 번 나오면 기준 저점을 그 자리로 옮긴다. 그래서 계속 오르면 up칸마다 다시 산다.
  stop을 주면 산 값에서 stop칸 내려왔을 때 손절한다(기본은 손절 없음).

자료
  실제 체결 열을 그대로 쓴다(prepare). 체결가는 매수호가와 매도호가 사이를 오가고 그 간격이 여러 칸일 때가 많아서,
  체결과 체결 사이의 값에서는 거래가 없었다. grid_sim처럼 한 칸씩 이어 붙인 경로를 쓰면 없던 값에 산 것으로 계산된다.
  호가 자체는 자료에 없다. 그래서 시장가 매수가 얼마에 체결될지는 아래 두 가정 사이에 있다.

체결 가정(fill)
  through  보수적(기본값). 주문이 들어가는 데 1초가 걸린다고 본다.
           매수: 신호가 난 뒤 다음 초가 끝날 때까지 찍힌 체결가 중 가장 높은 값(적어도 신호 값 + 1칸)에 산다.
           매도: 매수 2초 뒤부터 주문이 살아 있고, 주문가보다 높은 값에 체결이 찍혀야 팔린 것으로 본다.
                 (내 주문보다 비싼 값에 남이 샀다면 내 주문은 먼저 팔렸다 — 대기 순번과 무관하다.)
           손절: 닿은 뒤 다음 초가 끝날 때까지 찍힌 체결가 중 가장 낮은 값(많아야 닿은 값 − 1칸)에 판다.
  touch    낙관적(상한선). 지연 없이 신호가 난 값에 사고, 주문가에 닿으면 팔린다. 손절도 닿은 값에 판다.

장 끝 처리(eod)
  liq    남은 묶음을 마지막 체결가 한 칸 아래에 모두 판다(당일 정리).
  carry  팔지 않고 다음 날로 넘긴다. 하루 손익 = 실현 손익 + 평가 손익 변화.

수수료는 매수·매도 각각 fee(기본 0.015%). 국내 ETF는 거래세가 없다.
"""
import statistics as st

from .grid_sim import FEE, TICK


def prepare(rows, tick=TICK):
    """[(HHMMSS, 가격 원, 수량)] → 하루치 (초 열, 칸 열, 그 뒤 1초 최고 칸 열, 그 뒤 1초 최저 칸 열, 뺀 건수).

    호가 단위에 맞지 않는 값(중간가 체결)은 뺀다. 같은 초에 같은 값이 이어지는 체결은 하나로 본다.
    '그 뒤 1초' = 그 체결 다음부터 다음 초가 끝날 때까지. 그 사이 체결이 없으면 자기 값.
    """
    secs, lv, bad = [], [], 0
    for t, p, _ in rows:
        if p % tick:
            bad += 1
            continue
        s = t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100
        if secs and secs[-1] == s and lv[-1] == p // tick:
            continue
        secs.append(s)
        lv.append(p // tick)
    sec_hi, sec_lo = {}, {}
    for s, x in zip(secs, lv):
        sec_hi[s] = max(sec_hi.get(s, x), x)
        sec_lo[s] = min(sec_lo.get(s, x), x)
    n = len(lv)
    hi, lo = lv[:], lv[:]
    cur, run_hi, run_lo = None, None, None          # 같은 초 안에서 i 뒤에 찍힌 체결의 최고·최저
    for i in range(n - 1, -1, -1):
        s = secs[i]
        if s != cur:
            cur, run_hi, run_lo = s, None, None
        h = [x for x in (run_hi, sec_hi.get(s + 1)) if x is not None]
        low = [x for x in (run_lo, sec_lo.get(s + 1)) if x is not None]
        if h:
            hi[i], lo[i] = max(h), min(low)
        run_hi = lv[i] if run_hi is None else max(run_hi, lv[i])
        run_lo = lv[i] if run_lo is None else min(run_lo, lv[i])
    return secs, lv, hi, lo, bad


def run(days, up, g, n_lots=100, stop=0, fill="through", eod="liq", tick=TICK, fee=FEE, log=None):
    """days: 날짜순 리스트, 각각 prepare() 결과.

    반환: (날짜별 결과 리스트, 투입 한도 원)
      날짜별 결과 = (손익 원, 매수 수, 익절 수, 손절 수, 그날 최대 보유 묶음 수, 장 끝 보유 묶음 수)
      손익은 '한 묶음 = 1주' 기준이다. 투입 한도 = n_lots묶음을 다 샀을 때의 금액(첫날 첫 값 기준).
    log에 리스트를 주면 묶음마다 (산 날 번호, 산 초, 산 칸, 끝난 날 번호, 끝난 초, 판 칸, 끝난 이유)를 담는다.
      끝난 이유: win 익절, stop 손절, eod 장 끝 정리, open 마지막 날까지 보유(넘겨 보유일 때, 판 칸 = 마지막 체결가).
    """
    if up < 1 or g < 1:
        raise ValueError("up과 g는 1 이상")
    if fill not in ("through", "touch") or eod not in ("liq", "carry"):
        raise ValueError("fill은 through/touch, eod는 liq/carry")
    cons = fill == "through"
    th = 1 if cons else 0
    lots = {}                       # 매수 칸 → 매도 주문이 살아나는 초
    born = {}                       # 매수 칸 → (산 날 번호, 산 초)
    res = []
    first = days[0][1][0]
    cap = n_lots * first * tick
    prev_last = first
    for di, (secs, lv, hi, lo, _) in enumerate(days):
        pnl = 0.0
        buys = wins = stops = 0
        lots = {} if eod == "liq" else dict.fromkeys(lots, 0)     # 넘겨받은 묶음의 매도 주문은 장 시작부터 살아 있다
        if eod == "liq":
            born = {}
        mx = len(lots)
        # 넘겨받은 묶음의 전날 종가 기준 평가 손익. 밤사이 간격(갭) 손익은 오늘 손익에 들어간다.
        start_val = sum((prev_last - b) * tick for b in lots)
        min_b = min(lots) if lots else 0
        max_b = max(lots) if lots else 0
        low = lv[0]
        for i in range(1, len(lv)):
            p, t = lv[i], secs[i]
            if lots:
                if p - th >= min_b + g:             # 매도 주문 확인
                    for b in [b for b, a in lots.items() if b + g <= p - th and a <= t]:
                        del lots[b]
                        pnl += g * tick - (b + g) * tick * fee
                        wins += 1
                        if log is not None:
                            log.append(born[b] + (b, di, t, b + g, "win"))
                    min_b, max_b = (min(lots), max(lots)) if lots else (0, 0)
                if stop and lots and max_b - p >= stop:     # 손절
                    for b in [b for b, a in lots.items() if b - p >= stop and a <= t]:
                        s = min(p - 1, lo[i]) if cons else p
                        del lots[b]
                        pnl += (s - b) * tick - s * tick * fee
                        stops += 1
                        if log is not None:
                            log.append(born[b] + (b, di, t, s, "stop"))
                    min_b, max_b = (min(lots), max(lots)) if lots else (0, 0)
            if p - low >= up:                       # 매수 신호
                b = max(p + 1, hi[i]) if cons else p
                if b not in lots and len(lots) < n_lots:
                    lots[b] = t + 2 if cons else t
                    born[b] = (di, t)
                    pnl -= b * tick * fee
                    buys += 1
                    min_b, max_b = (min(lots), max(lots))
                    mx = max(mx, len(lots))
                low = p
            elif p < low:
                low = p
        last = lv[-1]
        held = len(lots)
        if eod == "liq":            # 남은 묶음을 마지막 체결가 한 칸 아래에 판다
            pnl += sum((last - 1 - b) * tick - (last - 1) * tick * fee for b in lots)
            if log is not None:
                log.extend(born[b] + (b, di, secs[-1], last - 1, "eod") for b in lots)
        else:                       # 넘겨 보유: 마지막 체결가로 평가만
            pnl += sum((last - b) * tick for b in lots) - start_val
        res.append((pnl, buys, wins, stops, mx, held))
        prev_last = last
    if log is not None and eod == "carry":
        log.extend(born[b] + (b, len(days) - 1, days[-1][0][-1], prev_last, "open") for b in lots)
    return res, cap


def summarize(res, cap):
    """run() 결과 요약. 손익은 모두 투입 한도 대비 %."""
    p = [r[0] / cap * 100 for r in res]
    buys = sum(r[1] for r in res)
    return {
        "total": sum(p),                        # 기간 합
        "avg": st.mean(p),                      # 하루 평균
        "win_days": sum(x > 0 for x in p),      # 이익 난 날 수
        "days": len(p),
        "worst": min(p),                        # 최악의 날
        "ex_worst": sum(p) - min(p),            # 최악의 날을 뺀 합
        "pnl_won": sum(r[0] for r in res),      # 기간 손익(원, 한 묶음 = 1주)
        "buys": buys / len(res),                # 하루 평균 매수 수
        "win_rate": sum(r[2] for r in res) / buys * 100 if buys else 0.0,   # 산 묶음 중 익절로 끝난 비율
        "stops": sum(r[3] for r in res),
        "max_lots": max(r[4] for r in res),     # 최대 보유 묶음 수
        "end_lots": res[-1][5],                 # 마지막 날 장 끝 보유 묶음 수
    }
