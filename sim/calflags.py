"""달력 때문에 입력의 뜻이 달라지는 날을 가려낸다(팀 8 idea-struct 초안, 2026-12-23). 주문 없음 · 판정을 바꾸지 않음 · 표시와 기록용.

  A 배당락일      12월 결산 배당의 배당락일 = 그해 마지막 거래일의 앞 거래일.
                  현금 지수(코스피 · 코스닥)는 그날 배당만큼 낮게 시작하지만 ETF(233740 · 122630 · 229200 · 069500)는 그렇지 않다
                  (선물은 배당을 이미 뺀 값이고, 주식 몫은 받을 배당이 기준가에 잡힌다).
                  → 그날 지수 시가 간격(pupcore.more의 gaps["kq"] · gaps["ks"])과 row()의 g − 2 × gaps[…]가 다른 날과 뜻이 다르다.
                    다음 날은 '지수 전날 종가 ÷ 그 전날 종가'에 같은 몫이 섞인다. 밤 B의 '코스닥 지수 등락'에도 그날 섞인다(작다).
  B 미국 휴장 뒤  앞 거래일 장 끝 ~ 오늘 장 시작 사이에 미국 정규장이 0번. 미국 재료가 어제 쓴 값 그대로다.
  C 긴 휴장 뒤    그 사이 미국 정규장이 2번 이상. 간격(gap · gz)은 n밤의 합인데 미국 '전날 대비'는 마지막 한 번뿐이다.
  긴 밤           그날 종가에 사서 다음 거래일 시가에 팔 때 건너는 미국 정규장 수(night_len)가 2 이상. 밤 B는 그 사이 손절할 수 없다.

  n_us(prev, d) = 미국 장 날짜 u 가운데 prev ≤ u < d 인 것의 수(u의 미국 장은 한국 u일 장이 끝난 뒤 열려 한국 u+1일 장 전에 끝난다).
  python3 sim/calflags.py                    해마다 A · B · C의 날 수(손익은 계산하지 않는다)
  python3 sim/calflags.py --day 20261229     그날의 표시(국내 달력이 그 앞 거래일까지 있어야 미국 장 수를 센다)
  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.calflags --record [--day 날]
                                             장 뒤(일봉을 받은 다음): 그날의 표시를 collect/data/shadow/calflags.json에 적고,
                                             표시가 붙은 날은 판단 값을 두 벌 낸다 — 공식 값 / A 날은 코스피 지수 시가를 069500으로 고친 값(팀 8 R15),
                                             B · C 날은 미국 재료를 한국 달력에 맞춘 정의로 배우고 낸 값(R14). 판정 · 가상 장부는 공식 값만 따른다.
                                             실시간 길(sim/pupcore.py · sim/fastpup.py의 판정 서버)은 고치지 않고, 이 프로그램 안에서만 바꿔 끼운다.
                                             2027-12 말에 '두 벌의 판정이 갈린 날'을 한 번 본다. 그 앞에 들여다보고 규칙을 고치지 않는다(등록부 '지금부터 쌓기').
"""
import bisect
import csv
import datetime as dt
import json
import math
import os
import sys
import time

# 지난 해는 달력에서 저절로 나온다(그해 마지막 거래일의 앞 거래일). 올해 · 다음 해는 폐장일이 발표되면 여기에 적는다.
EXDIV_KNOWN = {"2026": "20261229"}     # 2026: 마지막 거래일 12-30, 배당락일 12-29(거래소 발표를 옮긴 기사로 확인)


def dates(path):
    with open(path, encoding="utf-8") as f:
        return sorted(r["date"] for r in csv.DictReader(f) if r.get("date"))


def n_us(us, prev, d):
    """prev ≤ u < d 인 미국 장 날짜의 수. us는 정렬된 날짜 목록."""
    return bisect.bisect_left(us, d) - bisect.bisect_left(us, prev)


def exdiv_days(kr):
    """배당락일의 집합: 달력에서 끝난 해(다음 해의 줄이 있는 해)는 마지막 거래일의 앞 거래일, 거기에 EXDIV_KNOWN.
    아직 끝나지 않은 해는 달력의 마지막 줄이 그해의 마지막 거래일이라는 보장이 없으므로 뽑지 않는다(12-24까지 받은 날 12-23을
    배당락일로 잘못 부르던 것을 고침, 팀 8). 그해의 날은 EXDIV_KNOWN에 적어야 나온다 — 빠졌으면 exdiv_missing이 알린다."""
    last = {}
    for i, d in enumerate(kr):
        last[d[:4]] = i
    done = {y for y in last if str(int(y) + 1) in last}
    out = {kr[i - 1] for y, i in last.items() if y in done and i > 0 and kr[i - 1][:4] == y}
    return (out - {d for d in out if d[:4] in EXDIV_KNOWN}) | set(EXDIV_KNOWN.values())


