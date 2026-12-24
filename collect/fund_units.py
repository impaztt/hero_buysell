"""레버리지 ETF의 날마다 순자산 재료(설정원본 · 기준가)를 공개 자료에서 받는다(팀 8 idea-struct 초안, 2026-12-23). 키 · 로그인 없음.

  국내  금융투자협회 전자공시 '기준가격 변동추이'(한 번에 3년까지) → collect/data/long/units_<종목>.csv
        열: date(협회 기준일자), nav(기준가격), taxbase(과표기준가격), units_mil(설정원본, 백만 원)
        좌수 = units_mil × 100(1좌 10,000원 기준), 순자산(원) ≈ units_mil × 1e6 × nav ÷ 10000.
        ※ 협회의 기준일자 T의 기준가격은 T 앞 거래일 장 끝의 값이다(233740: 협회 20151218 = 운용사 20151217의 10326.56).
          거래 날짜와 맞출 때 한 칸 당겨야 한다. 설정원본이 어느 날 장 끝의 좌수인지는 운용사 값(순자산총액)과 맞대어 확인하고 쓴다.
  일본  노무라 NEXT FUNDS 'ヒストリカルデータ' → collect/data/long/jp_<종목>.csv (원본 그대로: 순자산총액 · 좌수 · 기준가 · 선물 비율 · 설정/해지 좌수)

  python3 collect/fund_units.py            국내 여섯(코스닥150 2배 넷 + 1배 둘) + 일본 1570
  python3 collect/fund_units.py 233740     그 종목만
인버스 ETF는 받지 않는다(값으로만 쓰는 것도 사용자에게 먼저 묻기로 되어 있다).
"""
import csv
import datetime
import os
import re
import sys
import time
import urllib.request

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "collect", "data", "long")
URL = "https://dis.kofia.or.kr/proframeWeb/XMLSERVICES/"
UA = {"User-Agent": "Mozilla/5.0", "Content-Type": "text/xml; charset=utf-8"}
# 종목 → (협회 표준코드, 설정일). 표준코드는 협회의 펀드 검색(DISComFundSrchSO · search, 이름 '코스닥150')으로 2026-12-23에 확인
KR = {"233740": ("K55105B91912", "20151216"),   # 삼성KODEX코스닥150레버리지
      "233160": ("K55301B88376", "20151215"),   # 미래에셋TIGER코스닥150레버리지
      "278240": ("K55223BV8089", "20170830"),   # KB RISE 코스닥150선물레버리지
      "306530": ("K55232CD6984", "20180917"),   # NH-Amundi HANARO 코스닥150선물레버리지
      "229200": ("K55105B74603", "20150930"),   # 삼성KODEX코스닥150(1배, 지수 값 대용 · 견주기)
      "232080": ("K55301B84235", "20151111")}   # 미래에셋TIGER코스닥150(1배)
JP = {"1570": "https://www.nomura-am.co.jp/fund/etf/history/ETF_1570.csv"}
BODY = """<?xml version="1.0" encoding="utf-8"?>
<message><proframeHeader><pfmAppName>FS-DIS2</pfmAppName><pfmSvcName>DISFundStdPrcStutSO</pfmSvcName><pfmFnName>select</pfmFnName></proframeHeader>
<systemHeader></systemHeader><DISCondFuncDTO><tmpV30>%s</tmpV30><tmpV31>%s</tmpV31><tmpV10>0</tmpV10><tmpV12>%s</tmpV12></DISCondFuncDTO></message>"""


def post(body, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, body.encode("utf-8"), UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 + 2 * i)


def kofia(std, start, end):
    """[(기준일자, 기준가격, 과표기준가격, 설정원본 백만 원)] — start ~ end(3년 안)."""
    s = post(BODY % (start, end, std))
    rows = []
    for b in re.findall(r"<selectMeta>(.*?)</selectMeta>", s, flags=re.S):
        d = dict(re.findall(r"<(tmpV\d+)>([^<]*)</\1>", b))
        if re.fullmatch(r"\d{8}", d.get("tmpV1", "")) and d.get("tmpV2") and d.get("tmpV5") not in (None, ""):
            rows.append((d["tmpV1"], float(d["tmpV2"]), float(d.get("tmpV4") or 0), float(d["tmpV5"])))
    return rows


def fetch_kr(code):
    std, est = KR[code]
    today = datetime.date.today().strftime("%Y%m%d")
    got, a = {}, est
    while a <= today:
        b = min(today, "%04d%s" % (int(a[:4]) + 2, "1231"))           # 한 번에 3년 안
        for r in kofia(std, a, b):
            got[r[0]] = r
        a = "%04d0101" % (int(b[:4]) + 1)
        time.sleep(1.0)
    rows = [got[d] for d in sorted(got)]
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "units_%s.csv" % code), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "nav", "taxbase", "units_mil"])
        w.writerows(rows)
    return rows


def fetch_jp(code):
    with urllib.request.urlopen(urllib.request.Request(JP[code], headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        raw = r.read()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "jp_%s.csv" % code), "wb") as f:
        f.write(raw)
    return [ln for ln in raw.decode("shift_jis", "replace").splitlines() if re.match(r"\d{8},", ln)]


if __name__ == "__main__":
    want = sys.argv[1:] or list(KR) + list(JP)
    for c in want:
        if c in KR:
            R = fetch_kr(c)
            print("%s 국내 %d줄 %s ~ %s · 설정원본이 0인 줄 %d" % (c, len(R), R[0][0], R[-1][0], sum(1 for r in R if r[3] == 0)))
        elif c in JP:
            L = fetch_jp(c)
            print("%s 일본 %d줄 %s ~ %s" % (c, len(L), L[0][:8], L[-1][:8]))
        else:
            print("모르는 종목:", c)
