#!/usr/bin/env python3
"""상장 ETF 전체의 오늘 값(시가 · 고가 · 저가 · 지금 값 · 거래량)을 네이버 공개 시세에서 한 번에 받는다(키가 필요 없다, 몇 초).

  python collect/naver_today.py      → collect/data/today.json
      {"date": "20261218", "time": "09:41", "open": true(장중) / false(장 끝), "q": {종목: [시가, 고가, 저가, 지금 값, 거래량]}}
      그리고 관심 종목(web/watchlist.json)의 오늘 1분 값 → collect/data/today_min.json
      {"date", "time", "m": {종목: [["0900", 시, 고, 저, 종, 그 1분의 거래량], …]}} (15:30 봉이 종가 동시호가). 웹페이지의 '오늘' 하루 그림에 쓴다.
  python collect/naver_today.py --no-min   1분 값은 받지 않는다
네이버는 지난 날의 1분 값을 주지 않는다(오늘 것만). 지난 날의 1분봉은 키움(collect/kiwoom_minute.py, 2025-12-01부터)에서 받는다.

장이 열린 뒤에 돌린다(./morning.sh가 부른다). 일봉 파일(collect/data/etf/)은 건드리지 않는다: 아직 끝나지 않은 날의 값이
끝난 날의 값과 섞이지 않게 따로 둔다. web/build.py가 '오늘(장중)' 표시에 쓴다.
종목 목록은 collect/data/etf/list.json(collect/naver_etf.py가 만든다)이다. 인버스 ETF는 그 목록에 없다.
"""
import json
import os
import sys
import time
import urllib.request

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
URL = "https://polling.finance.naver.com/api/realtime/domestic/stock/"
BATCH = 300


def get(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(1.5 * (k + 1))


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def parse(rows):
    """네이버 응답의 종목들 → {"date", "time", "open", "q"}. 가장 최근 거래일에 체결이 있고 시가가 나온 종목만 넣는다."""
    seen = [x for x in rows if x.get("localTradedAt")]
    if not seen:
        return {"date": "", "time": "", "open": False, "q": {}}
    day = max(x["localTradedAt"][:10] for x in seen)
    q = {}
    for x in seen:
        o, now = num(x.get("openPriceRaw")), num(x.get("closePriceRaw"))
        if x["localTradedAt"][:10] == day and o > 0 and now > 0:
            q[x["itemCode"]] = [o, num(x.get("highPriceRaw")), num(x.get("lowPriceRaw")), now, num(x.get("accumulatedTradingVolumeRaw"))]
    today = [x for x in seen if x["localTradedAt"][:10] == day]
    return {"date": day.replace("-", ""), "time": max(x["localTradedAt"][11:16] for x in today), "open": any(x.get("marketStatus") == "OPEN" for x in today), "q": q}


MIN_URL = "https://api.stock.naver.com/chart/domestic/item/%s/minute?startDateTime=%s0900&endDateTime=%s1700"


def minutes(codes, day, workers=4):
    """종목들의 오늘 1분 값 → {종목: [["hhmm", 시, 고, 저, 종, 량], …]}. 값이 없는 종목은 뺀다."""
    from concurrent.futures import ThreadPoolExecutor

    def one(c):
        try:
            rows = get(MIN_URL % (c, day, day))
        except Exception:
            return c, []
        return c, [[x["localDateTime"][8:12], num(x.get("openPrice")), num(x.get("highPrice")), num(x.get("lowPrice")), num(x.get("currentPrice")), num(x.get("accumulatedTradingVolume"))]
                   for x in rows or [] if str(x.get("localDateTime", "")).startswith(day)]
    with ThreadPoolExecutor(workers) as ex:
        return {c: m for c, m in ex.map(one, codes) if m}


def main():
    codes = [x["code"] for x in json.load(open(os.path.join(DATA, "etf", "list.json"), encoding="utf-8"))]
    rows = []
    for i in range(0, len(codes), BATCH):
        rows += get(URL + ",".join(codes[i:i + BATCH])).get("datas") or []
    out = parse(rows)
    if not out["q"]:
        print("오늘 값이 없습니다(장이 열리기 전이거나 쉬는 날).")
        sys.exit(1)
    json.dump(out, open(os.path.join(DATA, "today.json"), "w", encoding="utf-8"), separators=(",", ":"))
    print("%s %s 기준(%s), 값이 있는 ETF %d개 / %d개 → %s" % (out["date"], out["time"], "장중" if out["open"] else "장 끝", len(out["q"]), len(codes), os.path.join(DATA, "today.json")))
    if "--no-min" not in sys.argv:
        watch = [x["code"] for x in json.load(open(os.path.join(os.path.dirname(DATA), "..", "web", "watchlist.json"), encoding="utf-8"))["codes"]]
        m = minutes(watch, out["date"])
        json.dump({"date": out["date"], "time": out["time"], "m": m}, open(os.path.join(DATA, "today_min.json"), "w", encoding="utf-8"), separators=(",", ":"))
        print("관심 종목 오늘 1분 값 %d개 / %d개 → %s" % (len(m), len(watch), os.path.join(DATA, "today_min.json")))


if __name__ == "__main__":
    main()
