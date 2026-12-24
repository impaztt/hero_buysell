#!/usr/bin/env python3
"""자료 점검(날마다, 주문 없음 · 판정에 안 씀): 추천 구성이 읽는 파일이 새것인지, 같은 것을 담은 파일끼리 맞는지, 지난 값이 바뀌었는지.

  python3 -m sim.datacheck             받아 둔 파일만으로(인터넷 없음, 3초쯤). '확인 필요'가 있으면 끝날 때 1을 돌려준다(daily.sh의 올가미가 잡는다)
  python3 -m sim.datacheck --net       Cboe 공식 VIX를 받아 collect/data/ref/VIX_cboe.csv에 두고 맞댄다(공개 파일, 키 없음)
  python3 -m sim.datacheck --no-save   지난 값 지문(collect/data/datacheck_state.json)을 고치지 않는다(sim.verify의 V4가 이렇게 부른다)

왜 필요한가(팀 8 자료 점검): 추천 구성 계산(sim/day_strats/t5_e3_size.py)은 파일의 마지막 날을 서로 맞대지 않는다.
  판단 값이 없는 날은 조용히 '쉰다', 지수 줄이 없는 날은 조용히 '밤 아님', VIX가 하루 옛것이면 조용히 앞의 값으로 판정한다.
  받기는 날마다 전부 다시 받아 덮어쓰므로(collect/naver_etf.py --all · newinfo.py etfday) 네이버가 지난 값을 고치면 저장된 값도 말없이 바뀐다.

보는 것
  D1 마지막 날: 판단 값 · 추천 구성의 일봉 · 지수 · VIX(간밤 미국 장까지) · 환율 · 해마다의 기준
  D2 값의 꼴: 순서 · 겹침 · 0 이하 · 고가 < 저가 · 하루에 크게 튄 줄
  D3 같은 것끼리: etf/ · newinfo/etfday/ · long/ 의 같은 종목, 키움 1분봉으로 만든 시가 · 종가 대 일봉(분배락 보정의 계단), 지수 1분봉 대 지수 일봉
  D4 VIX: 야후(long/) 대 Cboe 공식(있으면) · 문턱 20 근처에서 밤 판정이 걸린 날
  D5 지난 값이 바뀌었는가: 어제 남긴 지문과 맞댐(줄 수가 줄었는가, 옛 줄이 한 비율로 고쳐졌는가, 지난 날의 판단 값 · 판정이 바뀌었는가)
  D6 참고: 시험대 캐시가 낡았는가, 해외 자료(newinfo/world)의 끝나지 않은 줄 · 휴장일 줄
"""
import bisect
import csv
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "collect", "data")
STATE = "datacheck_state.json"
CBOE_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
KEY = ("233740", "229200", "357870", "122630", "069500")          # 추천 구성(일반 233740 · 퇴직연금 229200 · CD 357870)과 판단 종목 · 장기 표
RAW = ("233740", "122630")                                        # 분배금이 없어 네이버 일봉이 실제 값이어야 하는 종목(판단 재료)
JUMP = {"233740": 60.0, "122630": 60.0}                           # 하루에 이보다 크게 튀면 자료를 의심(2배 종목은 60%, 나머지 30%)
VIX_GATE, VIX_NEAR = 20.0, 0.5


# ---------------------------------------------------------------- 뉴욕 증시 달력(표 없이 셈한다)
def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    return dt.date(y, (h + m - 7 * n + 114) // 31, (h + m - 7 * n + 114) % 31 + 1)


def _nth(y, mo, wd, n):
    """그 달의 n번째 wd 요일(n = -1이면 마지막)"""
    if n > 0:
        d = dt.date(y, mo, 1)
        return d + dt.timedelta(days=(wd - d.weekday()) % 7 + 7 * (n - 1))
    d = dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - wd) % 7)


