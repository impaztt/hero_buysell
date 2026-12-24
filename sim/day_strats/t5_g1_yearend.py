"""팀 5 · g1 후보 1 — 연말 창(코스닥): 12월 마지막 거래일의 이틀 앞(배당 · 대주주 판정에 들어가는 마지막 매수일) 종가에 사서, 다음 해 둘째 거래일 종가에 판다. 1년에 한 번, 네 거래일. 주문 없음.

까닭: 한국은 12월 말 주주 명부로 배당과 대주주 양도세를 정한다. 그 앞 며칠은 개인 큰손이 많은 코스닥에서 파는 돈이 몰리고(찾은 기간 앞 5일 평균 −3.7%), 판정이 끝나면 되산다. 나라 밖(닛케이 · S&P500 · 항셍)에는 같은 창이 없거나 약했다.
찾은 값(코스닥 지수 1997 ~ 2011년 15번, 비용 앞): 평균 +4.08%, t 7.7, 15번 모두 플러스. 사는 날 −3 ~ 0일 × 파는 날 1 ~ 5일째 16칸 모두 플러스.
날은 미리 안다: 12월 31일(토 · 일이면 그 앞 평일)은 거래소가 쉬고, 폐장일은 그 앞 평일이다. 자료에 다음 해가 있으면 자료의 달력으로, 없으면 이 규칙으로 센다.

  python3 -m sim.day_strats.t5_g1_yearend            # 찾은 기간(지수 ~2012)
  T5_ROLE=verify python3 -m sim.day_strats.t5_g1_yearend   # 검증자: 전부
daily(code, frac, vt, a, b, cost, source, lo, hi) → {날: 계좌 손익 %}. extra(kind) → t5lib.add에 넣을 값
"""
import datetime as dt

from sim import t5lib as T
from sim.day_strats import t5_g1_lib as G


def rule_days(y):
    """자료에 아직 없는 해: 12월의 거래일(평일 − 25일 − 마지막 평일(연말 휴장)), 1월의 거래일(평일 − 1일). 임시 휴장은 모르므로 거래소 공지로 확인한다."""
    dec = [d for d in (dt.date(y, 12, k) for k in range(15, 32)) if d.weekday() < 5][:-1]
    jan = [dt.date(y + 1, 1, k) for k in range(2, 15)]
    f = lambda L: [d.strftime("%Y%m%d") for d in L if d.weekday() < 5 and (d.month, d.day) != (12, 25)]
    return f(dec), f(jan)


def windows(days, a=-2, b=2):
    """[(산 날, [들고 있는 날 …, 판 날])]. 산 날의 종가에 사서 마지막 날 종가에 판다."""
    o, s = [], set(days)
    for y in range(int(days[0][:4]), int(days[-1][:4]) + 1):
        dec = [d for d in days if d[:6] == "%d12" % y]
        jan = [d for d in days if d[:6] == "%d01" % (y + 1)]
        if not jan:
            dec, jan = rule_days(y)
        elif len(jan) < b:
            jan = jan + [d for d in rule_days(y)[1] if d > jan[-1]]
        if len(dec) < 4 - a:
            continue
        L = dec + jan
        k = len(dec) - 1
        o.append((L[k + a], L[k + a + 1:k + b + 1]))
    return o


def trades(code="233740", a=-2, b=2, cost=1, source=None):
    """[(산 날, 판 날, vw, 한 번 손익 %(그 종목에 넣은 돈 기준), [(날, 하루 손익 %)])] — 끝까지 자료가 있는 것만"""
    L, k, px = G.bars(code, source)
    pos, vw, o = {r[0]: i for i, r in enumerate(L)}, G.vws(L), []
    for d0, hold in windows([r[0] for r in L], a, b):
        if d0 not in pos or any(d not in pos for d in hold):
            continue
        i, seq = pos[d0], []
        for n, d in enumerate(hold):
            j = pos[d]
            seq.append((d, G.seg(L[j - 1][4], L[j][4], k, px, n == 0, 1 if n == len(hold) - 1 else 0, cost)))
        e = 1.0
        for _, r in seq:
            e *= 1 + r / 100
        o.append((d0, hold[-1], vw[i], (e - 1) * 100, seq))
    return o


def daily(code="233740", frac=0.5, vt=True, a=-2, b=2, cost=1, source=None, lo="00000000", hi="99999999"):
    o = {}
    for d0, _, v, _, seq in trades(code, a, b, cost, source):
        w = frac * (v if vt else 1.0)
        for d, r in seq:
            if lo <= d <= hi:
                o[d] = w * r
    return o


def extra(kind="gen", frac=0.5, **kw):
    """일반(gen*): 233740을 frac × vw. 퇴직연금(pen*): 229200을 0.7 × frac × vw"""
    pen = kind.startswith("pen")
    code = "229200" if pen else "233740"
    f = frac * (0.7 if pen else 1.0)
    D = {}
    for d0, _, v, _, seq in trades(code, source="etf", **kw):
        for d, r in seq:
            D[d] = (f * v * r, f * v)
    return G.extra(kind, D)


if __name__ == "__main__":
    for code in ("233740", "229200"):
        L = trades(code)
        T.score([(x[0], x[3]) for x in L], "연말 창 " + code)
        print("   ", " ".join("%s %+.2f" % (x[0], x[3]) for x in L))
    d, j = rule_days(2026)
    print("다음 창: %s 종가에 사서 %s 종가에 판다" % (d[-3], j[1]))
