#!/usr/bin/env python3
"""사팔사팔(§4-41): 장중에 오르면 사서 몇 칸 위에 팔기를 되풀이하는 방식(사용자가 처음 정한 규칙, sim/signal_sim.py)을
국내 레버리지 · 인버스(실제 틱)와 미국 2배 · 3배 · 인버스(1분봉 근사)에 대 본다. 주문은 내지 않는 계산이다.

  python -m sim.sapal                 기본 설정으로 종목마다 성적을 찍는다
  python -m sim.sapal --up 3 --g 5    국내 신호 3칸 · 익절 5칸(미국은 --up-pct · --g-pct)

규칙(signal_sim.run, 하루씩 따로, 장 끝에 남은 묶음은 정리)
  체결가가 직전 저점에서 up칸 오르면 한 묶음을 사고, 바로 산 값 + g칸에 매도 주문. 안 팔렸어도 신호가 다시 나면 또 산다(같은 값에는 한 묶음, 최대 n_lots).
  보수적 체결(through): 신호 뒤 1초 동안의 가장 높은 체결가(적어도 신호 값 + 1칸)에 사고, 주문가보다 높은 체결이 찍혀야 팔린다.
  손익은 '묶음 수 × 그날 첫 값'(한 묶음 = 1주) 대비 %다.

자료
  국내: 키움 틱(ka10079, 서버가 주는 지난 약 20거래일, collect/kiwoom_tick_test.py). 체결 하나하나를 그대로 쓴다.
  미국: 키움의 미국 틱 차트는 전체 체결의 0.1 ~ 6%만 담고 있어(2026-12-17 TQQQ, 야후 1분 거래량과 맞댐) 쓰지 않는다.
        야후 1분봉(collect/yahoo_minute.py, 최근 약 30일)을 한 분에 네 값(시가 → 저가/고가 → 고가/저가 → 종가, 15초 간격)으로 펼친 근사다.
        1분 안에서 여러 번 사고판 것은 셀 수 없어서 실제와 다를 수 있다. 값은 센트(한 칸 $0.01).
  인버스는 사팔사팔 시험에만 쓴다(2026-12-18 사용자 요청). ETF 매매 대시보드에는 넣지 않는다.
수수료: 국내 ETF 매수 · 매도 각 0.015%(거래세 없음). 미국은 증권사마다 다르다(각 0.07 ~ 0.25%, 기본 0.07%). 환전 비용 · 양도세(연 250만 원 넘는 이익의 22%)는 넣지 않았다.
"""
import argparse
import base64
import csv
import math
import os
import statistics as stt

from sim import signal_sim as SS
from sim import ticks as T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "collect", "data")
# 국내: 코드 → (이름, 배수, 묶음 이름)
KR = {"122630": ("KODEX 레버리지", 2, "국내 레버리지"), "233740": ("KODEX 코스닥150레버리지", 2, "국내 레버리지"), "233160": ("TIGER 코스닥150 레버리지", 2, "국내 레버리지"),
      "114800": ("KODEX 인버스", -1, "국내 인버스"), "252670": ("KODEX 200선물인버스2X", -2, "국내 인버스"), "251340": ("KODEX 코스닥150선물인버스", -1, "국내 인버스")}
KR_FEE = 0.00015
US_FEE = 0.0007


def us_codes():
    from collect.yahoo_minute import US_CODES
    return US_CODES


def kr_tick(price):
    """국내 ETF 호가 단위: 2,000원 미만 1원, 이상 5원."""
    return 1 if price < 2000 else 5


def kr_days(code, data=DATA):
    """국내 종목의 틱 → [(날짜, 칸의 값(원), prepare 결과)]. 자료가 깨진 날은 뺀다."""
    out = []
    for d, (_, rows) in T.load_days(data, code).items():
        if not rows or T.broken(rows):
            continue
        tk = kr_tick(rows[0][1])
        day = SS.prepare(rows, tk)
        if len(day[1]) > 100:
            out.append((d, tk, day))
    return out