def nyse_holidays(y):
    """그해 뉴욕 증시가 평일에 쉬는 날(정해진 휴장일만. 국장일 같은 갑작스러운 휴장은 모른다) → {YYYYMMDD}"""
    out = [_nth(y, 1, 0, 3), _nth(y, 2, 0, 3), _easter(y) - dt.timedelta(days=2), _nth(y, 5, 0, -1), _nth(y, 9, 0, 1), _nth(y, 11, 3, 4)]
    fixed = [dt.date(y, 1, 1), dt.date(y, 7, 4), dt.date(y, 12, 25)] + ([dt.date(y, 6, 19)] if y >= 2022 else [])
    for d in fixed:
        if d.weekday() == 5:
            if (d.month, d.day) != (1, 1):                        # 1월 1일이 토요일이면 앞의 금요일(12월 31일)에 쉬지 않는다
                out.append(d - dt.timedelta(days=1))
        elif d.weekday() == 6:
            out.append(d + dt.timedelta(days=1))
        else:
            out.append(d)
    return {d.strftime("%Y%m%d") for d in out if d.year == y and d.weekday() < 5}


def us_last(day):
    """한국 날 day의 아침에 끝나 있어야 할 가장 최근 미국 장의 날짜(sim/fastpup.py의 us_last와 같은 뜻, 표 없이)"""
    d = dt.date(int(day[:4]), int(day[4:6]), int(day[6:]))
    while True:
        d -= dt.timedelta(days=1)
        if d.weekday() < 5 and d.strftime("%Y%m%d") not in nyse_holidays(d.year):
            return d.strftime("%Y%m%d")


# ---------------------------------------------------------------- 읽기
def jload(p):
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def rows(path, cols=("o", "h", "l", "c")):
    """CSV → [(날짜, 값…)] (파일 순서 그대로). 없는 파일은 []"""
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                out.append((r["date"],) + tuple(float(r[k]) for k in cols))
            except (KeyError, ValueError, TypeError):
                out.append((r.get("date", "?"),) + tuple(float("nan") for _ in cols))
    return out


def etfday(data, code):
    return rows(os.path.join(data, "newinfo", "etfday", code + ".csv"), ("open", "high", "low", "close"))


def minute_days(path):
    """키움 1분봉 → {날: (첫 봉 시각, 첫 봉 시가, 종가 단일가 봉의 종가 또는 마지막 봉의 종가, 마지막 봉 시각)}. 종가 단일가 = 16:30 봉(늦게 닫는 날) 또는 15:30 봉"""
    out, cur, first, last, auc = {}, None, None, None, None

    def flush():
        if cur:
            out[cur] = (first[0], first[1], (auc or last)[1], last[0])
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d, t = r["tm"][:8], r["tm"][8:12]
            if d != cur:
                flush()
                cur, first, auc = d, (t, float(r["o"])), None
            last = (t, float(r["c"]))
            if t in ("1530", "1630"):
                auc = (t, float(r["c"]))
    flush()
    return out


def steps(ratio, tol=3e-4):
    """날짜순 [(날, 비율)] → 비율이 한 값으로 이어지는 구간 [(첫 날, 마지막 날, 가운데 값, 날 수)]. tol보다 크게 바뀌면 새 구간(분배락 보정의 계단)"""
    seg = []
    for d, r in ratio:
        if seg and abs(r / seg[-1][2] - 1) <= tol:
            a, _, m, n = seg[-1]
            seg[-1] = (a, d, m, n + 1)
        else:
            seg.append((d, d, r, 1))
    return seg


# ---------------------------------------------------------------- 점검
class Report:
    def __init__(self):
        self.lines, self.bad = [], 0

    def ok(self, s):
        self.lines.append("  통과  " + s)

    def note(self, s):
        self.lines.append("  참고  " + s)

    def fail(self, s):
        self.bad += 1
        self.lines.append("★ 확인  " + s)


