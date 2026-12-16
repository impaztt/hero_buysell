"""호가 격자 매매 시뮬레이터(틱 단위).

전략
  g칸 내려올 때마다 한 묶음 매수(깊어질수록 mult배), 각 묶음은 산 값 + t칸에 매도. 손절 없음. 최대 n_lots묶음.
  장 시작에 한 묶음을 사고 시작한다. 매수 격자는 첫날 첫 체결가를 기준으로 g칸 간격.

가격 표현
  모든 가격은 '칸 번호'(원 ÷ 호가 단위)인 정수다. 경로(path)는 한 칸씩만 움직이는 정수 리스트다.
  실제 체결가 열은 unit_path()로 한 칸씩 이은 경로로 바꿔서 넣는다.

체결 가정(fill)
  through  내 주문가를 한 칸 더 지나가야 체결. 실제 체결가에 적용하면 '내 값보다 불리한 값에 남이 체결됐다'는 뜻이라
           대기 순번과 무관하게 내 주문도 체결됐다고 볼 수 있다(보수적, 기본값).
  touch    내 주문가에 닿기만 하면 체결. 대기 순번을 무시하므로 낙관적이다(상한선).

장 끝 처리(eod)
  liq    남은 묶음을 종가 한 칸 아래에 모두 판다(당일 정리).
  carry  팔지 않고 다음 날로 넘긴다. 하루 손익 = 실현 손익 + 평가 손익 변화.

수수료
  매수·매도 각각 fee(기본 0.015%). 국내 ETF는 거래세가 없다. 주식에 쓰려면 매도 쪽 세금을 따로 넣어야 한다.
"""
import statistics as st

TICK = 5          # 호가 단위(원). 국내 ETF는 2,000원 이상에서 5원
FEE = 0.00015     # 한쪽 수수료율


def unit_path(levels):
    """칸 번호 열 → 한 칸씩 움직이는 경로. 건너뛴 칸은 지나간 것으로 채우고, 같은 값의 반복은 버린다."""
    it = iter(levels)
    try:
        path = [next(it)]
    except StopIteration:
        return []
    for p in it:
        s = 1 if p > path[-1] else -1
        while path[-1] != p:
            path.append(path[-1] + s)
    return path


def run(paths, g, t=None, n_lots=100, mult=1.0, fill="through", eod="liq", tick=TICK, fee=FEE):
    """paths: 날짜순 경로 리스트(각각 unit_path 결과).

    반환: (날짜별 결과 리스트, 투입 한도 원)
      날짜별 결과 = (손익 원, 왕복 수, 그날 최대 보유 묶음 수, 장 끝 보유 묶음 수)
      손익은 '첫 묶음 = 1주' 기준이다. 투입 한도 = 모든 묶음을 다 샀을 때의 금액(첫날 첫 값 기준).
    """
    if t is None:
        t = g
    if fill not in ("through", "touch") or eod not in ("liq", "carry"):
        raise ValueError("fill은 through/touch, eod는 liq/carry")
    th = 0 if fill == "touch" else 1
    lots = {}                       # 매수한 칸 → 수량
    res = []
    a0 = paths[0][0]
    cap = sum(mult ** k for k in range(n_lots)) * a0 * tick
    prev_last = a0
    for path in paths:
        pnl = 0.0
        rt = 0
        if eod == "liq":
            lots = {}
        mx = len(lots)
        # 넘겨받은 묶음의 전날 종가 기준 평가 손익. 전날 종가 → 오늘 시가의 간격(갭) 손익은 오늘 손익에 들어간다.
        start_val = sum(q * (prev_last - b) * tick for b, q in lots.items()) if lots else 0.0
        prev = path[0]
        if not lots:                # 장 시작: 한 묶음 사고 시작
            lots[prev] = 1.0
            pnl -= prev * tick * fee
            mx = 1
        for p in path[1:]:
            if p < prev:            # 하락: 매수 주문 확인
                b = p + th
                if (b - a0) % g == 0 and b not in lots and len(lots) < n_lots:
                    q = mult ** len(lots)
                    lots[b] = q
                    pnl -= q * b * tick * fee
                    mx = max(mx, len(lots))
            elif p > prev:          # 상승: 매도 주문 확인
                s = p - th
                b = s - t
                if b in lots:
                    q = lots.pop(b)
                    pnl += q * (t * tick - s * tick * fee)
                    rt += 1
            prev = p
        last = path[-1]
        held = len(lots)
        if eod == "liq":            # 남은 묶음을 종가 한 칸 아래(매수호가)에 판다
            for b, q in lots.items():
                pnl += q * ((last - 1 - b) * tick - (last - 1) * tick * fee)
        else:                       # 넘겨 보유: 종가로 평가만
            pnl += sum(q * (last - b) * tick for b, q in lots.items()) - start_val
        res.append((pnl, rt, mx, held))
        prev_last = last
    return res, cap


def summarize(res, cap):
    """run() 결과 요약. 손익은 모두 투입 한도 대비 %."""
    p = [r[0] / cap * 100 for r in res]
    return {
        "total": sum(p),                        # 기간 합
        "avg": st.mean(p),                      # 하루 평균
        "win_days": sum(x > 0 for x in p),      # 이익 난 날 수
        "days": len(p),
        "worst": min(p),                        # 최악의 날
        "best": max(p),
        "ex_worst": sum(p) - min(p),            # 최악의 날을 뺀 합
        "round_trips": st.mean(r[1] for r in res),   # 하루 평균 왕복 수
        "max_lots": max(r[2] for r in res),     # 최대 보유 묶음 수
        "end_lots": res[-1][3],                 # 마지막 날 장 끝 보유 묶음 수
    }


def round_trip_net(price, g, tick=TICK, fee=FEE):
    """왕복 한 번의 순이익(원/주): g칸 차익 − 매수·매도 수수료."""
    return g * tick - (2 * price + g * tick) * fee
