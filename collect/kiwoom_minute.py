#!/usr/bin/env python3
"""키움 분봉차트(ka10080)를 과거로 끝까지 받아 collect/data/kiwoom_min_<종목>.csv 로 저장한다.

키는 kiwoomcli setup으로 등록한 것을 쓴다(키움 공식 SDK 필요).
  uvx --from kwcli python collect/kiwoom_minute.py            KODEX 레버리지(122630)
  uvx --from kwcli python collect/kiwoom_minute.py 069500
  uvx --from kwcli python collect/kiwoom_minute.py 069500 --recent   이미 받은 파일이 있으면 그 뒤의 날만 받아 이어 붙인다(날마다 갱신할 때)
2026-12-17 실행: 1분봉 256거래일(2025-12-01 ~ 2026-12-16), 109화면, 약 1분. 수정주가를 쓰지 않는다(값이 날짜 사이에 끊길 수 있다).
"""
import csv
import os
import sys
import time

from kiwoom import KiwoomError, get_client
from kiwoom.core.errors import RateLimitError

import kiwoom_real

HERE = os.path.dirname(os.path.abspath(__file__))


def num(s):
    s = str(s or "").strip().lstrip("+-")
    return int(float(s)) if s else 0


def main():
    code = next((a for a in sys.argv[1:] if len(a) == 6 and a.isalnum()), "122630")       # 새로 상장한 종목은 번호에 글자가 섞여 있다(0193T0)
    path = os.path.join(HERE, "data", "kiwoom_min_%s.csv" % code)
    old = []
    if "--recent" in sys.argv and os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as f:
            old = [(r["tm"], int(r["o"]), int(r["h"]), int(r["l"]), int(r["c"]), int(r["v"])) for r in csv.DictReader(f)]
    last = max((r[0][:8] for r in old), default="")                                        # 이미 받은 마지막 날(그날은 다시 받아 덮어쓴다)
    kiwoom_real.need_real()                                                                # 모의 서버면 붙지 않는다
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
        if last and min(r[0][:8] for r in rows) < last:
            why = "이미 받은 날까지 옴"
            break
        c = r.continuation
        if not c.has_next or not c.next_key or c.next_key == key:
            why = "서버가 끝을 알림"
            break
        cont, key = "Y", c.next_key
        time.sleep(0.4)
    if not rows:
        sys.exit("받은 분봉이 없습니다: " + why)
    if old:                                                                                # 새로 받은 날은 새 것으로, 그 앞은 있던 것 그대로
        first = min(r[0][:8] for r in rows if r[0][:8] >= last) if any(r[0][:8] >= last for r in rows) else last
        rows = [r for r in old if r[0][:8] < first] + [r for r in rows if r[0][:8] >= first]
    rows.sort()
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tm", "o", "h", "l", "c", "v"])
        w.writerows(rows)
    days = sorted({r[0][:8] for r in rows})
    print("화면 %d개, 분봉 %d개, %d거래일 (%s ~ %s), 멈춘 이유: %s" % (pages, len(rows), len(days), days[0], days[-1], why))
    print(path)


if __name__ == "__main__":
    main()
