#!/usr/bin/env python3
"""지수 1분봉 RSI로 나눠 사고 나눠 파는 매매(사용자의 아이디어, docs/handoff.md §4-15). 1분봉으로 계산한다.

  python -m sim.rsi_split                    KODEX 레버리지를 코스피 지수 RSI로(여러 설정의 표)
  python -m sim.rsi_split --code 233740      코스닥150레버리지를 코스닥 지수 RSI로

규칙
  신호: 지수 1분봉 종가의 RSI(14, 와일더). 차트에서 보는 것처럼 전날에서 이어서 계산한다(per_day=True면 날마다 새로).
  매수: RSI가 단계(예 30 · 25 · 20 · 15) 아래로 내려갈 때마다 그 단계의 단위(예 1 · 2 · 3 · 4)를 산다. 낮을수록 많이.
        한 단계는 한 번의 눌림에서 한 번만 쓴다. RSI가 rearm(기본 50) 위로 올라오면 단계를 다시 쓸 수 있다. 들 수 있는 최대는 max_units.
  매도(세 가지 중 하나)
    rsi    RSI가 50 · 60 · 70 위로 올라올 때 1/3씩(처음 팔 때 들고 있던 수 기준)
    price  평균 산 값보다 a% · 2a% · 4a% 위에 지정가를 걸어 1/3씩
    mix    절반은 RSI 50 이상이거나 평균 + a%에서, 나머지는 RSI 65 이상이거나 평균 + 3a%에서
  손실 한도: 그날 손익(평가손 포함)이 −stop%(들 수 있는 최대 금액 대비) 아래면 전부 팔고 그날 그만. 0이면 없음.
  장 끝: 남은 것은 마지막 1분봉 종가에 판다.
체결: 신호가 선 다음 1분봉의 시가에 시장가(한 칸 불리하게). 지정가 매도는 그 값이 봉의 고가 아래면 그 값에. 수수료 매수·매도 각 0.015%.
손익은 들 수 있는 최대 금액(max_units × 그날 시가) 대비 %.
"""
import argparse
import collections
import csv
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TICK, FEE = 5, 0.00015
SLIP = 1                      # 시장가로 사고팔 때 불리하게 보는 칸 수
INDEX = {"122630": "001", "233740": "101"}


def load(path, cut=True):
    """{날짜: {HHMM: (시, 고, 저, 종)}} — 09:00부터 15:19까지(1시간 늦게 닫는 날은 16:19까지)."""
    raw = collections.OrderedDict()
    for r in csv.DictReader(open(path)):
        raw.setdefault(r["tm"][:8], []).append((r["tm"][8:12], int(r["o"]), int(r["h"]), int(r["l"]), int(r["c"])))
    out = collections.OrderedDict()
    for d, bars in raw.items():
        close = "1620" if any("1600" <= b[0] < "1700" for b in bars) else "1520"
        out[d] = collections.OrderedDict((b[0], b[1:]) for b in bars if "0900" <= b[0] < close)
    return out


def rsi_all(idx, n=14, per_day=False):
    """{날짜: {HHMM: RSI}} — 전날에서 이어서(per_day면 날마다 새로) 계산."""
    out, au, ad, k, prev = {}, 0.0, 0.0, 0, None
    for d, bars in idx.items():
        if per_day:
            au, ad, k, prev = 0.0, 0.0, 0, None
        o = out[d] = {}
        for hm, b in bars.items():
            c = b[3]
            if prev is not None:
                dv = c - prev
                u, dn = (dv, 0.0) if dv > 0 else (0.0, -dv)
                k += 1
                if k <= n:
                    au += u / n
                    ad += dn / n
                else:
                    au, ad = (au * (n - 1) + u) / n, (ad * (n - 1) + dn) / n
                if k >= n:
                    o[hm] = 100.0 if ad == 0 else 100 - 100 / (1 + au / ad)
            prev = c
    return out


