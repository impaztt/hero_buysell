"""팀 9 둘째 바퀴 · speed 갈래: 더 일찍 사기의 값(비용의 측정). 주문 없음. 키움을 부르지 않는다. 있던 파일은 읽기만 한다.

등록부: collect/data/team9/r2_speed/registry.md (돌리기 전에 적음). 규칙을 고르지 않는다 — 재기만 한다.

  python3 -m sim.t9.r2_speed_measure ticks     M-A1 · M-C: 실제 틱(233740 · 122630 · 233160)으로 시가 뒤 몇 초의 값, 현실의 판정 시각의 값
  python3 -m sim.t9.r2_speed_measure mins      M-A2 · M-B: 1분봉 첫 두 봉, 9시 1분 비용 모델 대 실제(종목 · 다리 · 기간)
  python3 -m sim.t9.r2_speed_measure timing    M-C: 시가가 찍히는 시각, 09:02에 여는 날, 그림자 매매 실제 날의 지수 첫 값 · 판정 시각

정의(등록부와 같다)
  다음 체결          시각이 t0 + s 이상인 첫 체결의 값. 살 수 있는 값 = 다음 체결 + 0칸 / + 1칸
  9시 1분 시장가      시가가 찍힌 분이 끝나기 전의 마지막 체결 + 1칸 (= 첫 1분봉 종가 + 한 칸, 첫 바퀴의 기준 B)
  모델               0.027 × vol5 + 호가 반 칸 (%)
  현실의 판정 시각    max(233740 시가 초, 122630 시가 초, 여는 시각 + 30초) + δ   (지수 첫 값이 09:00:30에 온다: 그림자 매매 실제 두 날)
"""
import csv
import json
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "r2_speed")
FIND_MIN = "20260630"                      # 1분봉의 찾는 기간 끝
SLIP_K = 0.027
S_GRID = (1, 5, 10, 20, 30, 60)
DELTAS = (1, 6)
TICK_CODES = ("233740", "233160", "122630")
MIN_CODES = ("233740", "233160", "229200", "122630", "069500", "091160")


def tick(p):
    return 5 if p >= 2000 else 1


