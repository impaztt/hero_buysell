#!/usr/bin/env python3
"""키움 REST API 틱차트(ka10079)로 과거 틱이 며칠치 나오는지 확인하고, 나오는 만큼 파일로 받는다.

준비(둘 중 하나)
  가) 키움 공식 CLI — 키를 파일에 두지 않는다(권장)
      1) 키움 REST API(openapi.kiwoom.com) 사용 신청 → 앱키·시크릿키 발급
      2) 터미널에서 직접: kiwoomcli setup   (키는 OS 자격 증명 저장소에 들어간다)
      3) 실행: uvx --from kwcli python collect/kiwoom_tick_test.py
  나) 키 파일 — 파이썬 3.9 이상, 추가 설치 없음
      이 파일 옆에 kiwoom_keys.txt 를 만들고 첫 줄에 앱키, 둘째 줄에 시크릿키를 적는다(실전 키, 남에게 보내지 않는다)
      실행: python collect/kiwoom_tick_test.py

사용
  … kiwoom_tick_test.py              KODEX 레버리지(122630), 과거로 최대 30거래일
  … kiwoom_tick_test.py 122630 5     5거래일만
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

import kiwoom_real

BASE = "https://api.kiwoom.com"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
GAP = 0.5          # 요청 간격(초). 제한에 걸리면 스스로 늦춘다
WAIT = 3           # 제한에 걸렸을 때 쉬는 시간(초)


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


BODY = {"tic_scope": "1", "upd_stkpc_tp": "0"}      # 1틱, 수정주가 아님


def key_fetcher(code):
    """키 파일(또는 환경변수)로 직접 호출. 실전 서버."""
    ak, sk = keys()
    j, _, st = call("/oauth2/token", {"grant_type": "client_credentials", "appkey": ak, "secretkey": sk}, {})
    tok = j.get("token")
    if not tok:
        sys.exit("접근토큰 발급 실패(HTTP %s): %s\n → IP 등록과 앱키를 확인하세요." % (st, j.get("return_msg") or j))

    def fetch(cont, nkey):
        j, h, st = call("/api/dostk/chart", dict(BODY, stk_cd=code),
                        {"authorization": "Bearer " + tok, "api-id": "ka10079", "cont-yn": cont, "next-key": nkey})
        rc = j.get("return_code")
        if st == 429 or rc == 5:
            return "limit", [], "N", "", ""
        if rc not in (0, None) or st != 200:
            return "error", [], "N", "", "서버 오류(HTTP %s, return_code %s): %s" % (st, rc, j.get("return_msg"))
        return "ok", j.get("stk_tic_chart_qry") or [], h.get("cont-yn", "N"), h.get("next-key", ""), ""
    return fetch, "키 파일 · 실전 서버"


def sdk_fetcher(code):
    """kiwoomcli setup으로 등록한 키를 키움 공식 SDK로 쓴다. SDK가 없으면 None."""
    try:
        from kiwoom import KiwoomError, describe_selection, get_client
        from kiwoom.core.errors import RateLimitError
    except ImportError:
        return None
    try:
        sel = describe_selection()
        why = kiwoom_real.refusal(sel.mode)                                 # 모의 서버면 붙지 않는다(모의 키를 등록하면 현재 프로필이 모의로 바뀐다)
        if why:
            print("!! " + why, file=sys.stderr, flush=True)
            sys.exit(3)
        client = get_client()
    except Exception as e:  # noqa: BLE001
        sys.exit("등록된 키움 계좌가 없습니다: %s\n → 터미널에서 직접 kiwoomcli setup 을 실행하세요." % e)

    def fetch(cont, nkey):
        try:
            r = client.fetch_page(api_id="ka10079", path="/api/dostk/chart", body=dict(BODY, stk_cd=code),
                                  cont_yn=cont if nkey else None, next_key=nkey or None)
        except RateLimitError:
            return "limit", [], "N", "", ""
        except (KiwoomError, OSError) as e:
            return "error", [], "N", "", "%s: %s" % (type(e).__name__, e)
        c = r.continuation
        return "ok", r.body.get("stk_tic_chart_qry") or [], "Y" if c.has_next else "N", c.next_key or "", ""
    return fetch, "키움 CLI 등록 계좌(%s) · %s 서버" % (sel.profile or "-", "실전" if sel.mode == "real" else "모의")


def num(s):
    """'+51225' '-51225' ' 51225' → 51225"""
    s = str(s or "").strip().lstrip("+-")
    return int(float(s)) if s else 0


def hms(t):
    """'HHMMSS' → 초"""
    return int(t[:2]) * 3600 + int(t[2:4]) * 60 + int(t[4:6])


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
    fetch, via = sdk_fetcher(code) or key_fetcher(code)
    print("%s — %s 틱차트를 과거로 받습니다(최대 %d거래일)." % (via, code, max_days))
    collect(fetch, code, max_days, via)


def collect(fetch, code, max_days, via=""):
    """fetch(cont, nkey) → (상태 ok/limit/error, 화면 rows, cont-yn, next-key, 오류 문구)를 과거로 이어 부른다."""

    days = {}            # 날짜 → [(정렬키, 시각, 가격, 수량)]
    order = []           # 받은 날짜 순서(최신 → 과거)
    done = []            # 저장을 끝낸 날: (날짜, 건수, 수량합, 첫 시각, 끝 시각)
    cont, nkey, pages, seq, why, gap, limits = "N", "", 0, 0, "", GAP, 0
    page_size = None
    broken = {}          # 날짜 → 과거로 받는 중에 시각이 1분 넘게 미래로 되돌아간 횟수
    prev_tm = ""
    t0 = time.time()

    def flush(day):
        rows = days.pop(day)
        if day in broken:           # 서버가 다른 시간대의 체결을 섞어 보낸 날은 쓰지 않는다
            print("  %s 저장 안 함: 시각 순서가 어긋난 곳 %d군데(서버 자료 이상)" % (day, broken[day]))
            return
        save_day(code, day, rows)
        ts = sorted(r[1] for r in rows)
        done.append((day, len(rows), sum(r[3] for r in rows), ts[0], ts[-1]))
        print("  %s 저장: %d건, 거래량 %s주, %s~%s" % (day, len(rows), format(done[-1][2], ","), ts[0], ts[-1]))

    try:
        while True:
            status, page, c2, nk, msg = fetch(cont, nkey)
            if status == "limit":               # 요청 제한: 늦추고 다시
                limits += 1
                if limits > 20:
                    why = "요청 제한이 계속됨 — 잠시 뒤 다시 실행"
                    break
                gap = min(gap * 1.5, 5.0)
                time.sleep(WAIT)
                continue
            if status != "ok":
                why = msg
                break
            limits = 0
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
                if prev_tm[:8] == d and hms(t) - hms(prev_tm[8:14]) > 60:
                    broken[d] = broken.get(d, 0) + 1
                prev_tm = tm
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
            cont = c2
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
    at_end = why.startswith(("서버가", "연속조회"))      # 서버가 끝이라고 알린 경우만 마지막 날을 저장한다
    for d in list(days):                 # 그 밖에는 끝까지 못 받은 마지막 날(가장 과거)이 일부만 있을 수 있다
        if at_end:
            flush(d)
        else:
            partial = d
            days.pop(d)

    lines = ["키움 틱차트(ka10079) 과거 조회 확인 — 종목 %s · %s" % (code, via),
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
    for d in sorted(broken):
        lines.append("(%s 은 시각 순서가 어긋난 곳이 %d군데 — 서버 자료 이상으로 저장하지 않음)" % (d, broken[d]))
    txt = "\n".join(lines)
    with open(os.path.join(HERE, "kiwoom_tick_result.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    print("\n" + txt)
    print("\n요약은 kiwoom_tick_result.txt, 틱 파일은 data 폴더에 있습니다.")


if __name__ == "__main__":
    main()
