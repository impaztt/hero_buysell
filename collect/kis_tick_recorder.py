#!/usr/bin/env python3
"""한국투자증권 Open API로 KODEX 레버리지(122630)의 체결·호가를 기록한다.

준비
  1) 한국투자증권 계좌 + KIS Developers(apiportal.koreainvestment.com)에서 Open API 신청 → 앱키·앱시크릿 발급
  2) 파이썬 3.9 이상, `pip install websockets`
  3) 이 파일 옆에 kis_keys.txt 를 만들고 첫 줄에 앱키, 둘째 줄에 앱시크릿을 적는다(남에게 보내지 않는다)

사용
  python kis_tick_recorder.py            장중에 켜 두면 체결과 호가를 실시간으로 받아 적는다(15:40에 스스로 끝남)
  python kis_tick_recorder.py today      오늘 체결 내역을 장 마감 뒤 한꺼번에 받아 적는다(호가 잔량은 없음)
  python kis_tick_recorder.py 069500     다른 종목(끝에 today를 붙여도 됨)

만들어지는 파일(이 파일 옆 data 폴더)
  ticks_<종목>_<날짜>.csv   체결 한 건당 한 줄: 받은 시각, 체결 시각, 체결가, 체결량, 매수/매도 구분, 매도1·매수1 호가와 잔량 등
  book_<종목>_<날짜>.csv    호가가 바뀔 때마다 한 줄: 10단계 호가와 잔량
  today_<종목>_<날짜>.csv   today 모드: 체결 시각, 체결가, 체결량, 매도호가, 매수호가

접속 주소·요청 형식은 한국투자증권 공식 예제(github.com/koreainvestment/open-trading-api)를 따랐다.
"""
import asyncio
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
BASE = "https://openapi.koreainvestment.com:9443"
WS = "ws://ops.koreainvestment.com:21000/tryitout"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")

# 실시간 체결가(H0STCNT0) 항목 — 공식 예제 ccnl_krx.py
TICK_COLS = [
    "MKSC_SHRN_ISCD", "STCK_CNTG_HOUR", "STCK_PRPR", "PRDY_VRSS_SIGN", "PRDY_VRSS", "PRDY_CTRT", "WGHN_AVRG_STCK_PRC", "STCK_OPRC",
    "STCK_HGPR", "STCK_LWPR", "ASKP1", "BIDP1", "CNTG_VOL", "ACML_VOL", "ACML_TR_PBMN", "SELN_CNTG_CSNU", "SHNU_CNTG_CSNU", "NTBY_CNTG_CSNU",
    "CTTR", "SELN_CNTG_SMTN", "SHNU_CNTG_SMTN", "CCLD_DVSN", "SHNU_RATE", "PRDY_VOL_VRSS_ACML_VOL_RATE", "OPRC_HOUR", "OPRC_VRSS_PRPR_SIGN",
    "OPRC_VRSS_PRPR", "HGPR_HOUR", "HGPR_VRSS_PRPR_SIGN", "HGPR_VRSS_PRPR", "LWPR_HOUR", "LWPR_VRSS_PRPR_SIGN", "LWPR_VRSS_PRPR", "BSOP_DATE",
    "NEW_MKOP_CLS_CODE", "TRHT_YN", "ASKP_RSQN1", "BIDP_RSQN1", "TOTAL_ASKP_RSQN", "TOTAL_BIDP_RSQN", "VOL_TNRT",
    "PRDY_SMNS_HOUR_ACML_VOL", "PRDY_SMNS_HOUR_ACML_VOL_RATE", "HOUR_CLS_CODE", "MRKT_TRTM_CLS_CODE", "VI_STND_PRC",
]
# 파일에 남길 체결 항목(시뮬레이션에 쓰는 것만)
TICK_KEEP = ["STCK_CNTG_HOUR", "STCK_PRPR", "CNTG_VOL", "CCLD_DVSN", "ASKP1", "BIDP1", "ASKP_RSQN1", "BIDP_RSQN1",
             "TOTAL_ASKP_RSQN", "TOTAL_BIDP_RSQN", "ACML_VOL", "HOUR_CLS_CODE"]
