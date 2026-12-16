#!/usr/bin/env python3
"""키움 REST API 틱차트(ka10079)로 과거 틱이 며칠치 나오는지 확인하고, 나오는 만큼 파일로 받는다.

준비
  1) 키움 REST API(openapi.kiwoom.com) 사용 신청 → 지금 쓰는 PC의 공인 IP 등록 → 앱키·시크릿키 발급
  2) 이 파일 옆에 kiwoom_keys.txt 를 만들고 첫 줄에 앱키, 둘째 줄에 시크릿키를 적는다(남에게 보내지 않는다)
  3) 파이썬 3.9 이상(추가 설치 없음)

사용
  python kiwoom_tick_test.py              KODEX 레버리지(122630), 과거로 최대 30거래일
  python kiwoom_tick_test.py 122630 5     5거래일만
  도중에 Ctrl+C로 멈춰도 그때까지 받은 날은 저장된다.

결과
  data/kiwoom_ticks_<종목>_<날짜>.csv   체결 한 건당 한 줄: 시각, 체결가, 체결량
  kiwoom_tick_result.txt               며칠치가 나왔는지 요약(이 파일 내용을 알려 주면 된다)

요청 형식은 키움 REST API 명세(ka10079 주식틱차트조회요청, au10001 접근토큰 발급)를 따랐다.
"""
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://api.kiwoom.com"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
GAP = 0.5          # 요청 간격(초). 제한에 걸리면 스스로 늦춘다


def keys():
    ak, sk = os.environ.get("KIWOOM_APPKEY"), os.environ.get("KIWOOM_SECRETKEY")
    p = os.path.join(HERE, "kiwoom_keys.txt")
    if not (ak and sk) and os.path.exists(p):
        lines = [x.strip() for x in open(p, encoding="utf-8").read().splitlines() if x.strip()]
        if len(lines) >= 2:
            ak, sk = lines[0], lines[1]
    if not (ak and sk):
        sys.exit("앱키가 없습니다. 이 파일 옆에 kiwoom_keys.txt(첫 줄 앱키, 둘째 줄 시크릿키)를 만드세요.")
    return ak, sk


def call(path, body, headers):
    """POST 한 번. (본문 dict, 응답 헤더 dict)를 돌려준다. HTTP 오류도 본문을 읽어 돌려준다."""
    h = {"Content-Type": "application/json;charset=UTF-8"}
    h.update(headers)
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode() or "{}"), {k.lower(): v for k, v in r.headers.items()}, r.status
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            return json.loads(txt), {k.lower(): v for k, v in e.headers.items()}, e.code
        except Exception:  # noqa: BLE001
            return {"return_code": -1, "return_msg": txt[:300]}, {}, e.code


def num(s):
    """'+51225' '-51225' ' 51225' → 51225"""
    s = str(s or "").strip().lstrip("+-")
    return int(float(s)) if s else 0


def save_day(code, day, rows):
    os.makedirs(OUT, exist_ok=True)
    rows = sorted(rows, key=lambda r: r[0])     # 받은 순서는 최신 → 과거. 같은 초 안의 순서는 받은 순서의 역순으로 둔다
    p = os.path.join(OUT, "kiwoom_ticks_%s_%s.csv" % (code, day))
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time", "price", "qty"])
        for _, t, px, q in rows:
            w.writerow([t, px, q])
    return p


