#!/usr/bin/env python3
"""상장 ETF 전체 목록과 일봉을 네이버 공개 시세에서 받는다(키가 필요 없다). 여러 종목에 같은 구조를 넣어 보는 sim/etf_scan.py가 쓴다.

  python collect/naver_etf.py              목록 + 일봉(2021-11-01부터. 웹페이지가 2022년 1월부터 계산하고, 손실 한도에 앞 5일이 필요하다) → collect/data/etf/list.json, collect/data/etf/<종목>.csv
  python collect/naver_etf.py 20240101     그 날짜부터
  이미 받은 종목은 건너뛴다. 다시 받으려면 --all.

목록의 구분(etfTabCode): 1 국내 시장지수, 2 국내 업종·테마, 3 국내 파생, 4 해외 주식, 5 원자재, 6 채권, 7 기타.
인버스 ETF는 받지 않는다(이 저장소의 규칙).
"""
import concurrent.futures
import csv
import datetime
import json
import os
import sys
import time
import urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "etf")
UA = {"User-Agent": "Mozilla/5.0"}


def get(url, enc="utf-8", tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read().decode(enc, "replace")
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(1.5 * (k + 1))


def etf_list():
    d = json.loads(get("https://finance.naver.com/api/sise/etfItemList.nhn?etfType=0&targetColumn=market_sum&sortOrder=desc", "euc-kr"))
    return [{"code": x["itemcode"], "name": x["itemname"], "tab": x["etfTabCode"], "price": x["nowVal"], "amount": x.get("amonut") or 0, "cap": x.get("marketSum") or 0}
            for x in d["result"]["etfItemList"] if "인버스" not in x["itemname"]]


def unfinished_day(now=None):
    """장이 끝나기 전(한국 시각 15:40 전)이면 오늘 날짜(YYYYMMDD). 그날의 일봉은 아직 끝나지 않은 값이라 저장하지 않는다(§4-27, §4-34)."""
    now = now or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    return now.strftime("%Y%m%d") if now.strftime("%H%M") < "1540" else None


def daily(code, start, skip=None):
    d = json.loads(get("https://api.stock.naver.com/chart/domestic/item/%s/day?startDateTime=%s0000&endDateTime=209912312359" % (code, start)))
    return [(x["localDate"], x["openPrice"], x["highPrice"], x["lowPrice"], x["closePrice"], x.get("accumulatedTradingVolume") or 0) for x in d
            if x.get("openPrice") and x.get("closePrice") and x["localDate"] != skip]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    start = args[0] if args else "20191101"      # 2019-11부터: 2022년의 넣는 돈(출렁임에 맞춤)이 앞 2년의 하루 폭을 쓴다(§4-39)
    os.makedirs(OUT, exist_ok=True)
    items = etf_list()
    json.dump(items, open(os.path.join(OUT, "list.json"), "w", encoding="utf-8"), ensure_ascii=False)
    todo = [x for x in items if "--all" in sys.argv or not os.path.exists(os.path.join(OUT, x["code"] + ".csv"))]
    print("ETF %d개(인버스 제외), 받을 것 %d개, %s부터" % (len(items), len(todo), start))

    skip = unfinished_day()
    if skip:
        print("장이 끝나기 전이라 오늘(%s)의 일봉은 저장하지 않는다. 오늘 값은 collect/naver_today.py가 따로 받는다." % skip)

    def one(x):
        rows = daily(x["code"], start, skip)
        with open(os.path.join(OUT, x["code"] + ".csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "o", "h", "l", "c", "v"])
            w.writerows(rows)
        return len(rows)

    done = fail = 0
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(one, x): x for x in todo}
        for f in concurrent.futures.as_completed(futs):
            try:
                f.result()
                done += 1
            except Exception as e:
                fail += 1
                print("  못 받음:", futs[f]["code"], futs[f]["name"], e)
            if (done + fail) % 200 == 0:
                print("  %d / %d" % (done + fail, len(todo)), flush=True)
    print("받음 %d, 못 받음 %d → %s" % (done, fail, OUT))


if __name__ == "__main__":
    main()