def exdiv_missing(day, kr=()):
    """day가 12월인데 그해의 배당락일을 알 길이 없으면(표 EXDIV_KNOWN에 없고, 달력 kr에서 그해가 아직 끝나지 않음) 알릴 글. 없으면 ""."""
    if day[4:6] == "12" and day[:4] not in EXDIV_KNOWN and not any(d[:4] > day[:4] for d in kr):
        return "%s년 배당락일이 표에 없음 → 폐장일이 발표되면 sim/calflags.py의 EXDIV_KNOWN에 적는다(마지막 거래일의 앞 거래일)" % day[:4]
    return ""


def kind(n):
    return "B" if n == 0 else ("C" if n >= 2 else "")


def flags(kr, us):
    """{날: {"A": bool, "n": 오늘 아침까지 건넌 미국 장 수, "kind": "" | "B" | "C"}}. 미국 달력의 끝 뒤는 넣지 않는다."""
    ex, out = exdiv_days(kr), {}
    for i in range(1, len(kr)):
        d, prev = kr[i], kr[i - 1]
        if prev > us[-1]:
            break
        n = n_us(us, prev, d)
        out[d] = {"A": d in ex, "n": n, "kind": kind(n)}
    return out


def today(day, kr, us):
    """아침 준비용: day가 아직 달력에 없을 때. kr의 마지막 날이 앞 거래일이라고 본다(주말만 건너뛴 것보다 멀면 n은 None)."""
    past = [d for d in kr if d < day]
    prev = past[-1] if past else None
    far = prev is None or (dt.date(int(day[:4]), int(day[4:6]), int(day[6:])) - dt.date(int(prev[:4]), int(prev[4:6]), int(prev[6:]))).days > 12
    n = None if far or prev > us[-1] else n_us(us, prev, day)
    return {"day": day, "prev": prev, "A": day in exdiv_days(past), "n": n, "kind": None if n is None else kind(n), "warn": exdiv_missing(day)}


def night_len(kr, us, d):
    """d의 종가 → 다음 거래일 시가 사이의 미국 정규장 수. 다음 거래일이 달력에 없으면 None."""
    i = bisect.bisect_right(kr, d)
    if i >= len(kr) or i == 0 or kr[i - 1] != d:
        return None
    return n_us(us, d, kr[i])


# ---------------------------------------------------------------- 두 벌 기록(장 뒤에만. 판정 · 가상 장부는 공식 값만 따른다)
def _span(EXT, name, d, p):
    """맞춘 정의(R14)의 미국 줄: a = 날짜가 d보다 앞선 마지막 줄, b = 날짜가 p보다 앞선 마지막 줄, f = 날짜가 p 이상인 첫 줄, n = p ≤ 날짜 < d인 줄의 수."""
    S, keys = EXT[name]
    ja, jb = bisect.bisect_left(keys, d) - 1, bisect.bisect_left(keys, p) - 1
    n = ja - jb
    return (S[keys[ja]] if ja >= 0 else None), (S[keys[jb]] if jb >= 0 else None), (S[keys[jb + 1]] if n >= 1 else None), n


def aligned_more(base):
    """sim.pupcore.more를 감싸 미국 재료(전날 대비 · 그날 시가 대비 · VIX 전날 대비)만 한국 달력에 맞춘 것으로 바꾼다(팀 8 R14의 정의와 같은 값).
    전날 대비 = (오늘 앞의 마지막 미국 종가) ÷ (앞 한국 거래일 앞의 마지막 미국 종가): 그 사이 미국 장이 두 번이면 둘을 더하고, 없으면 0.
    그날 시가 대비 = 그 사이 첫 미국 장의 시가 → 마지막 종가(없으면 0). 5일 등락 · VIX 값 · 국내 재료 · 환율은 그대로."""
    def more(EXT, FX, FXK, d, idx_open=None):
        f, _, gaps = base(EXT, FX, FXK, d, idx_open)
        keys = EXT["kq"][1]
        j = bisect.bisect_left(keys, d) - 1
        if j < 0:
            return f, f[0], gaps
        p, f = keys[j], list(f)
        for i, n in enumerate(("nq", "sox", "spx")):
            a, b_, f0, k = _span(EXT, n, d, p)
            f[3 * i] = math.log(a[3] / b_[3]) * 100 if a and b_ else 0.0
            f[3 * i + 1] = math.log(a[3] / f0[0]) * 100 if k >= 1 and a and f0 else 0.0
        a, b_, _, _ = _span(EXT, "vix", d, p)
        f[10] = math.log(a[3] / b_[3]) * 100 if a and b_ else 0.0
        return f, f[0], gaps
    return more