def sec(t):
    return (t // 10000) * 3600 + (t // 100 % 100) * 60 + t % 100


def hms(s):
    return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def tstat(a):
    return st.mean(a) / (st.stdev(a) / math.sqrt(len(a))) if len(a) > 2 and st.stdev(a) > 0 else 0.0


def boot(a, n=10000, seed=9):
    """평균의 붓스트랩 95% 구간(날을 다시 뽑기)."""
    if len(a) < 3:
        return (float("nan"), float("nan"))
    R = random.Random(seed)
    m = sorted(sum(R.choice(a) for _ in a) / len(a) for _ in range(n))
    return m[int(0.025 * n)], m[int(0.975 * n)]


def legs_of(days):
    from sim.t9 import entry_lib as L          # 첫 바퀴의 다리 가름(읽기만)
    return L.legs_of(days)


_D = {}


def daily():
    if "D" not in _D:
        from sim import day_eval as DE
        _D["D"] = DE.load_data()
    return _D["D"]


def vol5_of(code, d):
    D = daily()
    i = D.pos.get(d)
    if i is None or code not in D.vol5:
        return None
    v = D.vol5[code][i]
    return v if v == v else None


def grp(leg):
    return "쉼" if leg == "?" else leg


# ---------------------------------------------------------------- M-A1 틱
def load_ticks(code):
    from sim import ticks as TK
    out = {}
    for d, (_, R) in TK.load_days(DATA, code).items():
        if TK.broken(R):
            continue
        out[d] = R
    return out


def first_at(R, t, k0=0):
    """시각이 t(초) 이상인 첫 체결의 (값, 자리). 없으면 (None, len)."""
    k = k0
    while k < len(R) and sec(R[k][0]) < t:
        k += 1
    return (R[k][1], k) if k < len(R) else (None, k)


def ticks_main():
    T = {c: load_ticks(c) for c in TICK_CODES}
    days = sorted(set().union(*[set(T[c]) for c in TICK_CODES]))
    leg = legs_of(days)
    rows = {c: [] for c in TICK_CODES}
    tdec_rows = []
    for d in days:
        t0 = {c: sec(T[c][d][0][0]) for c in TICK_CODES if d in T[c]}
        if "233740" not in t0 or "122630" not in t0:
            td = None
        else:
            base = (t0["233740"] // 3600) * 3600
            td = max(t0["233740"], t0["122630"], base + 30)
            tdec_rows.append({"d": d, "leg": leg.get(d, "?"), "o233740": t0["233740"] - base, "o122630": t0["122630"] - base, "o233160": (t0["233160"] - base) if "233160" in t0 else None,
                              "tdec": td - base, "after_open": td - t0["233740"]})
        for c in TICK_CODES:
            if d not in T[c]:
                continue
            R = T[c][d]
            o, tk = R[0][1], tick(R[0][1])
            v5 = vol5_of(c, d) or 3.0
            r = {"d": d, "leg": leg.get(d, "?"), "o": o, "tk": tk / o * 100, "v5": v5, "model": SLIP_K * v5 + 0.5 * tk / o * 100, "t0": t0[c], "nx": {}, "dec": {}}
            for s in S_GRID:
                p, _ = first_at(R, t0[c] + s, 1)
                r["nx"][s] = (p / o - 1) * 100 if p else None
            m_end = (t0[c] // 60 + 1) * 60
            p1 = [p for t, p, q in R if sec(t) < m_end][-1]
            r["p1"] = (p1 / o - 1) * 100
            r["p1m"] = ((p1 + tk) / o - 1) * 100
            # 9시 1분에 끝난 분의 고가 · 저가(시가 뒤)
            w = [p for t, p, q in R[1:] if sec(t) < m_end]
            r["h1"] = (max(w + [o]) / o - 1) * 100
            r["l1"] = (min(w + [o]) / o - 1) * 100
            if td is not None:
                for dl in DELTAS:
                    p, k = first_at(R, td + dl, 0)
                    late = k == 0                               # 그 종목의 시가가 판정보다 늦게 찍힘
                    r["dec"][dl] = None if p is None else {"p0": (p / o - 1) * 100, "p1": ((p + tk) / o - 1) * 100, "late": late}
                # 판정 뒤 60초 안에 시가 + k칸 지정가가 닿는가(낙관: 닿기만 / 보수: 한 칸 넘게 지나감)
                win = [p for t, p, q in R if td + 1 <= sec(t) < td + 61]
                r["lim"] = {k: (bool(win) and min(win) <= o + k * tk, bool(win) and min(win) <= o + (k - 1) * tk) for k in (0, 1, 2)}
                r["after"] = td - t0[c]
            rows[c].append(r)

    out_lines = []

    def P(s=""):
        print(s)
        out_lines.append(s)

    P("M-A1 실제 틱 — 시가(첫 체결) 대비 %%, 날을 고르지 않는 비용의 측정. 날 %s ~ %s" % (days[0], days[-1]))
    for c in TICK_CODES:
        RS = rows[c]
        P("\n=== %s  틱 %d일(깨진 날 제외) · 한 칸 평균 %.3f%% · vol5 평균 %.2f%%" % (c, len(RS), st.mean(r["tk"] for r in RS), st.mean(r["v5"] for r in RS)))
        groups = [("모든 날", RS), ("사는 날", [r for r in RS if r["leg"] != "?"]), ("쉬는 날", [r for r in RS if r["leg"] == "?"]),
                  ("  P", [r for r in RS if r["leg"] == "P"]), ("  G", [r for r in RS if r["leg"] == "G"]), ("  PG", [r for r in RS if r["leg"] == "PG"])]
        P("  %-8s %3s | 다음 체결 + 0칸: 시가 뒤 %s초 | 9:01값  9:01시장가  모델 | 첫 분 고가 · 저가" % ("", "날", " · ".join("%d" % s for s in S_GRID)))
        for name, G in groups:
            if not G:
                P("  %-8s   0" % name)
                continue
            av = lambda f: st.mean(f(r) for r in G)
            P("  %-8s %3d | %s | %+6.3f  %+6.3f  %+6.3f | %+6.3f %+6.3f" % (
                name, len(G), " ".join("%+6.3f" % av(lambda r, s=s: r["nx"][s]) for s in S_GRID), av(lambda r: r["p1"]), av(lambda r: r["p1m"]), av(lambda r: r["model"]), av(lambda r: r["h1"]), av(lambda r: r["l1"])))
        P("  (+ 1칸은 위 값에 한 칸 %.3f%%를 더한다)" % st.mean(r["tk"] for r in RS))
        P("  현실의 판정 시각(두 판단 종목 시가 · 지수 09:00:30 뒤) + δ초의 다음 체결:")
        for name, G in groups:
            G = [r for r in G if r["dec"] and all(r["dec"].get(dl) for dl in DELTAS)]
            if not G:
                continue
            for dl in DELTAS:
                a0 = [r["dec"][dl]["p0"] for r in G]
                a1 = [r["dec"][dl]["p1"] for r in G]
                d1 = [r["dec"][dl]["p1"] - r["p1m"] for r in G]
                dm = [r["dec"][dl]["p1"] - r["model"] for r in G]
                lo, hi = boot(d1)
                lo2, hi2 = boot(a1)
                P("    %-8s %3d일 δ %d초: +0칸 %+6.3f · +1칸 %+6.3f [%+.3f ~ %+.3f] | − 9:01 시장가 %+6.3f%%p (t %+.1f, 구간 %+.3f ~ %+.3f, 더 싼 날 %d/%d) | − 모델 %+6.3f%%p (t %+.1f) | 시가 뒤 %s초(가운데)" % (
                    name, len(G), dl, st.mean(a0), st.mean(a1), lo2, hi2, st.mean(d1), tstat(d1), lo, hi, sum(1 for x in d1 if x < 0), len(d1), st.mean(dm), tstat(dm),
                    "%d" % sorted(r["after"] + dl for r in G)[len(G) // 2]))
        B = [r for r in RS if r["leg"] != "?" and r.get("lim")]
        if B:
            P("  판정 뒤 60초 안에 '시가 + k칸' 지정가(사는 날 %d일) — 닿은 날(낙관) / 한 칸 넘게 지나간 날(보수): %s" % (
                len(B), " · ".join("k %d: %d / %d" % (k, sum(1 for r in B if r["lim"][k][0]), sum(1 for r in B if r["lim"][k][1])) for k in (0, 1, 2))))
        P("  사는 날 날마다: 날 다리 | 시가초 · 판정이 시가 뒤 몇 초 | 1 · 5 · 10 · 30 · 60초 다음 체결 | 판정 + 1초(+1칸) · 판정 + 6초(+1칸) · 9:01 시장가 · 모델")
        for r in RS:
            if r["leg"] != "?":
                dd = r["dec"]
                P("    %s %-2s | %s · %s | %s | %s %s %+.2f %+.2f" % (
                    r["d"], r["leg"], hms(r["t0"]), ("%3d" % r["after"]) if "after" in r else "  -",
                    " ".join("%+.2f" % r["nx"][s] for s in (1, 5, 10, 30, 60)),
                    ("%+.2f" % dd[1]["p1"]) if dd.get(1) else "  -  ", ("%+.2f" % dd[6]["p1"]) if dd.get(6) else "  -  ", r["p1m"], r["model"]))
    # 같은 크기의 계수(사는 날, 233740)
    P("\n같은 크기의 계수 k = (판정 직후 + 1칸의 평균 − 반 칸) ÷ vol5 평균 (모델은 0.027)")
    for c in TICK_CODES:
        for name, sel in (("사는 날", lambda r: r["leg"] != "?"), ("모든 날", lambda r: True)):
            G = [r for r in rows[c] if sel(r) and r["dec"] and all(r["dec"].get(dl) for dl in DELTAS)]
            if len(G) < 3:
                continue
            for dl in DELTAS:
                R_ = random.Random(11)
                ks = []
                for _ in range(10000):
                    S = [R_.choice(G) for _ in G]
                    ks.append((st.mean(r["dec"][dl]["p1"] for r in S) - st.mean(0.5 * r["tk"] for r in S)) / st.mean(r["v5"] for r in S))
                ks.sort()
                k0 = (st.mean(r["dec"][dl]["p1"] for r in G) - st.mean(0.5 * r["tk"] for r in G)) / st.mean(r["v5"] for r in G)
                k9 = (st.mean(r["p1m"] for r in G) - st.mean(0.5 * r["tk"] for r in G)) / st.mean(r["v5"] for r in G)
                P("  %s %s %2d일 δ %d초: k_dec %+.4f [%+.4f ~ %+.4f] · 같은 날 9:01 시장가의 k %+.4f" % (c, name, len(G), dl, k0, ks[250], ks[9750], k9))
    P("\n판정 시각(여는 시각 뒤 초): 날 다리 | 233740 시가 · 122630 시가 · 233160 시가 → 판정(지수 30초 뒤) · 233740 시가 뒤 몇 초")
    for r in tdec_rows:
        P("  %s %-2s | %3d · %3d · %s → %3d · %3d" % (r["d"], grp(r["leg"]), r["o233740"], r["o122630"], ("%3d" % r["o233160"]) if r["o233160"] is not None else "  -", r["tdec"], r["after_open"]))
    a = [r["after_open"] for r in tdec_rows]
    P("  233740 시가 → 판정까지: 가운데 %d초 · 범위 %d ~ %d초 · 30초 넘는 날 %d / %d · 9시 1분(60초)을 넘는 날 %d" % (sorted(a)[len(a) // 2], min(a), max(a), sum(1 for x in a if x > 30), len(a), sum(1 for r in tdec_rows if r["tdec"] >= 60)))
    for c in ("o233740", "o122630", "o233160"):
        v = [r[c] for r in tdec_rows if r[c] is not None]
        P("  %s 시가가 찍힌 초: 가운데 %d · 범위 %d ~ %d · 30초 뒤 %d일 · 60초 뒤 %d일 / %d" % (c[1:], sorted(v)[len(v) // 2], min(v), max(v), sum(1 for x in v if x >= 30), sum(1 for x in v if x >= 60), len(v)))
    # 날마다 파일: 사는 날, base = 9시 1분 시장가로 산 계좌 %, cand = 판정 + 1초 다음 체결 + 1칸으로 산 계좌 %
    try:
        from sim import exit_study as X
        for code, frac, acct, tag in (("233740", 1.0, "gen", ""),):
            G = {g["d"]: g for g in X.buy_days(code, frac, acct, a="20261101")}
            for dl in DELTAS:
                path = os.path.join(OUT, "tick_dec%d_%s%s.csv" % (dl, code, tag))
                n = 0
                with open(path, "w", encoding="utf-8", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["d", "base", "cand"])
                    for r in rows[code]:
                        g = G.get(r["d"])
                        if not g or not r["dec"].get(dl):
                            continue
                        b = g["w"] * X.ret(g["o"] * (1 + r["p1m"] / 100), g["c"])
                        cnd = g["w"] * X.ret(g["o"] * (1 + r["dec"][dl]["p1"] / 100), g["c"])
                        w.writerow([r["d"], "%.4f" % b, "%.4f" % cnd])
                        n += 1
                P("  날마다 파일 %s (%d일: base 9시 1분 시장가 · cand 판정 + %d초 다음 체결 + 1칸, 계좌 대비 %%)" % (os.path.relpath(path, ROOT), n, dl))
    except Exception as e:                                         # 시험대 자료가 없으면 표만 낸다
        P("  (날마다 파일은 만들지 못함: %s)" % e)
    with open(os.path.join(OUT, "ticks_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")
    with open(os.path.join(OUT, "ticks_rows.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "tdec": tdec_rows}, f, ensure_ascii=False)


# ---------------------------------------------------------------- M-A2 · M-B 1분봉
def first_bars(code):
    """{날: (첫 봉 시각, 첫 봉(o,h,l,c,v), 둘째 봉(o,h,l,c,v))} — 첫 봉은 시가 단일가를 안은 봉."""
    p = os.path.join(DATA, "kiwoom_min_%s.csv" % code)
    R = {}
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if len(R.get(d, ())) >= 2:
                continue
            R.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    out = {}
    for d, B in R.items():
        B.sort()
        if len(B) == 2 and B[0][1] > 0:
            out[d] = (B[0][0], B[0][1:], B[1][1:])
    return out


def mins_main():
    out_lines = []

    def P(s=""):
        print(s)
        out_lines.append(s)

    res = {}
    P("M-A2 · M-B 1분봉 첫 두 봉 — 그날 첫 봉 시가 대비 %%. 찾는 기간 ~ %s / 그 뒤(잠근 기간: 첫 봉과 둘째 봉 시가만 봄)" % FIND_MIN)
    P("실제 = (첫 봉 종가 + 1칸) ÷ 시가 − 1 · 모델 = 0.027 × vol5 + 반 칸 · k̂ = (실제 평균 − 반 칸) ÷ vol5 평균 [붓스트랩 95%]")
    for code in MIN_CODES:
        FB = first_bars(code)
        days = sorted(FB)
        leg = legs_of(days)
        rows = []
        for d in days:
            t1, b1, b2 = FB[d]
            o, tk = b1[0], tick(b1[0])
            v5 = vol5_of(code, d)
            if v5 is None:
                continue
            rows.append({"d": d, "leg": leg.get(d, "?"), "t1": t1, "tk": tk / o * 100, "v5": v5, "c1": (b1[3] / o - 1) * 100, "act": ((b1[3] + tk) / o - 1) * 100,
                         "h1": (b1[1] / o - 1) * 100, "l1": (b1[2] / o - 1) * 100, "o2": (b2[0] / o - 1) * 100, "model": SLIP_K * v5 + 0.5 * tk / o * 100,
                         "amt1": b1[4] * (b1[1] + b1[2] + b1[3]) / 3 / 1e8})
        res[code] = rows
        P("\n=== %s  %d일(%s ~ %s) · 한 칸 평균 %.3f%% · vol5 평균 %.2f%% · 첫 봉 거래대금 가운데 %.0f억 원" % (code, len(rows), rows[0]["d"], rows[-1]["d"], st.mean(r["tk"] for r in rows), st.mean(r["v5"] for r in rows), st.median(r["amt1"] for r in rows)))
        P("  %-10s %-6s %3s | 9:01값  실제(+1칸)  모델   실제−모델 (t)   | 첫 봉 고가  저가  둘째 봉 시가 | k̂ [구간]" % ("", "기간", "날"))
        for gname, gsel in (("사는 날", lambda r: r["leg"] != "?"), ("  P", lambda r: r["leg"] == "P"), ("  G", lambda r: r["leg"] == "G"), ("  PG", lambda r: r["leg"] == "PG"),
                            ("  G+PG", lambda r: r["leg"] in ("G", "PG")), ("쉬는 날", lambda r: r["leg"] == "?")):
            for pname, psel in (("찾는", lambda r: r["d"] <= FIND_MIN), ("그 뒤", lambda r: r["d"] > FIND_MIN), ("전체", lambda r: True)):
                G = [r for r in rows if gsel(r) and psel(r)]
                if len(G) < 2:
                    P("  %-10s %-6s %3d" % (gname, pname, len(G)))
                    continue
                df = [r["act"] - r["model"] for r in G]
                Rn = random.Random(5)
                ks = []
                for _ in range(4000):
                    S = [Rn.choice(G) for _ in G]
                    ks.append((st.mean(r["act"] for r in S) - st.mean(0.5 * r["tk"] for r in S)) / st.mean(r["v5"] for r in S))
                ks.sort()
                kh = (st.mean(r["act"] for r in G) - st.mean(0.5 * r["tk"] for r in G)) / st.mean(r["v5"] for r in G)
                P("  %-10s %-6s %3d | %+6.3f  %+6.3f  %+6.3f  %+6.3f (%+.1f) | %+6.3f %+6.3f %+6.3f | %+.4f [%+.4f ~ %+.4f]" % (
                    gname, pname, len(G), st.mean(r["c1"] for r in G), st.mean(r["act"] for r in G), st.mean(r["model"] for r in G), st.mean(df), tstat(df),
                    st.mean(r["h1"] for r in G), st.mean(r["l1"] for r in G), st.mean(r["o2"] for r in G), kh, ks[100], ks[3900]))
        late = [r for r in rows if r["t1"] not in ("0900", "1000")]
        P("  첫 봉이 09:02인 날 %d일(그 가운데 사는 날 %d)" % (len(late), sum(1 for r in late if r["leg"] != "?")))
    # 계좌에 주는 크기 + 날마다 파일
    P("\n계좌에 주는 크기(1분봉이 있는 사는 날): base = 모델 값으로 산 계좌 %%, cand = 실제 9시 1분 시장가(첫 봉 종가 + 1칸, 그날 일봉 시가에 맞춤)로 산 계좌 %")
    from sim import exit_study as X
    for code, frac, acct, tag in (("233740", 1.0, "gen", ""), ("229200", 0.7, "pen", "_pen")):
        G = X.buy_days(code, frac, acct, a="20251201")
        FB = first_bars(code)
        leg = legs_of([g["d"] for g in G])
        path = os.path.join(OUT, "recost_actual_%s%s.csv" % (code, tag))
        acc = {}
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for g in G:
                if g["d"] not in FB:
                    continue
                t1, b1, b2 = FB[g["d"]]
                k = g["o"] / b1[0]
                px = (b1[3] + g["tk"]) * k
                base, cand = g["w"] * g["base"], g["w"] * X.ret(px, g["c"])
                w.writerow([g["d"], "%.4f" % base, "%.4f" % cand])
                for key in ("전체", "찾는" if g["d"] <= FIND_MIN else "그 뒤", leg[g["d"]], leg[g["d"]] + ("·찾는" if g["d"] <= FIND_MIN else "·그 뒤")):
                    a = acc.setdefault(key, [0, 0.0, 0.0, 0.0, []])
                    a[0] += 1
                    a[1] += base
                    a[2] += cand
                    a[3] += g["w"]
                    a[4].append(cand - base)
        P("  %s(%s %.0f%%) → %s" % (code, acct, frac * 100, os.path.relpath(path, ROOT)))
        for key in ("전체", "찾는", "그 뒤", "P", "G", "PG", "P·찾는", "P·그 뒤", "G·찾는", "G·그 뒤", "PG·찾는", "PG·그 뒤"):
            if key in acc:
                a = acc[key]
                P("    %-8s %3d일 · 평균 넣은 돈 %.2f · 모델로 산 합 %+7.2f%% · 실제로 산 합 %+7.2f%% · 차이 %+6.2f%%p (하루 %+.3f, t %+.1f)" % (key, a[0], a[3] / a[0], a[1], a[2], a[2] - a[1], (a[2] - a[1]) / a[0], tstat(a[4])))
    with open(os.path.join(OUT, "mins_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")
    with open(os.path.join(OUT, "mins_rows.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)


# ---------------------------------------------------------------- M-C 시각
def timing_main():
    out_lines = []

    def P(s=""):
        print(s)
        out_lines.append(s)

    P("M-C 판정이 날 수 있는 시각")
    FB = {c: first_bars(c) for c in ("233740", "122630", "229200", "233160")}
    days = sorted(FB["233740"])
    leg = legs_of(days)
    late = {c: sorted(d for d, v in FB[c].items() if v[0] == "0902") for c in FB}
    either = sorted(set(late["233740"]) | set(late["122630"]))
    P("1분봉 %d일(%s ~ %s): 첫 봉이 09:02인 날 — %s" % (len(days), days[0], days[-1], " · ".join("%s %d일" % (c, len(late[c])) for c in FB)))
    P("  두 판단 종목(233740 · 122630) 가운데 하나라도 09:02: %d일(%.1f%%), 그 가운데 사는 날 %d / 사는 날 전체 %d" % (
        len(either), len(either) / len(days) * 100, sum(1 for d in either if leg.get(d, "?") != "?"), sum(1 for d in days if leg.get(d, "?") != "?")))
    P("  사는 날에 걸린 날: %s" % " ".join("%s(%s%s)" % (d, leg[d], "·233740도" if d in late["233740"] else "") for d in either if leg.get(d, "?") != "?"))
    fnd = [d for d in either if d <= FIND_MIN]
    P("  찾는 기간(~ %s) %d일 · 그 뒤 %d일" % (FIND_MIN, len(fnd), len(either) - len(fnd)))
    # 그림자 매매 실제 날
    P("\n그림자 매매 실제 날(판정 기록 shadow_<날>_live.jsonl · 원본 live_record_<날>.jsonl의 지수 첫 값)")
    sh = os.path.join(DATA, "shadow")
    for fn in sorted(os.listdir(sh)):
        if not (fn.startswith("shadow_") and fn.endswith("_live.jsonl")):
            continue
        d = fn.split("_")[1]
        ev = {"open": {}, "idx": {}, "dec": None, "early": None}
        with open(os.path.join(sh, fn), encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                k = r.get("kind")
                if k == "open":
                    ev["open"][r["code"]] = (r["t"], r.get("source", ""))
                elif k == "index_open":
                    ev["idx"][r["name"]] = r["t"]
                elif k == "decision" and ev["dec"] is None:
                    ev["dec"] = r
                elif k == "early_decision":
                    ev["early"] = r
        first0j = None
        rec = os.path.join(sh, "live_record_%s.jsonl" % d)
        if os.path.exists(rec):
            with open(rec, encoding="utf-8") as f:
                for ln in f:
                    if '"0J"' not in ln:
                        continue
                    i = ln.find('"type": "0J"')
                    j = ln.rfind('"20": "', 0, i)
                    t = ln[j + 7:j + 13] if j >= 0 else ""
                    if t >= "090000":
                        first0j = t
                        break
        dc = ev["dec"] or {}
        P("  %s: 시가 %s | 지수 시가 기록 %s · 원본의 지수 첫 값 %s | 판정 %s(걸린 계산 %s ms, 마지막 시가 뒤 %s초) %s%s" % (
            d, " ".join("%s %s%s" % (c, t, "(늦게 붙음)" if s else "") for c, (t, s) in sorted(ev["open"].items())) or "못 받음",
            " ".join("%s %s" % kv for kv in sorted(ev["idx"].items())) or "-", first0j or "-", dc.get("t"), dc.get("took_ms"), dc.get("latency_s"),
            "산다" if dc.get("go") else "쉰다", (" · 일찍 판정(지수 어림) %s" % ("산다" if ev["early"].get("go") else "쉰다")) if ev["early"] else ""))
    # preopen_err
    pe = os.path.join(sh, "preopen_err.json")
    if os.path.exists(pe):
        J = json.load(open(pe, encoding="utf-8"))
        P("\nM-E 9시 전 예상체결가(R8b, 쌓는 중 — 건드리지 않음): preopen_err.json %d일" % len(J))
        for d, v in sorted(J.items()):
            cs = v.get("codes", {})
            e = {c: cs[c].get("e10") for c in cs if cs[c].get("e10") is not None}
            cost = v.get("cost", {})
            P("  %s: 10초 전 예상체결가 → 시가 오차 %s | 지수 어림 오차 %s | 판정 때 매도 1호가 ÷ 시가 %s" % (
                d, (" ".join("%s %+.3f%%" % kv for kv in e.items()) or "없음(예상체결가를 못 받은 날)"),
                " ".join("%s %s" % (n, ("%+.3f%%" % x["err10"]) if x.get("err10") is not None else "-") for n, x in v.get("idx", {}).items()),
                " ".join("%s %+.3f%%" % (c, x["dec"]) for c, x in cost.items() if x.get("dec") is not None) or "-"))
    with open(os.path.join(OUT, "timing_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "ticks":
        ticks_main()
    elif mode == "mins":
        mins_main()
    elif mode == "timing":
        timing_main()
    else:
        print(__doc__)