def d1_fresh(data, R):
    kq = rows(os.path.join(data, "long", "KOSDAQ.csv"))
    if not kq:
        R.fail("D1 long/KOSDAQ.csv가 없음")
        return None
    L = kq[-1][0]
    last = {"long/KOSDAQ": L}
    for n in ("KOSPI", "233740", "229200"):
        r = rows(os.path.join(data, "long", n + ".csv"))
        last["long/" + n] = r[-1][0] if r else "없음"
    r = rows(os.path.join(data, "etf", "233740.csv"))
    last["etf/233740"] = r[-1][0] if r else "없음"
    for c in ("233740", "229200", "357870"):
        r = etfday(data, c)
        last["etfday/" + c] = r[-1][0] if r else "없음"
    P = jload(os.path.join(data, "pup_233740.json"))
    pd_ = sorted(d for d in P if P[d].get("pup2") is not None)
    last["판단 값"] = pd_[-1] if pd_ else "없음"
    off = {k: v for k, v in last.items() if v != L}
    (R.fail if off else R.ok)("D1 국내 자료의 마지막 날 %s%s" % (L, " — 다른 것: %s (추천 구성 계산은 빠진 날을 말없이 '쉰다'로 둔다)" % off if off else " (판단 값 · 추천 구성의 일봉 · 지수 %d개 모두)" % len(last)))
    # 판단 값이 없는 거래일(2019 ~)
    ed = [x[0] for x in etfday(data, "233740") if x[0] >= "20190102"]
    miss = [d for d in ed if d not in P or P[d].get("pup2") is None]
    (R.fail if miss else R.ok)("D1 2019년부터 233740 거래일 %d일 가운데 판단 값이 없는 날 %d%s" % (len(ed), len(miss), " " + str(miss[-5:]) if miss else ""))
    kd = {x[0] for x in kq}
    miss = [d for d in ed if d not in kd]
    (R.fail if miss else R.ok)("D1 그 가운데 코스닥 지수 줄이 없는 날 %d%s" % (len(miss), " " + str(miss[-5:]) if miss else ""))
    # 미국: 마지막 한국 날의 밤 판정이 쓰는 VIX 줄 = us_last(L)
    need = us_last(L)
    for n, must in (("VIX", True), ("SPX", False), ("NASDAQ", False), ("SOX", False)):
        r = rows(os.path.join(data, "long", n + ".csv"))
        have = r[-1][0] if r else "없음"
        if have < need or have == "없음":
            (R.fail if must else R.note)("D1 long/%s 가 %s까지(한국 %s의 판정에는 %s 장이 있어야 함)%s" % (n, have, L, need, " — 밤 판정이 하루 앞의 VIX로 돈다" if must else ""))
        elif must:
            R.ok("D1 long/VIX 가 %s까지(한국 %s의 밤 판정이 쓰는 줄 %s 있음)" % (have, L, need))
    fx = rows(os.path.join(data, "long", "USDKRW.csv"), ("c",))
    if not fx or fx[-1][0] < L:
        R.note("D1 long/USDKRW 가 %s까지(국내는 %s)" % (fx[-1][0] if fx else "없음", L))
    elif fx[-1][0] == L:
        R.note("D1 long/USDKRW 의 마지막 줄 %s %.1f 은 임시 값일 수 있다(서울 환율은 다음 날 02시에 끝난다. 판단은 다음 날 아침에 다시 받은 값을 쓴다)" % (L, fx[-1][1]))
    yrs = sorted((jload(os.path.join(data, "rethink.json")).get("params") or {}).get("B") or {})
    y, nxt = L[:4], str(int(L[:4]) + 1)
    if y not in yrs:
        R.fail("D1 rethink.json에 %s년 기준이 없음(있는 해 %s)" % (y, yrs))
    elif L[4:6] == "12" and nxt not in yrs:
        R.note("D1 rethink.json에 다음 해(%s) 기준이 아직 없음" % nxt)
    return L


def d2_sane(data, R):
    files = [("long/" + n, rows(os.path.join(data, "long", n + ".csv")), 30.0) for n in ("KOSPI", "KOSDAQ", "SPX", "NASDAQ", "SOX")]
    files += [("long/VIX", rows(os.path.join(data, "long", "VIX.csv")), 1e9)]
    files += [("etfday/" + c, etfday(data, c), JUMP.get(c, 30.0)) for c in KEY]
    bad, n = [], 0
    for name, rs, jump in files:
        prev_d, prev_c, seen = "", None, set()
        for r in rs:
            d, o, h, lo, c = r
            if d < "20040101":                                    # 1990년대 지수 줄은 원래 이상한 값이 있다. 계산은 2004년부터만 쓴다
                prev_d, prev_c = d, c
                continue
            n += 1
            why = ("겹침" if d in seen else "순서" if d <= prev_d else "빈 값" if any(x != x for x in (o, h, lo, c)) else "0 이하" if min(o, h, lo, c) <= 0
                   else "고가 < 저가" if h < lo else "튐 %+.0f%%" % ((c / prev_c - 1) * 100) if prev_c and abs(c / prev_c - 1) * 100 > jump else "")
            if why:
                bad.append("%s %s %s" % (name, d, why))
            seen.add(d)
            prev_d, prev_c = d, c
    (R.fail if bad else R.ok)("D2 값의 꼴(순서 · 겹침 · 0 이하 · 고가 < 저가 · 큰 튐): %d줄 가운데 이상 %d%s" % (n, len(bad), " " + str(bad[:6]) if bad else ""))


