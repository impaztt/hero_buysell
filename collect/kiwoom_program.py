#!/usr/bin/env python3
"""프로그램매매(기관 · 외국인의 묶음 주문) 순매수를 받는다. 키움 ka90010(날마다, 2010년대 초부터) · ka90005(오늘의 1분 단위만 준다 → 날마다 쌓는다).

  uvx --from kwcli python collect/kiwoom_program.py          오늘의 1분 단위 + 날마다의 최근 100일을 이어 붙임(daily.sh가 부름)
  uvx --from kwcli python collect/kiwoom_program.py --all    날마다의 값을 있는 데까지

→ collect/data/newinfo/program/day_KOSPI.csv · day_KOSDAQ.csv(날, 지수, 차익 순매수, 비차익 순매수, 합; 백만 원)
  collect/data/newinfo/program/min_<KOSPI|KOSDAQ>_<날>.csv(시각, 베이시스, 지수, 차익 · 비차익 · 합의 그 시각까지 누적 순매수)
날마다의 값은 장이 끝난 뒤에 확정된다: 그날 판단에는 전날 값까지만 쓴다.
"""
import csv
import datetime
import os
import sys
import time

from kiwoom import get_client

import kiwoom_real

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "newinfo", "program")
MK = {"KOSPI": "P00101", "KOSDAQ": "P10102"}


def num(s):
    s = str(s or "0").replace(",", "")
    neg = s.startswith("-")
    v = s.lstrip("+-") or "0"
    return -float(v) if neg else float(v)


def page(c, api, body, cont=None, key=None):
    for i in range(5):
        try:
            r = c.fetch_page(api_id=api, path="/api/dostk/mrkcond", body=body, cont_yn=cont, next_key=key)
            time.sleep(0.3)
            return r
        except Exception:
            time.sleep(1.5 * (i + 1))
    raise SystemExit("키움 조회가 되지 않는다(%s)" % api)


def rows_of(r):
    return r.body.get("prm_trde_trnsn") or []


def daily(c, name, full):
    p = os.path.join(OUT, "day_%s.csv" % name)
    old = {r[0]: r for r in list(csv.reader(open(p)))[1:]} if os.path.exists(p) else {}
    end = datetime.date.today().strftime("%Y%m%d")
    for _ in range(60 if full else 1):
        L = rows_of(page(c, "ka90010", dict(date=end, amt_qty_tp="1", mrkt_tp=MK[name], min_tic_tp="1", stex_tp="1")))
        new = 0
        for x in L:
            d = x["cntr_tm"][:8]
            new += d not in old
            old[d] = [d, abs(num(x["kospi200"])), num(x["dfrt_trde_netprps"]), num(x["ndiffpro_trde_netprps"]), num(x["all_netprps"])]
        if not L or not new:
            break
        end = (datetime.datetime.strptime(min(x["cntr_tm"][:8] for x in L), "%Y%m%d") - datetime.timedelta(days=1)).strftime("%Y%m%d")
    with open(p, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "index", "arb", "nonarb", "all"]); w.writerows(old[d] for d in sorted(old))
    print(name, "날마다", len(old), min(old), max(old))


def minute(c, name):
    day, out, cont, key = datetime.date.today().strftime("%Y%m%d"), {}, None, None
    for _ in range(12):
        r = page(c, "ka90005", dict(date=day, amt_qty_tp="1", mrkt_tp=MK[name], min_tic_tp="1", stex_tp="1"), cont, key)
        for x in rows_of(r):
            out[x["cntr_tm"]] = [x["cntr_tm"], num(x["basis"]), abs(num(x["kospi200"])) / 100, num(x["dfrt_trde_netprps"]), num(x["ndiffpro_trde_netprps"]), num(x["all_netprps"])]
        k = r.continuation
        if not k.has_next or not k.next_key or k.next_key == key:
            break
        cont, key = "Y", k.next_key
    with open(os.path.join(OUT, "min_%s_%s.csv" % (name, day)), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["time", "basis", "index", "arb", "nonarb", "all"]); w.writerows(out[t] for t in sorted(out))
    print(name, "분 단위", len(out), min(out, default="-"), max(out, default="-"))


def main():
    os.makedirs(OUT, exist_ok=True)
    kiwoom_real.need_real()                                             # 모의 서버면 붙지 않는다
    c = get_client()
    for n in MK:
        minute(c, n)
        daily(c, n, "--all" in sys.argv)


if __name__ == "__main__":
    main()
