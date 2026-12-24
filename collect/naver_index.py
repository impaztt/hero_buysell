#!/usr/bin/env python3
"""지수 · 환율 일봉을 있는 데까지 처음부터 받아 collect/data/long/에 둔다(키 없이 됨, 약 30초).

  python3 collect/naver_index.py

  국내(네이버)  KOSPI.csv(1990 ~) · KOSDAQ.csv(1996 ~) · KOSPI200.csv(2006 ~). 15:40 전에는 오늘 줄을 저장하지 않는다(끝나지 않은 값).
  미국(야후)    SPX.csv(S&P500, 1970 ~) · DJI.csv(다우, 1992 ~) · NASDAQ.csv(나스닥 종합, 1971 ~) · NDX.csv(나스닥100, 1985 ~)
                SOX.csv(필라델피아 반도체, 1994 ~) · VIX.csv(1990 ~, S&P500 거래일에 맞춤, sim/uscal.py)
                뉴욕 장이 끝나기 전(뉴욕 16:15 전)에 받으면 그날 줄은 끝나지 않은 값이라 버린다.
  환율(네이버)  USDKRW.csv(2004-04 ~, 서울 외환시장 종가. 날짜는 한국 날짜)
밤 층(장 끝 판정, sim/day_strats/e4_common.py) · 시험대(sim/day_eval.py) · 장기 시험(sim/longrun.py)이 쓴다. ./daily.sh가 날마다 돌린다.
사용자 정보는 보내지 않는다(일반 User-Agent).
"""
import csv
import datetime
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from sim.uscal import align  # noqa: E402

LONG = os.path.join(HERE, "data", "long")
UA = {"User-Agent": "Mozilla/5.0"}