def _rows(path):
    with open(path, encoding="utf-8") as f:
        return {r["date"]: (float(r["o"]), float(r["c"])) for r in csv.DictReader(f) if r.get("date")}


def exdiv_open(ks, e69, day):
    """배당락일에 견줄 코스피 지수 시가 = 전날 지수 종가 × 069500 그날 시가 ÷ 069500 전날 종가(R15의 식). 두 파일의 앞 줄이 같은 날이어야 한다."""
    pk, pe = max(d for d in ks if d < day), max(d for d in e69 if d < day)
    if pk != pe:
        raise ValueError("코스피 지수의 앞 줄(%s)과 069500의 앞 줄(%s)이 다른 날" % (pk, pe))
    return ks[pk][1] * e69[day][0] / e69[pe][1]


def two_values(day, opens, flag, long_dir, cache=None):
    """표시가 붙은 날의 판단 값 두 벌. opens: 네 시가. → {"official": …, "exdiv": …(A 날), "aligned": …(B · C 날)}.
    공식 값은 그날 아침과 같은 길(sim.fastpup.prepare → predict)로 낸다. 받기는 한 번만 한다(cache)."""
    from sim import fastpup as FP
    from sim import pupcore as PC
    from sim import rethink as RT
    cache = {} if cache is None else cache
    raw_daily, raw_ext, raw_more = PC.daily, PC.fetch_ext, PC.more

    def daily(code, end="99999999"):
        if code not in cache:
            cache[code] = raw_daily(code)
        return {d: v for d, v in cache[code].items() if d < end}

    def fetch_ext(end="99999999"):
        if "ext" not in cache:
            cache["ext"] = raw_ext()
        E, fx = cache["ext"]
        out = {}
        for k, (S, _) in E.items():
            S2 = {d: v for d, v in S.items() if d < end}
            out[k] = (S2, sorted(S2))
        return out, fx
    prm = RT.load_plan().get(day[:4])
    res = {}

    def one(o):
        p = FP.predict(prep, day, o)
        return {"pup2": p.get("pup2"), "gap": p.get("gap"), "vol5": p.get("vol5"), "go": bool(RT.go_b(p, prm)), "ks": round(float(o["ks"]), 4)}
    PC.daily, PC.fetch_ext = daily, fetch_ext
    try:
        prep = FP.prepare(day)
        res["official"] = one(opens)
        if flag.get("A"):
            res["exdiv"] = one(dict(opens, ks=exdiv_open(_rows(os.path.join(long_dir, "KOSPI.csv")), _rows(os.path.join(long_dir, "069500.csv")), day)))
        if flag.get("kind") in ("B", "C"):
            PC.more = aligned_more(raw_more)
            prep = FP.prepare(day)                       # 배울 때와 판정할 때 같은 정의(R14)
            res["aligned"] = one(opens)
    finally:
        PC.daily, PC.fetch_ext, PC.more = raw_daily, raw_ext, raw_more
    res["rule"] = prm
    return res


