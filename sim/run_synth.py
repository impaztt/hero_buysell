#!/usr/bin/env python3
"""실제 틱이 없을 때: 네이버 1분봉으로 가상 틱을 만들어 같은 표를 낸다(참고용, 결론은 실제 틱으로 낸다).

사용(저장소 맨 위 폴더에서)
  python -m sim.run_synth                  KODEX 레버리지, 4·5·6칸, 가상 틱 한 벌(seed 0)
  python -m sim.run_synth --k 3 --seed 1   분봉 안 출렁임을 3배로 가정

네이버 분봉은 최근 며칠치(약 7거래일)만 나온다.
"""
import argparse
import collections
import datetime as dt
import json
import urllib.request

from . import grid_sim as G
from . import synth as S
from .run_real import print_tables

URL = "https://api.stock.naver.com/chart/domestic/item/%s/minute?startDateTime=%s0900&endDateTime=%s1600"


def minute_bars(code, days_back=20):
    """{날짜: [(HHMM, 시가, 고가, 저가, 종가)]} — 정규장 연속매매(09:00~15:19)만."""
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    u = URL % (code, (today - dt.timedelta(days=days_back)).strftime("%Y%m%d"), today.strftime("%Y%m%d"))
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        rows = json.loads(r.read().decode())
    days = collections.OrderedDict()
    for x in rows:
        t = x["localDateTime"]
        hm = int(t[8:12])
        v = (x["openPrice"], x["highPrice"], x["lowPrice"], x["currentPrice"])
        if 900 <= hm < 1520 and None not in v:
            days.setdefault(t[:8], []).append((hm,) + v)
    return days


def main():
    ap = argparse.ArgumentParser(description="1분봉 + 가상 틱으로 격자 매매 시뮬레이션(참고용)")
    ap.add_argument("--code", default="122630")
    ap.add_argument("--g", type=int, nargs="+", default=[4, 5, 6])
    ap.add_argument("--lots", type=int, default=100)
    ap.add_argument("--mult", type=float, default=1.0)
    ap.add_argument("--tick", type=int, default=G.TICK)
    ap.add_argument("--fee", type=float, default=G.FEE)
    ap.add_argument("--k", type=float, default=1.0, help="분봉 안 출렁임 배수(1 = 무작위 걸음)")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    days = minute_bars(a.code)
    days = {d: b for d, b in days.items() if len(b) >= 300}      # 분봉이 덜 찬 날(오늘 장중 등)은 뺀다
    if not days:
        raise SystemExit("쓸 수 있는 분봉이 없습니다.")
    print("자료: %s · 네이버 1분봉 %d거래일 (%s ~ %s) · 가상 틱 k=%s seed=%d" % (a.code, len(days), min(days), max(days), a.k, a.seed))
    paths = [S.day_path(b, a.tick, a.k, a.seed * 100 + i) for i, b in enumerate(days.values())]
    info = [(d, b[0][1], b[-1][4]) for d, b in days.items()]
    print_tables(paths, info, a)


if __name__ == "__main__":
    main()