def d3_same(data, R):
    # (1) 같은 종목을 담은 세 파일
    dif, tot = [], 0
    for c in KEY:
        A = {x[0]: x[1:] for x in rows(os.path.join(data, "etf", c + ".csv"))}
        B = {x[0]: x[1:] for x in etfday(data, c)}
        C = {x[0]: x[1:] for x in rows(os.path.join(data, "long", c + ".csv"))}
        for X, Y, nm in ((A, B, "etf≠etfday"), (A, C, "etf≠long"), (B, C, "etfday≠long")):
            ds = [d for d in X if d in Y]
            tot += len(ds)
            bad = [d for d in ds if any(abs(a - b) > 1e-6 for a, b in zip(X[d], Y[d]))]
            if bad:
                dif.append("%s %s %d일(%s ~ %s)" % (c, nm, len(bad), bad[0], bad[-1]))
    (R.fail if dif else R.ok)("D3 같은 종목의 세 파일(etf · newinfo/etfday · long) %d줄 맞댐: 다른 것 %s" % (tot, dif or "없음"))
    # (2) 키움 1분봉(실제 값) 대 네이버 일봉: 분배락 보정의 계단과 그 밖의 어긋남
    for c in KEY:
        M = minute_days(os.path.join(data, "kiwoom_min_%s.csv" % c))
        E = {x[0]: x[1:] for x in etfday(data, c)}
        ds = sorted(d for d in M if d in E)
        if len(ds) < 20:
            continue
        ro = [(d, E[d][0] / M[d][1]) for d in ds if M[d][0] in ("0900", "1000")]          # 시가 단일가가 제때 끝난 날만(늦게 열린 날의 첫 봉은 그대로 시가다)
        rc = [(d, E[d][3] / M[d][2]) for d in ds]
        seg = steps(rc)
        # 구간의 값에서 벗어난 날(시가 · 종가 따로): 보정 반올림(0.03%)보다 크게 다르면 자료가 다른 것
        segof = lambda d: next(s for s in seg if s[0] <= d <= s[1])[2]
        odd = sorted({d for d, r in ro + rc if abs(r / segof(d) - 1) > 5e-4})
        cuts = ["%s %+.3f%%" % (b[0], (b[2] / a[2] - 1) * 100) for a, b in zip(seg, seg[1:])]
        tail = seg[-1][2]
        msg = "D3 %s 일봉 ÷ 1분봉(%s ~ %s, %d일): " % (c, ds[0], ds[-1], len(ds))
        if c in RAW and (len(seg) > 1 or abs(tail - 1) > 1e-6 or odd):
            R.fail(msg + "판단 종목인데 일봉이 실제 값과 다름 — 계단 %s · 마지막 구간 %.5f · 어긋난 날 %s (분배락이 생겼으면 판단 값의 간격 · 전날 종가 맞대기(0.3%%)를 다시 본다)" % (cuts, tail, odd[:5]))
        elif abs(tail - 1) > 1e-6 or odd:
            R.fail(msg + "마지막 구간이 %.5f(1이어야 함) · 어긋난 날 %s" % (tail, odd[:5]))
        else:
            (R.note if cuts else R.ok)(msg + ("분배락 보정 %d번 %s — 그 앞의 일봉은 고친 값(실제 값 × %.5f ~)" % (len(cuts), cuts[-4:], seg[0][2]) if cuts else "모두 같음(실제 값)"))
    # (3) 지수 1분봉 대 지수 일봉(지수 분봉은 100배)
    for code, name in (("101", "KOSDAQ"), ("001", "KOSPI")):
        M = minute_days(os.path.join(data, "kiwoom_idxmin_%s.csv" % code))
        E = {x[0]: x[1:] for x in rows(os.path.join(data, "long", name + ".csv"))}
        ds = sorted(d for d in M if d in E)
        if len(ds) < 20:
            continue
        # 지수의 마지막 값은 15:30 봉이 아니라 그날 마지막 봉(15:31 ~ 15:33)에 온다
        with open(os.path.join(data, "kiwoom_idxmin_%s.csv" % code), encoding="utf-8") as f:
            lastc = {}
            for r in csv.DictReader(f):
                lastc[r["tm"][:8]] = float(r["c"])
        bad = [d for d in ds if abs(M[d][1] / 100 - E[d][0]) > 0.011 or abs(lastc[d] / 100 - E[d][3]) > 0.011]
        (R.fail if bad else R.ok)("D3 %s 지수 1분봉의 첫 값 · 마지막 값 = 지수 일봉의 시가 · 종가: %d일 가운데 다른 날 %d%s" % (name, len(ds), len(bad), " " + str(bad[:5]) if bad else ""))