# 실시간 호가(H0STASP0) 항목 — 공식 예제 asking_price_krx.py (앞 43개만 남긴다: 시각 + 10단계 호가·잔량)
BOOK_COLS = (["MKSC_SHRN_ISCD", "BSOP_HOUR", "HOUR_CLS_CODE"] + ["ASKP%d" % i for i in range(1, 11)] + ["BIDP%d" % i for i in range(1, 11)]
             + ["ASKP_RSQN%d" % i for i in range(1, 11)] + ["BIDP_RSQN%d" % i for i in range(1, 11)] + ["TOTAL_ASKP_RSQN", "TOTAL_BIDP_RSQN"])


def keys():
    ak, sk = os.environ.get("KIS_APPKEY"), os.environ.get("KIS_APPSECRET")
    p = os.path.join(HERE, "kis_keys.txt")
    if not (ak and sk) and os.path.exists(p):
        lines = [x.strip() for x in open(p, encoding="utf-8").read().splitlines() if x.strip()]
        if len(lines) >= 2:
            ak, sk = lines[0], lines[1]
    if not (ak and sk):
        sys.exit("앱키가 없습니다. 이 파일 옆에 kis_keys.txt(첫 줄 앱키, 둘째 줄 앱시크릿)를 만드세요.")
    return ak, sk


def post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Accept": "text/plain", "charset": "UTF-8"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def now():
    return dt.datetime.now(KST)


def parse(raw, counts):
    """실시간 메시지 한 개 → (tr_id, [행, …]). 행은 값 리스트. 데이터가 아니면 (None, [])."""
    if not raw or raw[0] not in "01":
        return None, []
    d = raw.split("|")
    if len(d) < 4:
        return None, []
    tr, n, f = d[1], int(d[2] or 1), d[3].split("^")
    per = len(f) // max(1, n)
    counts[tr] = per
    return tr, [f[i * per:(i + 1) * per] for i in range(n)]


async def realtime(code):
    import websockets
    ak, sk = keys()
    os.makedirs(OUT, exist_ok=True)
    day = now().strftime("%Y%m%d")
    tp, bp = os.path.join(OUT, "ticks_%s_%s.csv" % (code, day)), os.path.join(OUT, "book_%s_%s.csv" % (code, day))
    new_t, new_b = not os.path.exists(tp), not os.path.exists(bp)
    ft, fb = open(tp, "a", newline="", encoding="utf-8"), open(bp, "a", newline="", encoding="utf-8")
    wt, wb = csv.writer(ft), csv.writer(fb)
    if new_t:
        wt.writerow(["recv"] + TICK_KEEP)
    if new_b:
        wb.writerow(["recv"] + BOOK_COLS[1:])
    ti = [TICK_COLS.index(c) for c in TICK_KEEP]
    nt = nb = 0
    counts = {}
    last = time.time()
    end = now().replace(hour=15, minute=40, second=0, microsecond=0)
    while now() < end:
        try:
            approval = post("/oauth2/Approval", {"grant_type": "client_credentials", "appkey": ak, "secretkey": sk})["approval_key"]
            async with websockets.connect(WS, ping_interval=None) as ws:
                for tr in ("H0STCNT0", "H0STASP0"):
                    await ws.send(json.dumps({"header": {"approval_key": approval, "content-type": "utf-8", "tr_type": "1", "custtype": "P"},
                                              "body": {"input": {"tr_id": tr, "tr_key": code}}}))
                print(now().strftime("%H:%M:%S"), "접속, 기록 시작 →", tp)
                while now() < end:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=30)
                    except asyncio.TimeoutError:
                        continue
                    ts = now().strftime("%H:%M:%S.%f")[:-3]
                    tr, rows = parse(raw, counts)
                    if tr == "H0STCNT0":
                        for r in rows:
                            if len(r) > max(ti):
                                wt.writerow([ts] + [r[i] for i in ti]); nt += 1
                    elif tr == "H0STASP0":
                        for r in rows:
                            wb.writerow([ts] + r[1:len(BOOK_COLS)]); nb += 1
                    elif raw and raw[0] == "{":
                        j = json.loads(raw)
                        if j.get("header", {}).get("tr_id") == "PINGPONG":
                            await ws.send(raw)          # 서버 확인 신호는 그대로 돌려보낸다
                        else:
                            print(ts, "서버:", (j.get("body") or {}).get("msg1", raw[:120]))
                    if time.time() - last > 60:
                        ft.flush(); fb.flush(); last = time.time()
                        print(ts, "체결 %d건 · 호가 %d건" % (nt, nb))
        except Exception as e:  # noqa: BLE001
            print(now().strftime("%H:%M:%S"), "끊김, 5초 뒤 다시 접속:", type(e).__name__, str(e)[:100])
            ft.flush(); fb.flush()
            await asyncio.sleep(5)
    ft.close(); fb.close()
    print("끝. 체결 %d건 · 호가 %d건" % (nt, nb))


