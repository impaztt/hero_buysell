"""수집한 체결 파일(CSV)을 읽어 시뮬레이터용 자료로 바꾼다.

읽는 파일(collect/data 폴더, 같은 날짜가 여럿이면 위에서부터 우선)
  kiwoom_ticks_<종목>_<날짜>.csv   키움 과거 틱: time, price, qty
  ticks_<종목>_<날짜>.csv          한투 실시간 기록: STCK_CNTG_HOUR, STCK_PRPR, CNTG_VOL, ...
  today_<종목>_<날짜>.csv          한투 당일 체결 조회: time, price, qty, ...

정규장 연속매매(09:00:00 ~ 15:19:59) 체결만 쓴다. 15:20 이후는 종가 동시호가라 격자 매매가 불가능하다.
"""
import csv
import glob
import os
import re

SOURCES = (                      # (파일 접두어, 시각 열, 가격 열, 수량 열)
    ("kiwoom_ticks", "time", "price", "qty"),
    ("ticks", "STCK_CNTG_HOUR", "STCK_PRPR", "CNTG_VOL"),
    ("today", "time", "price", "qty"),
)
OPEN, CLOSE = 90000, 152000      # HHMMSS, [OPEN, CLOSE)


def _num(s):
    return int(str(s).strip().lstrip("+-") or 0)


def load_file(path, tcol, pcol, qcol):
    """한 파일 → [(HHMMSS, 가격 원, 수량)] (정규장 연속매매만, 파일 순서 유지)."""
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            try:
                t, p, q = _num(r[tcol]), _num(r[pcol]), _num(r[qcol])
            except (KeyError, ValueError):
                continue
            if OPEN <= t < CLOSE and p > 0:
                rows.append((t, p, q))
    if rows and rows[0][0] > rows[-1][0]:      # 최신→과거 순서면 뒤집는다
        rows.reverse()
    return rows


def load_days(data_dir, code):
    """{날짜(YYYYMMDD): (출처, [(HHMMSS, 가격, 수량)])} — 날짜순."""
    days = {}
    for prefix, tcol, pcol, qcol in SOURCES:
        pat = re.compile(r"^%s_%s_(\d{8})\.csv$" % (re.escape(prefix), re.escape(code)))
        for path in sorted(glob.glob(os.path.join(data_dir, "%s_%s_*.csv" % (prefix, code)))):
            m = pat.match(os.path.basename(path))
            if not m or m.group(1) in days:
                continue
            rows = load_file(path, tcol, pcol, qcol)
            if rows:
                days[m.group(1)] = (prefix, rows)
    return dict(sorted(days.items()))


def to_levels(rows, tick):
    """체결가 열 → 칸 번호 열. 호가 단위에 맞지 않는 값이 있으면 그 개수도 돌려준다."""
    bad = sum(1 for _, p, _ in rows if p % tick)
    return [round(p / tick) for _, p, _ in rows], bad