def d4_vix(data, R, L):
    V = {x[0]: x[4] for x in rows(os.path.join(data, "long", "VIX.csv"))}
    if not V:
        return
    p = os.path.join(data, "ref", "VIX_cboe.csv")
    if os.path.exists(p):
        C = {}
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                m, d, y = r["DATE"].split("/")
                C[y + m + d] = float(r["CLOSE"])
        ds = sorted(d for d in V if d in C and d >= "20190101")
        dif = [(d, round(V[d], 2), C[d]) for d in ds if abs(V[d] - C[d]) > 0.011]
        flip = [x for x in dif if (x[1] >= VIX_GATE) != (x[2] >= VIX_GATE)]
        msg = "D4 VIX 야후(long/) 대 Cboe 공식(%s까지): 2019년부터 %d일 가운데 0.01 넘게 다른 날 %d%s" % (max(C), len(ds), len(dif), " " + str(dif[-4:]) if dif else "")
        if flip:
            R.fail(msg + " · 문턱 %.0f을 사이에 둔 날 %s → collect/naver_index.py의 VIX_FIX에 Cboe 값을 넣는다" % (VIX_GATE, flip))
        elif max(C) < us_last(L):
            R.note(msg + " · Cboe 파일이 옛것(--net으로 다시 받는다)")
        else:
            (R.note if dif else R.ok)(msg)
    else:
        R.note("D4 Cboe 공식 VIX 파일이 없음(python3 -m sim.datacheck --net). 야후 VIX는 2026-02-06처럼 틀린 줄이 있었다")
    # 문턱 근처에서 밤 판정이 걸린 날(최근 250거래일): 코스닥이 기준만큼 빠진 날인데 VIX가 20 ± 0.5
    kq = rows(os.path.join(data, "long", "KOSDAQ.csv"))
    vk = sorted(V)
    near = []
    for j in range(max(6, len(kq) - 250), len(kq)):
        d = kq[j][0]
        rng = sum((kq[i][2] - kq[i][3]) / kq[i][1] for i in range(j - 5, j)) / 5
        i = bisect.bisect_left(vk, d) - 1
        if i >= 0 and kq[j][4] / kq[j - 1][4] - 1 < -0.8 * rng and abs(V[vk[i]] - VIX_GATE) <= VIX_NEAR:
            near.append("%s VIX(%s) %.2f" % (d, vk[i], V[vk[i]]))
    (R.note if near else R.ok)("D4 최근 250거래일에 코스닥이 기준만큼 빠졌는데 VIX가 %.0f ± %.1f 이던 날 %d%s" % (VIX_GATE, VIX_NEAR, len(near), " " + str(near) + " — 출처에 따라 밤 판정이 갈릴 수 있다" if near else ""))


