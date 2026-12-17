#!/usr/bin/env python3
"""키움 분봉차트(ka10080)를 과거로 끝까지 받아 collect/data/kiwoom_min_<종목>.csv 로 저장한다.

키는 kiwoomcli setup으로 등록한 것을 쓴다(키움 공식 SDK 필요).
  uvx --from kwcli python collect/kiwoom_minute.py            KODEX 레버리지(122630)
  uvx --from kwcli python collect/kiwoom_minute.py 069500
2026-12-17 실행: 1분봉 256거래일(2025-12-01 ~ 2026-12-16), 109화면, 약 1분. 수정주가를 쓰지 않는다(값이 날짜 사이에 끊길 수 있다).
"""
import csv
import os
import sys
import time

from kiwoom import KiwoomError, get_client
from kiwoom.core.errors import RateLimitError

HERE = os.path.dirname(os.path.abspath(__file__))


def num(s):
    s = str(s or "").strip().lstrip("+-")
    return int(float(s)) if s else 0


def main():
    code = next((a for a in sys.argv[1:] if len(a) == 6 and a.isdigit()), "122630")
    client = get_client()
    rows, cont, key, pages, why = [], None, None, 0, "최대 화면 수"
    while pages < 400:
        try:
            r = client.fetch_page(api_id="ka10080", path="/api/dostk/chart",
                                  body={"stk_cd": code, "tic_scope": "1", "upd_stkpc_tp": "0"}, cont_yn=cont, next_key=key)
        except RateLimitError:
            time.sleep(3)
            continue
        except (KiwoomError, OSError) as e:
            why = "%s: %s" % (type(e).__name__, e)
            break
        page = r.body.get("stk_min_pole_chart_qry") or []
        pages += 1
        if not page:
            why = "빈 화면"
            break
        rows += [(x["cntr_tm"], num(x["open_pric"]), num(x["high_pric"]), num(x["low_pric"]), num(x["cur_prc"]), num(x["trde_qty"])) for x in page]
        c = r.continuation
        if not c.has_next or not c.next_key or c.next_key == key:
            why = "서버가 끝을 알림"
            break
        cont, key = "Y", c.next_key
        time.sleep(0.4)
    if not rows:
        sys.exit("받은 분봉이 없습니다: " + why)
    rows.sort()
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    path = os.path.join(HERE, "data", "kiwoom_min_%s.csv" % code)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tm", "o", "h", "l", "c", "v"])
        w.writerows(rows)
    days = sorted({r[0][:8] for r in rows})
    print("화면 %d개, 분봉 %d개, %d거래일 (%s ~ %s), 멈춘 이유: %s" % (pages, len(rows), len(days), days[0], days[-1], why))
    print(path)


if __name__ == "__main__":
    main()
