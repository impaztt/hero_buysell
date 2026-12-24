"""팀 5 · g1(달력) 후보 둘이 같이 쓰는 자료 읽기 · 비용 · 더하기. 주문 없음.

이 역할의 잠금: 찾기는 지수 2012-12-31까지. T5_ROLE=verify가 아니면 지수 자료를 2012년에서 자르고 daily()의 기본 자료도 지수다.
source  'etf'   국내 ETF 일봉(t5lib.etfday, T5_ROLE=verify의 기본) — 229200은 2015-10, 233740은 2015-12부터
        'index' 지수 × lev 대용(코스닥 1996-07 ~, 코스피 1990 ~). 233740 = 코스닥 × 2, 229200 = 코스닥 × 1, 122630 = 코스피 × 2, 069500 = 코스피 × 1. 상장 앞의 해(2013 ~ 2015)를 볼 때 쓴다
비용    장 끝 매수 = 종가 + 반 칸 + 0.05%, 장 끝 매도 = 종가 − 반 칸 − 0.05%, 다음 날 시가 단일가 매도 = 시가 그대로, 수수료 각 0.015%. cost=2면 모두 두 배(t5lib와 같다). 지수 대용은 ETF 가격이 없어 1배 0.17% · 0.10%, 2배 0.21% · 0.13%(한 번 사고파는 값: 장 끝 → 장 끝 · 장 끝 → 시가)로 뺀다
크기    w = frac × vw. vw = min(1, 앞 2년 하루 폭 가운데 값 ÷ 직전 5일 하루 폭)(지금 규칙과 같은 출렁임 맞춤, 그날 아침에 아는 값)
"""
import csv
import datetime as dt
import os
import statistics as st

from sim import t5lib as T

LOCK = "99999999" if T.ROLE == "verify" else "20121231"
PROXY = {"233740": ("KOSDAQ", 2), "229200": ("KOSDAQ", 1), "122630": ("KOSPI", 2), "069500": ("KOSPI", 1)}
P = lambda s: dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))


def bars(code, source=None):
    """[(날, 시, 고, 저, 종)], 배수, 지수 대용인가"""
    source = source or ("etf" if T.ROLE == "verify" else "index")
    if source == "etf":
        return [r[:5] for r in T.etfday(code)], 1, False
    n, k = PROXY[code]
    with open(os.path.join(T.DATA, "long", n + ".csv"), encoding="utf-8") as f:
        L = [(r["date"], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f)]
    return [r for r in L if ("19970101" if n == "KOSDAQ" else "19900101") <= r[0] <= LOCK], k, True


def vws(L):
    """날마다의 출렁임 비율(그날 앞의 값만)."""
    v5 = [None] * len(L)
    for i in range(5, len(L)):
        v5[i] = st.mean((L[q][2] - L[q][3]) / L[q][1] for q in range(i - 5, i))
    ref, out = {}, []
    for i, r in enumerate(L):
        y = r[0][:4]
        if y not in ref:
            v = [x for x, q in zip(v5, L) if x and str(int(y) - 2) <= q[0][:4] < y]
            ref[y] = st.median(v) if len(v) >= 60 else None
        out.append(1.0 if not ref[y] or not v5[i] else min(1.0, ref[y] / v5[i]))
    return out


def seg(b, s, k, proxy, buy_close, sell_close, cost):
    """값 b에 사서 s에 팔 때의 손익 %(수수료 · 불리한 값 포함). buy_close/sell_close: 그 쪽이 장 끝 매매인가(아니면 이어 드는 중이라 비용 없음)."""
    if proxy:
        c = (0.07 if k == 1 else 0.115) * (buy_close + (sell_close == 1)) + 0.015 * (buy_close + (sell_close > 0))
        return (s / b - 1) * 100 * k - c * cost
    B = b + cost * (T.buy_close(b) - b) if buy_close else b
    S = s - cost * (s - T.sell_close(s)) if sell_close == 1 else s
    return (S / B - 1) * 100 - 0.015 * cost * (buy_close + (sell_close > 0))


def extra(kind, D, cap=None):
    """t5lib.add에 넣을 '더한 몫': 그날 낮 층이 이미 산 돈과 겹쳐 한도(일반 1.0 · 퇴직연금 0.7)를 넘으면 낮 층을 그만큼 줄였다고 본다.
    D: {날: (손익 %, 그날 낮에 이미 들고 있던 비율)}. 밤만 드는 것은 비율 0."""
    pen = kind.startswith("pen")
    cap = cap or (0.7 if pen else 1.0)
    L, _, _ = bars("229200" if pen else "233740", "etf")
    vw = {r[0]: v for r, v in zip(L, vws(L))}
    day = T.base("gen_day")            # 낮 층이 산 날을 알려고만 쓴다(0이 아닌 날)
    B, o = T.base(kind), {}
    for d, (r, w) in D.items():
        if d not in B:
            continue
        x = r
        if w and day.get(d):
            q = vw.get(d, 1.0) * (0.7 if pen else 1.0)
            over = max(0.0, q + w - cap)
            x -= B[d] * over / q
        o[d] = x
    return o