def kr_minutes(code, data=DATA):
    """국내 종목의 분마다 거래량 · 평균가(칸 단위) → {날짜: (첫 분의 초, [거래량], [그 분의 평균가])}. 틱의 값 · 수량으로 센다."""
    out = {}
    for d, (_, rows) in T.load_days(data, code).items():
        if not rows or T.broken(rows):
            continue
        tk = kr_tick(rows[0][1])
        t = [r[0] // 10000 * 3600 + r[0] // 100 % 100 * 60 + r[0] % 100 for r in rows]
        t0 = t[0] - t[0] % 60
        n = (t[-1] - t0) // 60 + 1
        vol, pv = [0] * n, [0.0] * n
        for tt, (_, pp, qq) in zip(t, rows):
            m = (tt - t0) // 60
            vol[m] += qq
            pv[m] += pp / tk * qq
        out[d] = (t0, vol, [round(pv[m] / vol[m], 2) if vol[m] else 0.0 for m in range(n)])
    return out


def us_minutes(sym, data=DATA):
    """미국 종목의 분마다 거래량 · 평균가(센트, 그 분의 (고 + 저 + 종) ÷ 3으로 어림) → {날짜: (첫 분의 초, [거래량], [평균가])}."""
    path = os.path.join(data, "us_min_%s.csv" % sym)
    out = {}
    if not os.path.exists(path):
        return out
    by = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            by.setdefault(r["tm"][:8], []).append(r)
    for d, bars in by.items():
        t0 = int(bars[0]["tm"][8:10]) * 3600 + int(bars[0]["tm"][10:12]) * 60
        n = (int(bars[-1]["tm"][8:10]) * 3600 + int(bars[-1]["tm"][10:12]) * 60 - t0) // 60 + 1
        vol, vw = [0] * n, [0.0] * n
        for r in bars:
            m = (int(r["tm"][8:10]) * 3600 + int(r["tm"][10:12]) * 60 - t0) // 60
            vol[m] = int(r["v"])
            vw[m] = round((round(float(r["h"]) * 100) + round(float(r["l"]) * 100) + round(float(r["c"]) * 100)) / 3, 2)
        out[d] = (t0, vol, vw)
    return out


class Feats:
    """'사지 않는 조건'에 쓰는 값(웹페이지의 spFeats와 같은 정의). 시각 t의 체결 i에서 살 때 알 수 있는 것만 쓴다.
    분 = (체결 초 − 첫 분의 초) // 60. 끝난 분의 값만 쓰고 지금 값 p를 더한다(RSI). 평균가는 끝난 분까지의 누적 평균가.
      rsi5 · rsi14  1분 종가(그 분 마지막 체결) 와일더 RSI + 지금 값   vwap  누적 평균가 대비 %   from_open  첫 체결 대비 %
      rng_pos  지금까지 저점 0 ~ 고점 1   vola  직전 10분의 (고 − 저) ÷ 종가 평균 %   ret30  30분 전 종가 대비 %
      vol1  직전 1분 거래량 ÷ 그 앞 20분 평균   tod  첫 분 뒤 몇 분
      ema20  1분 종가 20분 지수평균(EMA, 끝난 분까지) 대비 %   pctb  볼린저 %B(끝난 20분 종가의 평균 ± 2 × 표준편차, 0 = 아래 띠 · 1 = 위 띠)
      macd  MACD 히스토그램(EMA 12 − EMA 26 − 그 9분 EMA, 끝난 분까지) ÷ 지금 값 %   stoch  스토캐스틱 %K(끝난 14분의 고 · 저와 지금 값)
      hi_gap  그날 지금까지의 고점에서 몇 % 아래   ret5  5분 전 종가 대비 %"""

    def __init__(self, day, mins):
        secs, lv = day[0], day[1]
        self.secs, self.lv = secs, lv
        t0, vol, vw = mins
        self.t0 = t0
        n = max(len(vol), (secs[-1] - t0) // 60 + 1)
        cl, hi, lo = [None] * n, [None] * n, [None] * n
        self.mx, self.mn = [], []
        a, b = lv[0], lv[0]
        for tt, x in zip(secs, lv):
            m = (tt - t0) // 60
            cl[m] = x
            hi[m] = x if hi[m] is None else max(hi[m], x)
            lo[m] = x if lo[m] is None else min(lo[m], x)
            a, b = max(a, x), min(b, x)
            self.mx.append(a)
            self.mn.append(b)
        for m in range(n):
            if cl[m] is None:
                cl[m] = cl[m - 1] if m else lv[0]
                hi[m] = lo[m] = cl[m]
        self.cl = cl
        self.rg = [(hi[m] - lo[m]) / cl[m] * 100 for m in range(n)]
        vol = list(vol) + [0] * (n - len(vol))
        vw = list(vw) + [0.0] * (n - len(vw))
        self.vol = vol
        self.cvw, sv, spv = [], 0.0, 0.0                      # 분 m이 끝났을 때의 누적 평균가
        for m in range(n):
            sv += vol[m]
            spv += vol[m] * vw[m]
            self.cvw.append(spv / sv if sv else cl[m])
        self.hi_m, self.lo_m = hi, lo
        ema = {}
        for k in (12, 20, 26):
            a, e, out = 2 / (k + 1), cl[0], []
            for m in range(n):
                e = cl[m] if m == 0 else a * cl[m] + (1 - a) * e
                out.append(e)
            ema[k] = out
        self.ema20 = ema[20]
        self.macd, self.sig = [], []
        sg = 0.0
        for m in range(n):
            mc = ema[12][m] - ema[26][m]
            sg = mc if m == 0 else 0.2 * mc + 0.8 * sg
            self.macd.append(mc)
            self.sig.append(sg)
        self.ag, self.al = {}, {}
        for k in (5, 14):
            ag, al, x, y = [], [], 0.0, 0.0
            for m in range(n):
                ch = cl[m] - cl[m - 1] if m else 0.0
                g, l = max(ch, 0.0), max(-ch, 0.0)
                if m < k:
                    x, y = x + g / k, y + l / k
                else:
                    x, y = (x * (k - 1) + g) / k, (y * (k - 1) + l) / k
                ag.append(x)
                al.append(y)
            self.ag[k], self.al[k] = ag, al

    def at(self, i):
        t, p = self.secs[i], self.lv[i]
        m = (t - self.t0) // 60
        f = {}
        for k in (5, 14):
            if m >= 1:
                ch = p - self.cl[m - 1]
                x = (self.ag[k][m - 1] * (k - 1) + max(ch, 0)) / k
                y = (self.al[k][m - 1] * (k - 1) + max(-ch, 0)) / k
                f["rsi%d" % k] = 100.0 if y == 0 else 100 - 100 / (1 + x / y)
            else:
                f["rsi%d" % k] = 50.0
        mx, mn = self.mx[i], self.mn[i]
        f["rng_pos"] = (p - mn) / (mx - mn) if mx > mn else 0.5
        f["from_open"] = (p / self.lv[0] - 1) * 100
        f["vwap"] = (p / self.cvw[m - 1] - 1) * 100 if m >= 1 else 0.0
        f["ret30"] = (p / self.cl[m - 30] - 1) * 100 if m >= 30 else 0.0
        f["vola"] = sum(self.rg[max(0, m - 10):m]) / len(self.rg[max(0, m - 10):m]) if m >= 1 else self.rg[0]
        base = self.vol[max(0, m - 21):max(0, m - 1)]
        f["vol1"] = self.vol[m - 1] / (sum(base) / len(base)) if m >= 2 and base and sum(base) else 1.0
        f["tod"] = (t - self.t0) / 60
        f["ema20"] = (p / self.ema20[m - 1] - 1) * 100 if m >= 1 else 0.0
        if m >= 20:
            w = self.cl[m - 20:m]
            mu = sum(w) / 20
            sd = math.sqrt(sum((v - mu) * (v - mu) for v in w) / 20)
            f["pctb"] = (p - (mu - 2 * sd)) / (4 * sd) if sd > 0 else 0.5
        else:
            f["pctb"] = 0.5
        f["macd"] = (self.macd[m - 1] - self.sig[m - 1]) / p * 100 if m >= 1 else 0.0
        if m >= 1:
            hh = max(max(self.hi_m[max(0, m - 14):m]), p)
            ll = min(min(self.lo_m[max(0, m - 14):m]), p)
            f["stoch"] = (p - ll) / (hh - ll) * 100 if hh > ll else 50.0
        else:
            f["stoch"] = 50.0
        f["hi_gap"] = (self.mx[i] - p) / p * 100
        f["ret5"] = (p / self.cl[m - 5] - 1) * 100 if m >= 5 else 0.0
        return f


# 웹페이지 '사지 않는 조건'과 같은 이름 · 방향
NOBUY = {"vwap_hi": ("vwap", ">=", 0.0), "vwap_lo": ("vwap", "<=", -2.0), "open_hi": ("from_open", ">=", 1.0), "rng_hi": ("rng_pos", ">=", 0.6), "quiet": ("vola", "<=", 0.4),
         "rsi5": ("rsi5", ">=", 70.0), "rsi14": ("rsi14", ">=", 70.0), "drop30": ("ret30", "<=", -1.0), "volx": ("vol1", ">=", 2.0), "late": ("tod", ">=", 300.0),
         "ema_hi": ("ema20", ">=", 0.3), "bb_hi": ("pctb", ">=", 1.0), "macd_dn": ("macd", "<=", 0.0), "stoch_hi": ("stoch", ">=", 80.0), "near_hi": ("hi_gap", "<=", 0.1), "jump5": ("ret5", ">=", 1.0)}


def nobuy(F, flt):
    """flt = {이름: 기준값} → skip(i, t, p, 들고 있는 묶음 수). 하나라도 맞으면 그 신호에 사지 않는다."""
    conds = [(NOBUY[k][0], NOBUY[k][1], x) for k, x in flt.items()]
    cache = {}
    def skip(i, t, p, inv):
        if i not in cache:
            cache[i] = F.at(i)
        f = cache[i]
        return any(f[fn] >= x if op == ">=" else f[fn] <= x for fn, op, x in conds)
    return skip


def us_days(sym, data=DATA):
    """미국 종목의 1분봉 → [(날짜, 0.01, prepare 결과)]. 한 분을 네 값(15초 간격)으로 펼친다. 값은 센트."""
    path = os.path.join(data, "us_min_%s.csv" % sym)
    if not os.path.exists(path):
        return []
    by = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            by.setdefault(r["tm"][:8], []).append(r)
    out = []
    for d, bars in sorted(by.items()):
        rows = []
        for r in bars:
            hh, mm = int(r["tm"][8:10]), int(r["tm"][10:12])
            o, h, lo, c = (round(float(r[k]) * 100) for k in ("o", "h", "l", "c"))
            path4 = (o, lo, h, c) if c >= o else (o, h, lo, c)
            for k, p in enumerate(path4):
                rows.append((hh * 10000 + mm * 100 + k * 15, p, 1))
        if len(rows) > 400:
            out.append((d, 0.01, SS.prepare(rows, 1)))
    return out


def run_days(days, up, g, n_lots=100, stop=0, fill="through", fee=KR_FEE, pct=False, log=None):
    """하루씩 따로 signal_sim.run(장 끝 정리). pct이면 up · g · stop을 그날 첫 값의 %로 받아 칸으로 바꾼다.
    → [(날짜, 손익 %, 매수, 익절, 손절, 최대 묶음, 장 끝에 정리한 묶음)]"""
    out = []
    for d, tk, day in days:
        lv0 = day[1][0]
        if pct:
            u, gg, s = (max(1, round(lv0 * x / 100)) if x else 0 for x in (up, g, stop))
        else:
            u, gg, s = up, g, stop
        lg = [] if log is not None else None
        res, cap = SS.run([day], u, gg, n_lots, s, fill, "liq", 1, fee, lg)
        pnl, buys, wins, stops, mx, held = res[0]
        eod = buys - wins - stops
        out.append((d, pnl / cap * 100, buys, wins, stops, mx, eod))
        if log is not None:
            log[d] = lg
    return out


def summary(rows):
    p = [r[1] for r in rows]
    b = sum(r[2] for r in rows)
    return {"days": len(rows), "sum": sum(p), "avg": stt.mean(p) if p else 0, "win_days": sum(x > 0 for x in p), "worst": min(p) if p else 0,
            "buys": b / len(rows) if rows else 0, "win_rate": sum(r[3] for r in rows) / b * 100 if b else 0, "eod_rate": sum(r[6] for r in rows) / b * 100 if b else 0}


def pack(days, mins=None):
    """웹페이지용: 날마다 [날짜, 칸의 값, 첫 초, 첫 칸, 사건 수, 묶음, 첫 분의 초, 분마다 거래량(uint32), 분마다 평균가 × 100(int32)].
    묶음은 사건마다 (초 차이, 칸 차이) 1바이트씩, 초 차이 ≥ 255이거나 칸 차이가 −127 ~ 127 밖이면 255 뒤에 int16 둘(리틀 엔디언)."""
    import struct
    out = []
    for d, tk, (secs, lv, _, _, _) in days:
        b = bytearray()
        ps, pl = secs[0], lv[0]
        for s, x in zip(secs[1:], lv[1:]):
            ds, dl = s - ps, x - pl
            if 0 <= ds < 255 and -127 <= dl <= 127:
                b += bytes((ds, dl & 255))
            else:
                b += bytes((255,)) + int(ds).to_bytes(2, "little", signed=True) + int(dl).to_bytes(2, "little", signed=True)
            ps, pl = s, x
        row = [d, tk, secs[0], lv[0], len(lv), base64.b64encode(bytes(b)).decode()]
        if mins and d in mins:
            t0, vol, vw = mins[d]
            row += [t0, base64.b64encode(struct.pack("<%dI" % len(vol), *[min(int(v), 4294967295) for v in vol])).decode(),
                    base64.b64encode(struct.pack("<%di" % len(vw), *[int(round(v * 100)) for v in vw])).decode()]
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser(description="사팔사팔: 오르면 사서 몇 칸 위에 팔기를 되풀이")
    ap.add_argument("--up", type=int, default=3)
    ap.add_argument("--g", type=int, default=5)
    ap.add_argument("--up-pct", type=float, default=0.1)
    ap.add_argument("--g-pct", type=float, default=0.2)
    ap.add_argument("--lots", type=int, default=100)
    ap.add_argument("--fill", default="through")
    ap.add_argument("--us-fee", type=float, default=US_FEE * 100, help="미국 수수료(매수 · 매도 각 %%)")
    a = ap.parse_args()
    print("국내(실제 틱): 신호 %d칸 · 익절 %d칸 · 묶음 %d · %s 체결 · 수수료 각 0.015%%" % (a.up, a.g, a.lots, "보수적" if a.fill == "through" else "낙관적"))
    print("   %-26s %4s | %8s %8s %8s | %7s %8s %8s | %7s" % ("종목", "날", "기간 합", "하루 평균", "가장 나쁜", "이익 난 날", "하루 매수", "익절 비율", "장 끝 정리"))
    for code, (nm, lev, _) in KR.items():
        days = kr_days(code)
        if not days:
            print("   %-26s 틱 자료 없음" % nm)
            continue
        s = summary(run_days(days, a.up, a.g, a.lots, 0, a.fill, KR_FEE))
        print("   %-26s %4d | %+7.2f%% %+7.3f%% %+7.2f%% | %3d/%-3d %8.0f %7.1f%% | %6.1f%%  (첫 값 %s원, 한 칸 %.2f%%)" % (
            nm, s["days"], s["sum"], s["avg"], s["worst"], s["win_days"], s["days"], s["buys"], s["win_rate"], s["eod_rate"], format(days[-1][2][1][0] * days[-1][1], ","), days[-1][1] / (days[-1][2][1][0] * days[-1][1]) * 100))
    print("\n미국(1분봉 근사): 신호 %.2f%% · 익절 %.2f%% · 묶음 %d · 수수료 각 %.2f%%" % (a.up_pct, a.g_pct, a.lots, a.us_fee))
    for sym, (nm, lev) in us_codes().items():
        days = us_days(sym)
        if not days:
            continue
        s = summary(run_days(days, a.up_pct, a.g_pct, a.lots, 0, a.fill, a.us_fee / 100, pct=True))
        print("   %-6s %-20s %4d | %+7.2f%% %+7.3f%% %+7.2f%% | %3d/%-3d %8.0f %7.1f%% | %6.1f%%" % (sym, "%+d배" % lev, s["days"], s["sum"], s["avg"], s["worst"], s["win_days"], s["days"], s["buys"], s["win_rate"], s["eod_rate"]))


if __name__ == "__main__":
    main()