def _json(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.loads(r.read().decode())
        except Exception:
            if k == 3:
                raise
            time.sleep(2)


def naver(path, start="19800101"):
    d = _json("https://api.stock.naver.com/chart/%s/day?startDateTime=%s0000&endDateTime=209912312359" % (path, start))
    return {x["localDate"]: (float(x["openPrice"]), float(x["highPrice"]), float(x["lowPrice"]), float(x["closePrice"]),
                             float(x.get("accumulatedTradingVolume") or 0)) for x in d
            if x.get("openPrice") and x.get("closePrice") and float(x["openPrice"]) > 0}


def yahoo(sym):
    """야후 일봉 {뉴욕 날짜: (시, 고, 저, 종, 량)}. 끝나지 않은 오늘 줄은 버린다."""
    import zoneinfo
    # period2는 '지금 + 하루'로 준다: 늘 같은 주소(…period2=9999999999)로 부르면 앞에 받은 응답이 그대로 올 수 있다(2026-12-23 16:03에 전날과 줄 수까지 같은 응답이 왔다 — 추정)
    d = _json("https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=0&period2=%d&interval=1d" % (urllib.request.quote(sym), int(time.time()) + 86400))
    res = d["chart"]["result"][0]
    tz = zoneinfo.ZoneInfo(res.get("meta", {}).get("exchangeTimezoneName") or "America/New_York")
    q = res["indicators"]["quote"][0]
    out = {}
    for i, t in enumerate(res["timestamp"]):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if not c or c <= 0:
            continue
        if not o or o <= 0:            # 옛 VIX 등 시가가 비어 있는 날: 종가만 쓰는 값이라 종가로 채운다
            o = c
        day = datetime.datetime.fromtimestamp(t, tz).strftime("%Y%m%d")
        out[day] = (float(o), float(h or max(o, c)), float(l or min(o, c)), float(c), float(q["volume"][i] or 0))
    now = datetime.datetime.now(zoneinfo.ZoneInfo("America/New_York"))
    if now.strftime("%H%M") < "1615":
        out.pop(now.strftime("%Y%m%d"), None)
    return out


def us_done(now=None):
    """지금 끝나 있어야 할 가장 최근 뉴욕 거래일(YYYYMMDD). 뉴욕 16:15 전이면 그 앞 거래일. 휴장일은 달력 셈(sim/datacheck.py)으로 뺀다."""
    import zoneinfo
    from sim.datacheck import nyse_holidays
    now = now or datetime.datetime.now(zoneinfo.ZoneInfo("America/New_York"))
    d = now.date() if now.strftime("%H%M") >= "1615" else now.date() - datetime.timedelta(days=1)
    while d.weekday() >= 5 or d.strftime("%Y%m%d") in nyse_holidays(d.year):
        d -= datetime.timedelta(days=1)
    return d.strftime("%Y%m%d")


def yahoo_fresh(sym, need, tries=3, wait=20, fetch=None, sleep=time.sleep):
    """yahoo()를 부르되 간밤 장(need)의 줄이 없으면 wait초 뒤 다시(tries번까지). → (자료, 끝내 없었는가)
    2026-12-23 16:03에 야후가 12-22 장의 줄 없이 12-21까지만 줬다(이튿날 아침에는 있었다). 그대로 두면 지수 파일이 하루 옛것인 채로
    밤 판정의 지난 날 계산 · 새 자리 지켜보기가 하루 앞의 VIX로 돈다(실시간 판정은 아침에 따로 받으므로 무관)."""
    fetch = fetch or yahoo
    S = fetch(sym)
    for n in range(tries):
        if not need or max(S) >= need:
            return S, False
        print("   %s 가 %s까지(간밤 %s 장이 있어야 함) — %d초 뒤 다시 받는다(%d번째)" % (sym, max(S), need, wait, n + 1), flush=True)
        sleep(wait)
        S = fetch(sym)
    return S, bool(need) and max(S) < need


def fx():
    out = {}
    for page in range(1, 200):
        d = _json("https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices?page=%d&pageSize=60" % page)
        if not d:
            break
        for x in d:
            out[x["localTradedAt"][:10].replace("-", "")] = float(x["closePrice"].replace(",", ""))
        if len(d) < 60:
            break
    return out


def save(name, S, cols=("o", "h", "l", "c", "v")):
    os.makedirs(LONG, exist_ok=True)
    with open(os.path.join(LONG, name + ".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date"] + list(cols))
        for d in sorted(S):
            v = S[d]
            w.writerow([d] + (list(v) if isinstance(v, (list, tuple)) else [v]))
    ks = sorted(S)
    print("%-9s %5d줄 %s ~ %s" % (name, len(S), ks[0], ks[-1]))


VIX_FIX = {"20260206": 17.76}      # 야후 종가 20.37이 틀린 날(네이버 17.76, 다음 날 시가 17.95. 2026-12-22 감사에서 찾음)


def check_us(spx, vix, days=60):
    """최근 days거래일의 미국 종가를 네이버와 맞대고, 다르면 알린다. 밤 판정은 VIX 20을 넘나드는지로 갈린다."""
    for name, S, path, tol in (("S&P500", spx, "foreign/index/.INX", 0.002), ("VIX", vix, "foreign/index/.VIX", 0.03)):
        try:
            N = naver(path, sorted(S)[-days])
        except Exception as e:
            print("   %s 네이버 맞대기 못 함: %s" % (name, str(e)[:80]))
            continue
        ks = [d for d in sorted(S)[-days:] if d in N]
        bad = [d for d in ks if abs(S[d][3] / N[d][3] - 1) > tol or (name == "VIX" and (S[d][3] >= 20) != (N[d][3] >= 20))]
        print("   %s 네이버와 맞대기: %d일 가운데 다른 날 %d%s" % (name, len(ks), len(bad), "" if not bad else " → 확인 필요: " + ", ".join("%s 야후 %.2f / 네이버 %.2f" % (d, S[d][3], N[d][3]) for d in bad[:5])))


def main():
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    today = now.strftime("%Y%m%d")
    for name, path in (("KOSPI", "domestic/index/KOSPI"), ("KOSDAQ", "domestic/index/KOSDAQ"), ("KOSPI200", "domestic/index/KPI200")):
        S = naver(path)
        if now.strftime("%H%M") < "1540":
            S.pop(today, None)
        save(name, S)
    try:
        need = us_done()
    except Exception:
        need = None                                              # 달력을 셈하지 못하면 예전처럼 받은 대로 쓴다
    late = []
    spx, bad = yahoo_fresh("^GSPC", need)
    late += ["SPX"] * bad
    save("SPX", spx)
    for name, sym in (("DJI", "^DJI"), ("NASDAQ", "^IXIC"), ("NDX", "^NDX"), ("SOX", "^SOX")):
        S, bad = yahoo_fresh(sym, need, tries=1)
        late += [name] * bad
        save(name, S)
    vraw, bad = yahoo_fresh("^VIX", need)
    late += ["VIX"] * bad
    vix = align(vraw, sorted(spx))
    for d, c in VIX_FIX.items():
        if d in vix:
            o, h, l, _, v = vix[d]
            vix[d] = (o, max(h, c), min(l, c), c, v)
    save("VIX", vix)
    check_us(spx, vix)
    F = fx()
    if now.strftime("%H%M") < "1540":
        F.pop(today, None)
    save("USDKRW", F, cols=("c",))
    if late:                                                     # 받은 것은 저장하되 실패로 끝낸다(daily.sh가 끝에 알리고, sim.datacheck도 같은 것을 잡는다)
        print("!! 미국 지수가 간밤 장(%s)까지 오지 않음: %s — 나중에 python3 collect/naver_index.py 를 다시 돌린다" % (need, ", ".join(late)))
        sys.exit(1)


if __name__ == "__main__":
    main()
