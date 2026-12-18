#!/usr/bin/env python3
"""미국 상장 2배 · 3배 ETF(인버스 포함)의 1분봉을 야후 공개 시세에서 받는다(사팔사팔 시험용, §4-41). 키가 필요 없다.

  python collect/yahoo_minute.py            US_CODES 전부 → collect/data/us_min_<종목>.csv (tm 뉴욕 시각 YYYYMMDDHHMM, o, h, l, c, v; 가격은 달러)
  python collect/yahoo_minute.py TQQQ SOXL  고른 종목만

야후는 1분봉을 최근 약 30일만 준다(한 번에 7일). 이미 받은 파일이 있으면 합쳐서 늘려 간다. 그래서 날마다 돌리면 기간이 쌓인다.
정규장(뉴욕 9:30 ~ 16:00)만 남긴다. 사용자 정보는 보내지 않는다(일반 User-Agent).
인버스(SQQQ · QID · SPXU · SDS · SOXS · TZA)는 사팔사팔 시험에만 쓴다(2026-12-18 사용자 요청). ETF 매매 대시보드에는 넣지 않는다.
"""
import csv
import datetime
import json
import os
import sys
import time
import urllib.request
from zoneinfo import ZoneInfo

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
NY = ZoneInfo("America/New_York")
URL = "https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=1m&period1=%d&period2=%d&includePrePost=false"
# 종목: (이름, 배수) — 배수가 음수면 인버스
US_CODES = {"TQQQ": ("ProShares UltraPro QQQ(나스닥100 3배)", 3), "SQQQ": ("ProShares UltraPro Short QQQ(나스닥100 −3배)", -3),
            "QLD": ("ProShares Ultra QQQ(나스닥100 2배)", 2), "QID": ("ProShares UltraShort QQQ(나스닥100 −2배)", -2),
            "SOXL": ("Direxion Daily Semiconductor Bull 3X(반도체 3배)", 3), "SOXS": ("Direxion Daily Semiconductor Bear 3X(반도체 −3배)", -3),
            "UPRO": ("ProShares UltraPro S&P500(S&P500 3배)", 3), "SPXU": ("ProShares UltraPro Short S&P500(S&P500 −3배)", -3),
            "SSO": ("ProShares Ultra S&P500(S&P500 2배)", 2), "SDS": ("ProShares UltraShort S&P500(S&P500 −2배)", -2),
            "TNA": ("Direxion Daily Small Cap Bull 3X(러셀2000 3배)", 3), "TZA": ("Direxion Daily Small Cap Bear 3X(러셀2000 −3배)", -3),
            "NVDL": ("GraniteShares 2x Long NVDA(엔비디아 2배)", 2), "TSLL": ("Direxion Daily TSLA Bull 2X(테슬라 2배)", 2)}


def get(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 * (k + 1))


def parse(d):
    """야후 응답 → [(뉴욕 시각 'YYYYMMDDHHMM', o, h, l, c, v)] (정규장, 값이 빈 분은 뺀다)."""
    r = (d.get("chart") or {}).get("result") or []
    if not r:
        return []
    t = r[0].get("timestamp") or []
    q = r[0]["indicators"]["quote"][0]
    out = []
    for k, ts in enumerate(t):
        o, h, lo, c, v = (q[x][k] for x in ("open", "high", "low", "close", "volume"))
        if None in (o, h, lo, c):
            continue
        dt = datetime.datetime.fromtimestamp(ts, NY)
        hm = dt.hour * 100 + dt.minute
        if 930 <= hm < 1600:
            out.append((dt.strftime("%Y%m%d%H%M"), round(o, 4), round(h, 4), round(lo, 4), round(c, 4), int(v or 0)))
    return out


def fetch(sym, days=29):
    now = int(time.time())
    rows = {}
    start = now - days * 86400
    while start < now:
        end = min(start + 7 * 86400, now)
        for x in parse(get(URL % (sym, start, end))):
            rows[x[0]] = x
        start = end
        time.sleep(0.4)
    return rows


def main():
    syms = [a.upper() for a in sys.argv[1:] if not a.startswith("--")] or list(US_CODES)
    os.makedirs(DATA, exist_ok=True)
    for s in syms:
        path = os.path.join(DATA, "us_min_%s.csv" % s)
        old = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                old = {r["tm"]: (r["tm"], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), int(r["v"])) for r in csv.DictReader(f)}
        try:
            new = fetch(s)
        except Exception as e:
            print("%s 받지 못함: %s" % (s, e))
            continue
        old.update(new)
        rows = [old[k] for k in sorted(old)]
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["tm", "o", "h", "l", "c", "v"])
            w.writerows(rows)
        days = sorted({r[0][:8] for r in rows})
        print("%-5s %6d분 %2d거래일 (%s ~ %s) → %s" % (s, len(rows), len(days), days[0] if days else "-", days[-1] if days else "-", path))


if __name__ == "__main__":
    main()