def main():
    args = sys.argv[1:]
    code = next((a for a in args if len(a) == 6 and a.isdigit()), "122630")
    max_days = next((int(a) for a in args if a.isdigit() and len(a) < 6), 30)
    ak, sk = keys()
    j, _, st = call("/oauth2/token", {"grant_type": "client_credentials", "appkey": ak, "secretkey": sk}, {})
    tok = j.get("token")
    if not tok:
        sys.exit("접근토큰 발급 실패(HTTP %s): %s\n → IP 등록과 앱키를 확인하세요." % (st, j.get("return_msg") or j))
    print("접근토큰 발급 완료. %s 틱차트를 과거로 받습니다(최대 %d거래일)." % (code, max_days))

    days = {}            # 날짜 → [(정렬키, 시각, 가격, 수량)]
    order = []           # 받은 날짜 순서(최신 → 과거)
    done = []            # 저장을 끝낸 날: (날짜, 건수, 수량합, 첫 시각, 끝 시각)
    cont, nkey, pages, seq, why, gap = "N", "", 0, 0, "", GAP
    page_size = None
    t0 = time.time()

    def flush(day):
        rows = days.pop(day)
        save_day(code, day, rows)
        ts = sorted(r[1] for r in rows)
        done.append((day, len(rows), sum(r[3] for r in rows), ts[0], ts[-1]))
        print("  %s 저장: %d건, 거래량 %s주, %s~%s" % (day, len(rows), format(done[-1][2], ","), ts[0], ts[-1]))

    try:
        while True:
            j, h, st = call("/api/dostk/chart", {"stk_cd": code, "tic_scope": "1", "upd_stkpc_tp": "0"},
                            {"authorization": "Bearer " + tok, "api-id": "ka10079", "cont-yn": cont, "next-key": nkey})
            rc = j.get("return_code")
            if st == 429 or rc == 5:            # 요청 제한: 늦추고 다시
                gap = min(gap * 1.5, 5.0)
                time.sleep(3)
                continue
            if rc not in (0, None) or st != 200:
                why = "서버 오류(HTTP %s, return_code %s): %s" % (st, rc, j.get("return_msg"))
                break
            page = j.get("stk_tic_chart_qry") or []
            pages += 1
            if page_size is None:
                page_size = len(page)
            if not page:
                why = "서버가 더 줄 데이터가 없다고 응답(빈 화면)"
                break
            for r in page:
                tm = str(r.get("cntr_tm") or "")
                if len(tm) < 14:
                    continue
                d, t = tm[:8], tm[8:14]
                if d not in days:
                    if order and order[-1] in days and d < order[-1]:
                        flush(order[-1])           # 더 과거 날짜로 넘어갔으니 앞 날짜는 끝난 것
                    days[d] = []
                    order.append(d)
                seq += 1
                days[d].append((t + "%012d" % (10 ** 11 - seq), t, num(r.get("cur_prc")), num(r.get("trde_qty"))))
            if len(done) >= max_days:
                why = "요청한 %d거래일을 다 받음(더 과거가 있을 수 있음 — 숫자를 키워 다시 실행)" % max_days
                break
            cont, nk = h.get("cont-yn", "N"), h.get("next-key", "")
            if cont != "Y" or not nk:
                why = "서버가 연속조회 끝을 알림(cont-yn=%s) — 여기가 조회 한계" % cont
                break
            if nk == nkey:
                why = "연속조회 키가 더 바뀌지 않음 — 여기가 조회 한계"
                break
            nkey = nk
            if pages % 50 == 0:
                cur = order[-1]
                print("  …%d화면, 지금 %s %s 부근 (%.0f초 경과)" % (pages, cur, min(r[1] for r in days[cur]), time.time() - t0))
            time.sleep(gap)
    except KeyboardInterrupt:
        why = "사용자가 멈춤"
    partial = ""
    for d in list(days):                 # 끝까지 못 받은 마지막 날(가장 과거)은 일부만 있을 수 있다
        if why.startswith("요청한") or why == "사용자가 멈춤":
            partial = d
            days.pop(d)
        else:
            flush(d)

    lines = ["키움 틱차트(ka10079) 과거 조회 확인 — 종목 %s" % code,
             "실행: %s · 화면 %d개(한 화면 %s건) · %.0f초" % (time.strftime("%Y-%m-%d %H:%M"), pages, page_size, time.time() - t0),
             "멈춘 이유: " + why]
    if done:
        ds = sorted(x[0] for x in done)
        lines.append("받은 날: %d거래일 (%s ~ %s)" % (len(done), ds[0], ds[-1]))
        lines.append("날짜      건수      거래량(주)    첫 체결  끝 체결")
        for d, n, q, a, b in sorted(done):
            lines.append("%s %8d %14s  %s  %s" % (d, n, format(q, ","), a, b))
        lines.append("※ 거래량 합이 그날 실제 거래량과 맞으면 빠진 체결이 없는 것입니다.")
    else:
        lines.append("받은 날 없음")
    if partial:
        lines.append("(%s 은 일부만 받아 저장하지 않음)" % partial)
    txt = "\n".join(lines)
    open(os.path.join(HERE, "kiwoom_tick_result.txt"), "w", encoding="utf-8").write(txt + "\n")
    print("\n" + txt)
    print("\n요약은 kiwoom_tick_result.txt, 틱 파일은 data 폴더에 있습니다.")


if __name__ == "__main__":
    main()