def record(day=None, data=None, save=True, values=two_values):
    """그날의 달력 표시를 적고, 표시가 붙은 날은 판단 값 두 벌을 낸다. → 그날의 기록(일봉이 아직 없으면 None)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data = data or os.path.join(here, "collect", "data")
    L = os.path.join(data, "long")
    kr, us = dates(os.path.join(L, "KOSDAQ.csv")), dates(os.path.join(L, "SPX.csv"))
    day = day or kr[-1]
    if day not in kr:
        print("달력 표시: %s 은 지수 일봉에 없음(휴장일이거나 ./daily.sh가 일봉을 받기 전)" % day)
        return None
    i = kr.index(day)
    if i == 0 or kr[i - 1] > us[-1]:
        print("달력 표시: %s 앞의 미국 장이 파일에 없음(collect/data/long/SPX.csv는 %s까지)" % (day, us[-1]))
        return None
    n = n_us(us, kr[i - 1], day)
    row = {"day": day, "prev": kr[i - 1], "A": day in exdiv_days(kr), "n": n, "kind": kind(n), "made": time.strftime("%Y-%m-%d %H:%M:%S")}
    warn = exdiv_missing(day, kr)
    if warn:
        row["warn"] = warn
    path = os.path.join(data, "shadow", "calflags.json")
    try:
        with open(path, encoding="utf-8") as f:
            book = json.load(f)
    except (OSError, ValueError):
        book = {}
    if kr[i - 1] in book and i >= 1:                     # 어젯밤의 길이는 오늘 일봉이 있어야 안다: 밤 B가 건넌 미국 장 수(2 이상이면 '긴 밤')
        book[kr[i - 1]]["night_n"] = night_len(kr, us, kr[i - 1])
    if row["A"] or row["kind"]:
        try:
            D = {c: _rows(os.path.join(L, c + ".csv")) for c in ("233740", "122630", "KOSDAQ", "KOSPI")}
            opens = {"233740": D["233740"][day][0], "122630": D["122630"][day][0], "kq": D["KOSDAQ"][day][0], "ks": D["KOSPI"][day][0]}
            row.update(values(day, opens, row, L))
            alt = [row[k] for k in ("exdiv", "aligned") if k in row]
            row["same"] = all(a["go"] == row["official"]["go"] for a in alt)
        except Exception as e:                           # 기록용이라 실패해도 장 뒤 묶음을 멈추지 않는다(표시만 남긴다)
            row["error"] = "%s: %s" % (type(e).__name__, str(e)[:160])
    book[day] = row
    if save:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(book, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
    print(say(row))
    return row


def say(row):
    name = " · ".join(([("A 배당락일")] if row["A"] else []) + ({"B": ["B 미국 휴장 뒤(새 미국 장 0번)"], "C": ["C 긴 휴장 뒤(미국 장 %d번)" % row["n"]]}.get(row["kind"], [])))
    out = ["달력 표시 %s: %s" % (row["day"], name or "보통 날(앞 거래일 %s, 그 사이 미국 장 %d번)" % (row["prev"], row["n"]))]
    if row.get("warn"):
        out.append("   !! " + row["warn"])
    if row.get("error"):
        out.append("   !! 두 벌 값을 내지 못함(%s) — 표시만 적음" % row["error"])
    if "official" in row:
        o = row["official"]
        out.append("   공식 값      오를 가능성 %.4f → %s (판정 · 가상 장부는 이 값만 따른다)" % (o["pup2"], "산다" if o["go"] else "쉰다"))
        for k, label in (("exdiv", "배당락을 고친 값(코스피 지수 시가 %.2f → %.2f)"), ("aligned", "미국 재료를 한국 달력에 맞춘 값")):
            if k in row:
                a = row[k]
                label = label % (o["ks"], a["ks"]) if k == "exdiv" else label
                out.append("   %s  오를 가능성 %.4f(차 %+.4f) → %s%s" % (label, a["pup2"], a["pup2"] - o["pup2"], "산다" if a["go"] else "쉰다", "" if a["go"] == o["go"] else "  ← 판정이 갈림(기록만)"))
    return "\n".join(out)


def main(a):
    if "--record" in a:
        record(a[a.index("--day") + 1] if "--day" in a else None)
        return
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    kr = dates(os.path.join(here, "collect", "data", "long", "KOSDAQ.csv"))
    us = dates(os.path.join(here, "collect", "data", "long", "SPX.csv"))
    if "--day" in a:
        t = today(a[a.index("--day") + 1], kr, us)
        print("%s  앞 거래일(달력의 마지막 날) %s · 배당락일 %s · 건넌 미국 장 %s · 종류 %s" % (
            t["day"], t["prev"], "예" if t["A"] else "아니오", "모름(국내 또는 미국 달력이 그 앞날까지 없음)" if t["n"] is None else t["n"], t["kind"] or "-"))
        if t["warn"]:
            print("!! " + t["warn"])
        return
    F = flags(kr, us)
    print("해     거래일  A 배당락  B 미국 휴장 뒤  C 긴 휴장 뒤(n ≥ 2)  그 가운데 n ≥ 3   배당락일")
    for y in sorted({d[:4] for d in F if d >= "20160101"}):
        D = [d for d in F if d[:4] == y]
        print("%s   %4d    %2d        %2d              %2d                  %2d            %s" % (
            y, len(D), sum(F[d]["A"] for d in D), sum(F[d]["kind"] == "B" for d in D), sum(F[d]["kind"] == "C" for d in D),
            sum(F[d]["n"] >= 3 for d in D), " ".join(d for d in D if F[d]["A"]) or "(달력이 아직 그날까지 없음: %s)" % EXDIV_KNOWN.get(y, "모름")))
    print("국내 달력 %s ~ %s · 미국 달력 %s ~ %s (미국 달력의 끝 뒤는 세지 않음)" % (kr[0], kr[-1], us[0], us[-1]))


if __name__ == "__main__":
    main(sys.argv[1:])
