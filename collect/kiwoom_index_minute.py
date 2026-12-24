#!/usr/bin/env python3
"""키움 업종(지수) 분봉차트(ka20005)를 과거로 끝까지 받아 collect/data/kiwoom_idxmin_<업종코드>.csv 로 저장한다.

키는 kiwoomcli setup으로 등록한 것을 쓴다(키움 공식 SDK 필요).
  uvx --from kwcli python collect/kiwoom_index_minute.py          코스피 지수(001)
  uvx --from kwcli python collect/kiwoom_index_minute.py 101      코스닥 지수 (201 = 코스피200)
값은 지수 × 100인 정수다(서버가 그렇게 준다). 열: tm, o, h, l, c, v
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
    code = next((a for a in sys.argv[1:] if len(a) == 3 and a.isdigit()), "001")
    kiwoom_real.need_real()                                             # 모의 서버면 붙지 않는다
    client = get_client()
    rows, cont, key, pages, why = [], None, None, 0, "최대 화면 수"
    while pages < 400:
        try:
            r = client.fetch_page(api_id="ka20005", path="/api/dostk/chart", body={"inds_cd": code, "tic_scope": "1"}, cont_yn=cont, next_key=key)
        except RateLimitError:
            time.sleep(3)
            continue
        except (KiwoomError, OSError) as e:
            why = "%s: %s" % (type(e).__name__, e)
            break
        page = r.body.get("inds_min_pole_qry") or []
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
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    path = os.path.join(HERE, "data", "kiwoom_idxmin_%s.csv" % code)
    if os.path.exists(path):                                     # 있던 것과 합친다: 중간에 끊기거나 서버가 옛날 분을 더 주지 않아도 받아 둔 것이 사라지지 않게(2026-12-22 고침)
        with open(path, encoding="utf-8") as f:
            have = {r[0]: r for r in list(csv.reader(f))[1:]}
        have.update({r[0]: r for r in rows})
        rows = list(have.values())
    rows.sort(key=lambda r: r[0])
    with open(path + ".tmp", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tm", "o", "h", "l", "c", "v"])
        w.writerows(rows)
    os.replace(path + ".tmp", path)
    days = sorted({r[0][:8] for r in rows})
    print("화면 %d개, 분봉 %d개, %d거래일 (%s ~ %s), 멈춘 이유: %s" % (pages, len(rows), len(days), days[0], days[-1], why))
    print(path)


if __name__ == "__main__":
    main()
