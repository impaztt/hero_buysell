#!/usr/bin/env python3
"""판단에 아직 쓰지 않은 자료를 받아 collect/data/newinfo/에 둔다(키 없이 됨, docs/handoff.md §4-55).

  python3 collect/newinfo.py etfday    국내 ETF 일봉을 상장일부터(네이버, 외국인 보유 비율 포함) → etfday/<종목>.csv
  python3 collect/newinfo.py hour      국내 ETF · 지수 1시간봉(야후, 최근 730거래일쯤, 15:00까지만 있음) → hour/<종목>.csv
  python3 collect/newinfo.py flow      코스피 · 코스닥 투자자별 순매수(억 원, 네이버, 날마다 한 번 요청) → flow/<지수>.csv
  python3 collect/newinfo.py etfflow   주요 ETF의 외국인 · 기관 · 개인 순매수(주, 네이버) → etfflow/<종목>.csv
  python3 collect/newinfo.py world     해외 지수 · ETF · 선물 일봉과 1시간봉(야후) → world/<이름>.csv · world_hour/<이름>.csv
이미 받은 것 뒤만 잇거나(flow · etfflow) 통째로 다시 받는다(나머지). flow는 마지막 5일을 늘 다시 받는다(장 끝 직후의 값은 잠정값). 한꺼번에 너무 많이 부르지 않는다(동시 4 ~ 6개).
투자자별 순매수의 확정값은 장이 끝난 뒤에야 나온다: 그날 판단에는 전날 값까지만 쓴다.
"""
import csv
import datetime
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import zoneinfo
from concurrent.futures import ThreadPoolExecutor

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
OUT = os.path.join(DATA, "newinfo")
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://m.stock.naver.com/"}
TODAY = datetime.date.today().strftime("%Y%m%d")
WORLD = ["EWY", "KORU", "SPY", "QQQ", "IWM", "SOXX", "SMH", "TQQQ", "SOXL", "XLK", "XLF", "XLE", "LIT", "KWEB", "ARKK", "HYG", "TLT", "GLD", "NVDA", "MU", "TSLA",
         "^VIX", "^VIX3M", "^VIX9D", "^TNX", "DX-Y.NYB", "CL=F", "HG=F", "ES=F", "NQ=F", "KRW=X", "JPY=X", "^N225", "^HSI", "^TWII", "000001.SS", "^STOXX50E", "BTC-USD"]
WORLD_H = ["ES=F", "NQ=F", "KRW=X", "JPY=X", "^N225", "^HSI", "^TWII", "000001.SS", "CL=F", "BTC-USD", "EWY", "SPY", "QQQ", "SOXX"]


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=8) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                return ""
            time.sleep(1.5 * (i + 1))


def save(kind, name, head, rows):
    d = os.path.join(OUT, kind)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name + ".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def etfs():
    J = json.load(open(os.path.join(DATA, "etf", "list.json"), encoding="utf-8"))
    L = J if isinstance(J, list) else J.get("items") or J.get("list")
    return sorted(L, key=lambda x: -(x.get("amount") or 0))


def run(f, items, n):
    t, ok, bad = time.time(), 0, []
    with ThreadPoolExecutor(n) as p:
        for it, r in zip(items, p.map(f, items)):
            ok += bool(r)
            if not r:
                bad.append(str(it["code"] if isinstance(it, dict) else it))
    print("받음 %d / %d, %.0f초%s" % (ok, len(items), time.time() - t, " · 못 받음 " + ",".join(bad[:15]) if bad else ""))
    return bad


def etfday(code):
    t = get("https://api.finance.naver.com/siseJson.naver?symbol=%s&requestType=1&startTime=20000101&endTime=%s&timeframe=day" % (code, TODAY))
    try:
        rows = json.loads(t.replace("'", '"').strip())[1:]
    except Exception:
        return 0
    rows = [r for r in rows if len(r) >= 7 and r[4] and r[1]]
    if datetime.datetime.now().strftime("%H%M") < "1540":
        rows = [r for r in rows if str(r[0]) < TODAY]
    p, old = os.path.join(OUT, "etfday", code + ".csv"), 0
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            old = sum(1 for _ in f) - 1
    if old > 0 and len(rows) < old - 3:                 # 빈 응답 · 받다가 끊긴 응답으로 받아 둔 일봉을 덮어쓰지 않는다('못 받음'에 들어간다)
        return 0
    save("etfday", code, ["date", "open", "high", "low", "close", "volume", "foreign_pct"], [r[:7] for r in rows])
    return len(rows)


def yahoo(sym, name, kind, interval, span, tz):
    t = get("https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=%s&%s&includePrePost=false" % (urllib.parse.quote(sym), interval, span))
    try:
        j = json.loads(t)["chart"]["result"][0]
        q, ts = j["indicators"]["quote"][0], j["timestamp"]
        zone = zoneinfo.ZoneInfo("Asia/Seoul" if tz == "kst" else j["meta"].get("exchangeTimezoneName") or "America/New_York")   # 봉마다 그때의 시차로(서머타임). 전에는 지금의 시차 하나를 써서 선물 · 환율의 여름 날짜가 하루 밀렸다(2026-12-22 고침)
    except Exception:
        return 0
    fmt = "%Y%m%d %H%M" if interval != "1d" else "%Y%m%d"
    rows = []
    for i, x in enumerate(ts):
        if q["close"][i] is None or q["open"][i] is None:
            continue
        d = datetime.datetime.fromtimestamp(x, zone).strftime(fmt)
        rows.append(d.split(" ") + [round(q[k][i], 6) if q[k][i] is not None else "" for k in ("open", "high", "low", "close")] + [q["volume"][i] or 0])
    old = os.path.join(OUT, kind, name + ".csv")
    if interval != "1d" and os.path.exists(old):                     # 야후는 최근 약 730거래일만 준다 → 받아 둔 옛 봉을 남기고 합친다
        have = {(r[0], r[1]): r for r in list(csv.reader(open(old, encoding="utf-8")))[1:]}
        have.update({(r[0], r[1]): r for r in rows})
        rows = [have[k] for k in sorted(have)]
    save(kind, name, (["date", "time"] if interval != "1d" else ["date"]) + ["open", "high", "low", "close", "volume"], rows)
    return len(rows)


