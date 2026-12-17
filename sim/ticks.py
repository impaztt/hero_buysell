"""수집한 체결 파일(CSV)을 읽어 시뮬레이터용 자료로 바꾼다.

읽는 파일(collect/data 폴더, 같은 날짜가 여럿이면 위에서부터 우선)
  kiwoom_ticks_<종목>_<날짜>.csv   키움 과거 틱: time, price, qty
  ticks_<종목>_<날짜>.csv          한투 실시간 기록: STCK_CNTG_HOUR, STCK_PRPR, CNTG_VOL, ...
  today_<종목>_<날짜>.csv          한투 당일 체결 조회: time, price, qty, ...

정규장 연속매매(09:00:00 ~ 15:19:59) 체결만 쓴다. 15:20 이후는 종가 동시호가라 격자 매매가 불가능하다.
수능일처럼 장이 1시간 늦게 열리고 늦게 닫는 날(10:00 ~ 16:30, 예: 2026-11-19)은 16:19:59까지 쓴다(16시 이후 체결이 있으면 그런 날로 본다).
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
LATE_CLOSE = 162000              # 1시간 늦게 닫는 날의 CLOSE


def _num(s):
    return int(str(s).strip().lstrip("+-") or 0)


def load_file(path, tcol, pcol, qcol):
    """한 파일 → [(HHMMSS, 가격 원, 수량)] (정규장 연속매매만, 파일 순서 유지)."""
    raw = []
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            try:
                t, p, q = _num(r[tcol]), _num(r[pcol]), _num(r[qcol])
            except (KeyError, ValueError):
                continue
            if p > 0:
                raw.append((t, p, q))
    close = LATE_CLOSE if any(160000 <= t < 170000 for t, _, _ in raw) else CLOSE
    rows = [x for x in raw if OPEN <= x[0] < close]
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


MAX_JUMP = 0.03                  # 연속한 두 체결의 값 차이가 이보다 크면 자료가 깨진 날로 본다


def broken(rows):
    """연속한 두 체결이 MAX_JUMP 넘게 벌어진 곳의 수. 0이 아니면 그날 자료는 쓰지 않는다.

    키움 틱차트 2026-11-23 자료에 다음 날 체결이 섞여 있었다(값이 15% 뛴다). 실제 거래에서는 이런 건너뜀이 없다.
    """
    return sum(1 for (_, a, _), (_, b, _) in zip(rows, rows[1:]) if abs(b - a) > a * MAX_JUMP)


def to_levels(rows, tick):
    """체결가 열 → 칸 번호 열. 호가 단위에 맞지 않는 값(중간가 체결)은 빼고 그 개수를 같이 돌려준다."""
    bad = sum(1 for _, p, _ in rows if p % tick)
    return [p // tick for _, p, _ in rows if p % tick == 0], bad