def run_day(bars, rsi, tiers=((30, 1), (25, 2), (20, 3), (15, 4)), max_units=10, sell="rsi", a=0.3, stop=0.0, rearm=50, log=None):
    """bars: {HHMM: (시, 고, 저, 종)} 종목, rsi: {HHMM: 지수 RSI}. 반환 {pct, pnl, buys(단위), cycles, wins, cut, max_held, left}"""
    hms = list(bars)
    cap = max_units * bars[hms[0]][0]
    q, cost, pnl = 0, 0.0, 0.0                     # 들고 있는 단위, 산 값의 합, 실현 손익(원)
    used, stage, q0, stopped = set(), 0, 0, False
    buys = cycles = wins = cut = 0
    max_held, cyc_cost, cyc_pnl = 0, 0.0, 0.0
    order = None                                   # 다음 봉 시가에 낼 시장가: ("buy", 단위) | ("sell", 단위, 이유)

    def sell_at(px, n, why, hm):
        nonlocal q, cost, pnl, stage, q0, cycles, wins, cyc_pnl
        n = min(n, q)
        if n <= 0:
            return
        avg = cost / q
        g = (px - avg) * n - px * n * FEE
        pnl += g
        cyc_pnl += g
        q -= n
        cost -= avg * n
        if log is not None:
            log.append((hm, "sell", n, px, why))
        if q == 0:
            cycles += 1
            wins += cyc_pnl > 0
            stage, q0, cyc_pnl = 0, 0, 0.0

    for i, hm in enumerate(hms):
        o, h, l, c = bars[hm]
        if order is not None:                      # 앞 봉에서 선 신호를 이 봉 시가에 체결
            if order[0] == "buy" and not stopped:
                px = o + SLIP * TICK
                if q == 0:
                    cyc_pnl = 0.0
                q += order[1]
                cost += px * order[1]
                pnl -= px * order[1] * FEE
                cyc_pnl -= px * order[1] * FEE
                buys += order[1]
                max_held = max(max_held, q)
                if log is not None:
                    log.append((hm, "buy", order[1], px, order[2]))
            elif order[0] == "sell":
                sell_at(o - SLIP * TICK, order[1], order[2], hm)
            order = None
        if q and sell in ("price", "mix"):         # 지정가 매도: 봉 안에서 그 값에 닿으면 체결
            avg = cost / q
            if q0 == 0:
                q0 = q
            steps = ((a, q0 // 3 or 1), (2 * a, q0 // 3 or 1), (4 * a, q)) if sell == "price" else ((a, (q0 + 1) // 2), (3 * a, q))
            while q and stage < len(steps):
                tgt = -(-avg * (1 + steps[stage][0] / 100) // TICK) * TICK
                if h >= tgt and tgt >= o - 0:      # 시가가 이미 위면 시가에
                    sell_at(max(tgt, o) if o > tgt else tgt, steps[stage][1], "값", hm)
                    stage += 1 if q else 0
                else:
                    break
        r = rsi.get(hm)
        if r is None or i == len(hms) - 1:
            continue
        if stop and not stopped and q and (pnl + (c * q - cost)) / cap * 100 <= -stop:
            order = ("sell", q, "손실 한도")
            stopped = True
            cut = 1
            continue
        if r >= rearm:
            used.clear()
        if q and sell in ("rsi", "mix") and order is None:
            if q0 == 0:
                q0 = q
            if sell == "rsi":
                lv = (50, 60, 70)
                if stage < 3 and r >= lv[stage]:
                    order = ("sell", q if stage == 2 else (q0 // 3 or 1), "RSI %d" % lv[stage])
                    stage += 1
            else:
                lv = (50, 65)
                if stage < 2 and r >= lv[stage]:
                    order = ("sell", q if stage == 1 else (q0 + 1) // 2, "RSI %d" % lv[stage])
                    stage += 1
        if order is None and not stopped:
            for th, u in sorted(tiers):            # 가장 낮은 단계부터 본다
                if r <= th and th not in used and q + u <= max_units:
                    order = ("buy", u, "RSI %d" % th)
                    used.update(t for t, _ in tiers if t >= th)     # 그 위 단계도 쓴 것으로
                    if q == 0:
                        stage, q0 = 0, 0
                    break
    left = q
    if q:
        sell_at(bars[hms[-1]][3] - SLIP * TICK, q, "장 끝", hms[-1])
    return {"pct": pnl / cap * 100, "pnl": pnl, "buys": buys, "cycles": cycles, "wins": wins, "cut": cut, "max_held": max_held, "left": left}


def run_all(code, before=None, per_day=False, **kw):
    """날짜순 [(날짜, run_day 결과)]"""
    d = os.path.join(HERE, "collect", "data")
    etf = load(os.path.join(d, "kiwoom_min_%s.csv" % code))
    idx = load(os.path.join(d, "kiwoom_idxmin_%s.csv" % INDEX[code]))
    rs = rsi_all(idx, per_day=per_day)
    return [(day, run_day(etf[day], rs[day], **kw)) for day in etf if day in rs and len(etf[day]) >= 300 and (not before or day < before)]


def main():
    ap = argparse.ArgumentParser(description="지수 1분봉 RSI로 나눠 사고 나눠 파는 매매")
    ap.add_argument("--code", default="122630")
    ap.add_argument("--before", default=None)
    a = ap.parse_args()
    print("%s · 지수 %s의 1분봉 RSI · 1분봉 계산" % (a.code, INDEX[a.code]))
    print("  매수 단계(단위)           매도    손실 한도 | 합 %   이익/손실 날  가장 나쁜 날 | 사고판 묶음 · 이긴 묶음 | 앞 절반 / 뒤 절반")
    for tiers in (((30, 1), (25, 2), (20, 3), (15, 4)), ((30, 1), (20, 2), (10, 4))):
        for sell in ("rsi", "price", "mix"):
            for stop in (0.0, 1.0):
                rs = run_all(a.code, a.before, tiers=tiers, sell=sell, stop=stop)
                v = [r["pct"] for _, r in rs]
                h = len(v) // 2
                print("  %-24s %-6s %4s | %+7.1f  %3d/%3d  %+6.2f | %5d · %5d | %+6.1f / %+6.1f" % (
                    " ".join("%d:%d" % t for t in tiers), sell, "−%g%%" % stop if stop else "없음", sum(v), sum(x > 0 for x in v), sum(x < 0 for x in v), min(v),
                    sum(r["cycles"] for _, r in rs), sum(r["wins"] for _, r in rs), sum(v[:h]), sum(v[h:])))


if __name__ == "__main__":
    main()