num = lambda s: int(str(s).replace(",", "").replace("+", "") or 0)
REFRESH = int(os.environ.get("FLOW_REFRESH", "5"))               # flow: 마지막 며칠을 다시 받는다(0이면 없는 날만)


def flow(idx, start):
    p = os.path.join(OUT, "flow", idx + ".csv")
    old = {r[0]: r for r in list(csv.reader(open(p)))[1:]} if os.path.exists(p) else {}
    days = sorted({r["date"] if isinstance(r, dict) else r[0] for r in csv.DictReader(open(os.path.join(DATA, "long", "KOSDAQ.csv")))})
    # 없는 날 + 마지막 며칠은 늘 다시 받는다: 장 끝 직후(16시쯤)에 받은 값은 잠정값이라 저녁에 굳은 값과 다르다
    # (2026-12-23 선물 외국인 −3,911 → −5,017억 원. 팀 9가 찾음). 이어 받기만 하면 잠정값이 그대로 남는다.
    again = set([d for d in days if d >= start][-REFRESH:]) if REFRESH > 0 else set()
    want = [d for d in days if d >= start and (d not in old or d in again)]

    def one(d):
        try:
            j = json.loads(get("https://m.stock.naver.com/api/index/%s/trend?bizdate=%s" % (idx, d)))
            if j.get("bizdate") == d:
                old[d] = [d, num(j["personalValue"]), num(j["foreignValue"]), num(j["institutionalValue"])]
                return 1
        except Exception:
            pass
        return 0
    want = want[::-1]                                             # 가까운 날부터. 200일마다 저장해 중간에 끊겨도 잇는다. 한꺼번에 많이 부르면 서버가 막는다(동시 2개)
    for i in range(0, len(want), 200):
        run(one, want[i:i + 200], int(os.environ.get("THREADS", "2")))
        save("flow", idx, ["date", "person", "foreign", "inst"], [old[d] for d in sorted(old)])


def etfflow(code):
    out, end = {}, ""
    for _ in range(90):
        try:
            L = json.loads(get("https://m.stock.naver.com/api/stock/%s/trend?pageSize=60%s" % (code, "&bizdate=" + end if end else "")))
        except Exception:
            break
        new = [x for x in L if x["bizdate"] not in out]
        if not new:
            break
        for x in new:
            try:
                out[x["bizdate"]] = [x["bizdate"], num(x["foreignerPureBuyQuant"]), num(x["organPureBuyQuant"]), num(x["individualPureBuyQuant"]), num(x["accumulatedTradingVolume"])]
            except Exception:
                pass
        end = min(x["bizdate"] for x in L)
        if end < "20140101":
            break
    save("etfflow", code, ["date", "foreign", "inst", "person", "volume"], [out[d] for d in sorted(out)])
    return len(out)


def main():
    k = sys.argv[1]
    L = etfs()
    if k == "etfday":
        bad = run(lambda x: etfday(x["code"]), L, 6)
        if set(bad) & {"233740", "229200", "122630", "069500", "357870", "157450"} or len(bad) > max(5, len(L) // 50):
            sys.exit(1)                                 # 추천 구성이 읽는 종목을 못 받았다 → daily.sh가 끝에 알린다(| tail -1 뒤에서도 pipefail로 잡힌다)
    elif k == "hour":
        dom = [x["code"] for x in L if str(x.get("tab")) in ("1", "2", "3")][:260]
        run(lambda c: yahoo(c + ".KS", c, "hour", "1h", "range=730d", "kst"), dom, 4)
        for s, n in (("^KQ11", "KOSDAQ"), ("^KS11", "KOSPI"), ("^KS200", "KOSPI200")):
            print(n, yahoo(s, n, "hour", "1h", "range=730d", "kst"))
    elif k == "flow":
        flow(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "20100101")
    elif k == "etfflow":
        base = ["233740", "229200", "122630", "069500", "091160", "305720", "305540", "364980", "462330", "102110", "233160", "251340", "114800", "252670"]
        run(etfflow, base + [x["code"] for x in L if str(x.get("tab")) in ("1", "2", "3") and x["code"] not in base][:46], 5)
    elif k == "world":
        safe = lambda s: s.replace("^", "").replace("=", "_").replace("-", "_")
        run(lambda s: yahoo(s, safe(s), "world", "1d", "period1=0&period2=%d" % (time.time()), "local"), WORLD, 4)
        run(lambda s: yahoo(s, safe(s), "world_hour", "1h", "range=730d", "kst"), WORLD_H, 3)


if __name__ == "__main__":
    main()