def token(ak, sk):
    """접근 토큰(하루 유효). 옆에 저장해 두고 다시 쓴다(발급할 때마다 알림이 오므로)."""
    p = os.path.join(HERE, "kis_token.json")
    if os.path.exists(p):
        j = json.load(open(p))
        if j.get("exp", 0) > time.time() + 600:
            return j["tok"]
    r = post("/oauth2/tokenP", {"grant_type": "client_credentials", "appkey": ak, "appsecret": sk})
    json.dump({"tok": r["access_token"], "exp": time.time() + int(r.get("expires_in", 80000))}, open(p, "w"))
    return r["access_token"]


def today(code):
    """오늘 체결 내역(주식현재가 당일시간대별체결, FHPST01060000)을 시각을 뒤로 밀며 끝까지 받는다."""
    ak, sk = keys()
    tok = token(ak, sk)
    os.makedirs(OUT, exist_ok=True)
    hdr = {"Content-Type": "application/json", "authorization": "Bearer " + tok, "appkey": ak, "appsecret": sk, "tr_id": "FHPST01060000", "custtype": "P"}
    PAGE = 30                 # 한 번에 오는 건수(처음 받은 화면 크기로 다시 맞춘다)
    rows, hour, full_same, calls = [], "160000", 0, 0
    while True:
        u = BASE + "/uapi/domestic-stock/v1/quotations/inquire-time-itemconclusion?FID_COND_MRKT_DIV_CODE=J&FID_INPUT_ISCD=%s&FID_INPUT_HOUR_1=%s" % (code, hour)
        for k in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers=hdr), timeout=20) as r:
                    j = json.loads(r.read().decode())
                break
            except Exception as e:  # noqa: BLE001
                if k == 3:
                    raise
                time.sleep(1 + k)
        calls += 1
        page = [x for x in (j.get("output2") or []) if x.get("stck_cntg_hour")]
        if not page:
            break
        if calls == 1:
            PAGE = len(page)
        seen_at = sum(1 for x in rows if x["stck_cntg_hour"] == hour)      # 이 시각에서 이미 받은 건수
        # 화면은 최신 → 과거 순서. 이 시각에서 이미 받은 건은 건너뛰고, 그보다 앞선 시각의 건을 잇는다
        rows += [x for x in page if x["stck_cntg_hour"] == hour][seen_at:] + [x for x in page if x["stck_cntg_hour"] < hour]
        oldest = page[-1]["stck_cntg_hour"]
        if oldest == hour:        # 화면이 전부 같은 초 — 그 초에 더 있어도 받을 방법이 없다. 1초 앞으로 넘어간다
            if len(page) >= PAGE:
                full_same += 1
            t = dt.datetime.strptime(hour, "%H%M%S") - dt.timedelta(seconds=1)
            hour = t.strftime("%H%M%S")
        else:
            hour = oldest
        if hour < "085900":
            break
        if calls % 200 == 0:
            print("  %s까지 %d건" % (hour, len(rows)))
        time.sleep(0.08)
    rows.reverse()
    day = now().strftime("%Y%m%d")
    p = os.path.join(OUT, "today_%s_%s.csv" % (code, day))
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["time", "price", "qty", "ask", "bid", "acml_vol"])
        for x in rows:
            w.writerow([x.get("stck_cntg_hour"), x.get("stck_pbpr"), x.get("cnqn"), x.get("askp"), x.get("bidp"), x.get("acml_vol")])
    print("끝. %d건 → %s (요청 %d회)" % (len(rows), p, calls))
    if full_same:
        print("주의: 한 화면이 같은 초로 꽉 찬 경우가 %d번 있었습니다. 그 초의 체결 일부가 빠졌을 수 있습니다(누적 거래량 acml_vol로 확인 가능)." % full_same)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    code = next((a for a in args if a.isdigit() and len(a) == 6), "122630")
    if "today" in args:
        today(code)
    else:
        asyncio.run(realtime(code))