def _finger(rs):
    """지문: 줄 수 · 첫 날 · 고른 줄 17개(고르게 12 + 마지막 5)의 값"""
    idx = sorted(set([i * (len(rs) - 1) // 11 for i in range(12)] + list(range(max(0, len(rs) - 5), len(rs))))) if rs else []
    return {"n": len(rs), "first": rs[0][0] if rs else None, "last": rs[-1][0] if rs else None, "a": {rs[i][0]: list(rs[i][1:]) for i in idx}}


def _go(v, prm):
    """새 기본 판정(sim.rethink.go_b와 같은 식): 오를 가능성 ≥ a 또는 간격 ÷ 하루 폭 ≥ g"""
    if not prm or v[0] is None:
        return False
    return v[0] >= prm["a"] or (v[1] / v[2] if v[2] else 0.0) >= prm.get("g", 1e9)


def d5_pup(data, R, old):
    """지난 날의 판단 값이 어제와 같은가. 판단 값은 날마다 네이버를 통째로 다시 받아 모든 날을 다시 계산하므로, 네이버가 옛 줄을 고치면 지난 판정이 말없이 바뀐다."""
    P = jload(os.path.join(data, "pup_233740.json"))
    prm = (jload(os.path.join(data, "rethink.json")).get("params") or {}).get("B") or {}
    cur = {d: [v.get("pup2"), v.get("gap") or 0.0, v.get("vol5") or 0.0] for d, v in P.items() if d >= "20190101"}
    was = (old.get("pup") or {})
    if was:
        last = max(was)
        def moved(a, b):                                          # 저장은 소수 넷째 자리
            return (a is None) != (b is None) or (a is not None and abs(a - b) > 5e-5)
        ch = sorted(d for d in was if d != last and d in cur and moved(was[d][0], cur[d][0]))      # 마지막 날은 뺀다(장중에 만든 값일 수 있다)
        gone = sorted(d for d in was if d not in cur)
        flips = [d for d in ch if _go(was[d], prm.get(d[:4])) != _go(cur[d], prm.get(d[:4]))]
        if gone:
            R.fail("D5 판단 값 파일에서 어제 있던 날이 사라짐: %d일 %s" % (len(gone), gone[-5:]))
        elif ch:
            big = max(abs((was[d][0] or 0) - (cur[d][0] or 0)) for d in ch)
            R.fail("D5 지난 날의 판단 값이 바뀜: %d일(%s ~ %s), 가장 큰 차 %.4f · 그 가운데 산다 / 쉰다가 뒤집힌 날 %d%s — 받은 곳이 옛 값을 고쳤거나 모델 · 코드가 바뀜. 백테스트 숫자가 달라진다" % (
                len(ch), ch[0], ch[-1], big, len(flips), " " + str(flips[:8]) if flips else ""))
        else:
            R.ok("D5 지난 날의 판단 값 %d일이 어제와 같음" % (len(was) - 1))
    return cur


def d5_rewrite(data, R, save=True):
    cur = {"etfday/" + c: _finger(etfday(data, c)) for c in KEY}
    for n in ("KOSDAQ", "KOSPI", "VIX", "SPX"):
        cur["long/" + n] = _finger(rows(os.path.join(data, "long", n + ".csv")))
    p = os.path.join(data, STATE)
    old = jload(p)
    pup = d5_pup(data, R, old)
    if not old:
        R.note("D5 지난 값의 지문이 아직 없음(오늘 처음 남긴다) — 내일부터 '과거 값이 바뀌었는가'를 본다")
    for k, c in cur.items():
        o = old.get("files", {}).get(k)
        if not o:
            continue
        if c["n"] < o["n"] or (o["first"] and c["first"] and c["first"] > o["first"]):
            R.fail("D5 %s 의 줄이 줄었다: %d줄(%s ~) → %d줄(%s ~) — 받다가 끊긴 응답으로 덮어썼을 수 있다" % (k, o["n"], o["first"], c["n"], c["first"]))
            continue
        now = {x[0]: x[1:] for x in (etfday(data, k.split("/")[1]) if k.startswith("etfday/") else rows(os.path.join(data, "long", k.split("/")[1] + ".csv")))}
        ch = [(d, v, list(now[d])) for d, v in sorted(o["a"].items()) if d in now and d != o["last"] and any(abs(a - b) > 1e-6 for a, b in zip(v, now[d]))]
        gone = [d for d in o["a"] if d not in now]
        if gone:
            R.fail("D5 %s 에서 어제 있던 줄이 사라짐: %s" % (k, gone[:5]))
        elif ch:
            rr = [b[3] / a[3] for _, a, b in ch if a[3]]
            one = len(rr) >= 3 and max(rr) / min(rr) - 1 < 5e-4 and abs(rr[0] - 1) > 1e-4        # 여러 줄이 한 비율로 = 분배락 보정을 다시 한 것
            adj = k.startswith("etfday/") and k.split("/")[1] not in RAW
            (R.note if one and adj else R.fail)(
                "D5 %s 의 지난 값이 바뀜: 고른 줄 %d개(%s ~ %s), 종가 비율 %.5f ~ %.5f — %s" % (k, len(ch), ch[0][0], ch[-1][0], min(rr), max(rr),
                "한 비율로 고쳐짐(분배락 보정). 이 종목의 백테스트 숫자가 조금 달라진다" if one and adj else
                "판단 종목 · 지수인데 한 비율로 고쳐짐(분배락 보정이 생겼는가)" if one else "까닭 확인(받은 곳이 값을 고쳤거나 잘못 받음)"))
    if not any(("D5" in s and ("줄이 줄었다" in s or "사라짐" in s or "지난 값이 바뀜" in s)) or "D5 지난 값의 지문이 아직" in s for s in R.lines):
        R.ok("D5 어제 남긴 지문과 같음(%s, 파일 %d개 · 줄 수는 줄지 않음)" % (old.get("day"), len(cur)))
    if save:
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"day": cur["long/KOSDAQ"]["last"], "files": cur, "pup": pup}, f, ensure_ascii=False)
        os.replace(p + ".tmp", p)


def d6_misc(data, R):
    cache = os.path.join(data, "day_eval_cache.pkl")
    if os.path.exists(cache):
        src = [os.path.join(data, "pup_233740.json"), os.path.join(data, "rethink.json")] + [e.path for sub in ("etf", "long") if os.path.isdir(os.path.join(data, sub)) for e in os.scandir(os.path.join(data, sub)) if e.name.endswith(".csv")]
        newer = sum(os.path.getmtime(x) > os.path.getmtime(cache) for x in src if os.path.exists(x))
        R.note("D6 시험대 캐시(day_eval_cache.pkl): %s" % ("자료 %d개가 캐시보다 새것 — 다음에 sim.day_eval이 부르면 다시 만든다(추천 구성 계산 t5_final은 캐시를 읽지 않는다)" % newer if newer else "자료보다 새것"))
    spx = {x[0] for x in rows(os.path.join(data, "long", "SPX.csv"))}
    w = rows(os.path.join(data, "newinfo", "world", "VIX.csv"), ("open", "high", "low", "close"))
    if spx and w:
        hol = [x[0] for x in w if x[0] not in spx and "20220101" <= x[0] <= max(spx)]
        live = [x[0] for x in w if x[0] > max(spx)]
        if hol or live:
            R.note("D6 newinfo/world/VIX.csv(야후 그대로): 미국 휴장일 줄 %d개(%s) · 아직 끝나지 않았을 수 있는 마지막 줄 %s — T.world를 그대로 쓰는 후보는 sim/uscal.align을 거쳐야 한다" % (len(hol), hol[-3:], live))


def fetch_cboe(data):
    import urllib.request
    os.makedirs(os.path.join(data, "ref"), exist_ok=True)
    req = urllib.request.Request(CBOE_URL, headers={"User-Agent": "Mozilla/5.0"})
    t = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    if not t.startswith("DATE,OPEN,HIGH,LOW,CLOSE") or t.count("\n") < 9000:
        raise RuntimeError("Cboe 응답이 이상함(%d자)" % len(t))
    p = os.path.join(data, "ref", "VIX_cboe.csv")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        f.write(t)
    os.replace(p + ".tmp", p)


def run(data=DATA, save=True, net=False):
    """→ (통과했는가, 줄들)"""
    R = Report()
    if net:
        try:
            fetch_cboe(data)
        except Exception as e:
            R.note("D4 Cboe 공식 VIX를 못 받음(%s: %s) — 받아 둔 파일로 본다" % (type(e).__name__, e))
    L = d1_fresh(data, R)
    if L:
        d2_sane(data, R)
        d3_same(data, R)
        d4_vix(data, R, L)
        d5_rewrite(data, R, save)
        d6_misc(data, R)
    return R.bad == 0, R.lines


def main():
    ok, lines = run(save="--no-save" not in sys.argv, net="--net" in sys.argv)
    print("자료 점검(sim.datacheck)")
    print("\n".join(lines))
    print("→ %s" % ("통과" if ok else "확인 필요 %d건" % sum(s.startswith("★") for s in lines)))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
