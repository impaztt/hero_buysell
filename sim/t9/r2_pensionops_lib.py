"""팀 9 둘째 바퀴 · pensionops 공통(2026-12-25). 주문 없음. 시험대 · 판정 파일은 읽기만 한다.

퇴직연금 추천 구성(229200 낮 0.7 × vw + 밤 B 0.5 × vw + 늘 두는 CD 30%)을 날마다 계좌 %로 굴린다.
sim/day_strats/t5_final.py의 daily("pen", nf=0.5, rest=False)와 같은 돈의 순서이고(찾는 기간에서 날마다 같은지 `python3 -m sim.t9.r2_pensionops_lib`이 맞대 본다),
거기에 손 주문에서 달라지는 것만 더했다:
  late      낮 층을 살 때마다 더 주는 값(한 단위 %, 늦게 산 값)
  late_px   {날: 산 값} — 그날의 낮 층을 이 값에 산 것으로(1시간봉 · 1분봉의 실제 값, 일봉 시가에 맞춘 것)
  day_mult  {날: 배수} — 그날의 낮 몫에 곱한다(칸 A 절반 · 쉬기)
  park_n    어제까지 쉰 날이 N일 이어졌으면 시가 단일가에 노는 돈을 CD로 옮기고, '산다'인 날 9시 1분 · 밤 B인 날 장 끝 전에 판다
  reuse     판 돈을 언제 다시 쓸 수 있는가: "S" 그날 바로 · "T1" 다음 거래일 · "T2" 이틀 뒤(결제일)
            낮 층과 밤 B가 겹치는 몫은 팔지 않고 그대로 든다(어느 가정에서도 돈이 묶이지 않는다). 비용은 팔고 다시 사는 것으로 물린다(t5_final과 같다)
잠금: T9_ROLE=verify가 아니면 일봉 구성은 2025-06-30, 1시간봉은 2025-12-31, 1분봉은 2026-06-30 뒤를 돌리지 않는다(clamp).
"""
import bisect
import csv
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim import day_eval as DE  # noqa: E402
from sim.t9 import exit_lib as L  # noqa: E402

DATA = DE.DATA
OUT = os.path.join(DATA, "team9", "r2_pensionops")
ROLE = os.environ.get("T9_ROLE", "explore")
LOCK_DAY, LOCK_HOUR, LOCK_MIN = "20250630", "20251231", "20260630"
CODE, CD = "229200", "357870"
FEE, SCD = 0.015, 0.01          # 수수료 한쪽 %, CD를 장중에 사고팔 때의 불리함 %
half = DE.half_tick


def clamp(b, lock):
    """탐색자는 잠근 날 뒤를 돌리지 않는다."""
    return b if ROLE == "verify" else min(b, lock)


# ---------------------------------------------------------------- 재료
_C = {}


def units(code=CODE, a="20220101", b=LOCK_DAY, x=1.0):
    """{날: {go, vw, o, c, px, day(낮 한 단위 %), nb, night(밤 한 단위 %), v5, tk}}. 값 · 비용은 t5_e3_size.units와 같다."""
    b = clamp(b, LOCK_MIN)
    key = (code, a, b, x)
    if key in _C:
        return _C[key]
    D = L.D()
    R = L.days(code, 1.0, a="20191101", b="99999999")           # 다음 날 시가를 얻으려고 넓게 읽고, 아래에서 a ~ b만 남긴다
    out = {}
    for k, u in enumerate(R):
        d = u["d"]
        if not a <= d <= b:
            continue
        o, c, v5 = u["o"], u["c"], u["v5"]
        px = o * (1 + x * (DE.SLIP_K * v5 + half(o)) / 100)
        t = {"go": u["go"], "leg": u["leg"], "vw": u["vw"], "o": o, "h": u["h"], "l": u["l"], "c": c, "px": px, "v5": v5, "tk": u["tk"], "x": x,
             "day": (c * (1 - x * FEE / 100) / (px * (1 + x * FEE / 100)) - 1) * 100, "nb": False, "night": 0.0}
        if k + 1 < len(R) and (ROLE == "verify" or R[k + 1]["d"] <= max(b, LOCK_DAY)):
            on = R[k + 1]["o"]
            t["nb"] = bool(u["nb"])
            t["night"] = (on * (1 - x * FEE / 100) / (c * (1 + x * (half(c) + 0.05) / 100) * (1 + x * FEE / 100)) - 1) * 100
            t["o_next"] = on
        out[d] = t
    _C[key] = out
    return out


def cd_moves():
    """{날: (전날 종가 → 시가, 시가 → 종가)} — TIGER CD금리투자KIS(357870), 이자를 재는 데만 쓴다(t5_final.cd_moves와 같은 종목)."""
    if "cd" not in _C:
        D = L.D()
        M, last = {}, None
        for i, d in enumerate(D.days):
            o, c = D.o[CD][i], D.c[CD][i]
            if o != o or c != c:
                continue
            if last:
                M[d] = (o / last - 1, c / o - 1)
            last = c
        _C["cd"] = M
    return _C["cd"]


def fz_table():
    """{날: fz} — 전날까지의 코스닥 현물 · 선물 외국인 순매수 z의 평균(sim/day_strats/t9_day_flowsize.py와 같은 식, 그날보다 앞선 날만 읽는다)."""
    if "fz" in _C:
        return _C["fz"]
    F = {}
    for name in ("KOSDAQ", "FUT"):
        X = {}
        with open(os.path.join(DATA, "newinfo", "flow", name + ".csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["foreign"] not in ("", None):
                    X[r["date"]] = float(r["foreign"])
        F[name] = (X, sorted(X))

    def z(name, day, n=60):
        X, ks = F[name]
        j = bisect.bisect_left(ks, day) - 1
        if j < n:
            return None
        w = [X[k] for k in ks[j - n + 1:j + 1]]
        sd = st.pstdev(w)
        return X[ks[j]] / sd if sd else None

    def fz(day):
        a, b = z("KOSDAQ", day), z("FUT", day)
        return None if a is None or b is None else (a + b) / 2
    _C["fz"] = fz
    return fz


# ---------------------------------------------------------------- 계좌
def compose(a="20220101", b=LOCK_DAY, x=1.0, day=0.7, nf=0.5, cap=0.7, keep=0.3, rest=False, late=0.0, late_px=None, day_mult=None,
            park_n=None, reuse="S", info=None, code=CODE):
    """{날: 계좌 손익 %}. 설명은 파일 머리."""
    b = clamp(b, LOCK_DAY)
    U, M = units(code, a, b, x), cd_moves()
    fee, sl = x * FEE / 100, x * (SCD + FEE) / 100
    lag = {"S": 0, "T1": 1, "T2": 2}[reuse]
    S = {"cash": 1.0, "keep": 0.0, "pool": 0.0, "pend": [], "night": None}
    I = {"낮": 0, "밤": 0, "주문 날": set(), "주문": 0, "CD 비용": 0.0, "못 산 낮 몫": 0.0, "못 산 밤 몫": 0.0, "낮 몫": 0.0, "밤 몫": 0.0}
    E0, out, n, restc = 1.0, {}, 0, 0

    def order(d, k=1):
        I["주문 날"].add(d)
        I["주문"] += k

    def credit(z, n):
        if lag == 0:
            S["cash"] += z
        else:
            S["pend"].append((n + lag, z))

    def equity():
        return S["cash"] + S["keep"] + S["pool"] + sum(z for _, z in S["pend"]) + (S["night"][0] if S["night"] else 0.0)

    def sell_cd(need, n, d):
        z = min(S["pool"], need / (1 - sl))
        if z <= 1e-12:
            return
        got = z * (1 - sl)
        S["pool"] -= z
        credit(got, n)
        I["CD 비용"] += (z - got) / E0
        order(d)

    def buy_cd(z, cost, d):
        if z > 0.02 * E0:
            S["cash"] -= z
            S["pool"] += z * (1 - cost)
            I["CD 비용"] += z * cost / E0
            order(d)

    for d in sorted(U):
        u, (m1, m2) = U[d], M.get(d, (0.0, 0.0))
        S["keep"], S["pool"] = S["keep"] * (1 + m1), S["pool"] * (1 + m1)
        if S["pend"]:
            S["cash"] += sum(z for k, z in S["pend"] if k <= n)
            S["pend"] = [(k, z) for k, z in S["pend"] if k > n]
        if n == 0 and keep:
            S["keep"], S["cash"] = keep * (1 - fee), S["cash"] - keep
        if rest or (park_n and restc >= park_n):
            buy_cd(S["cash"], fee, d)                                  # 시가 단일가: 노는 돈을 CD로
        if S["night"]:
            credit(S["night"][0] * (1 + S["night"][1] / 100), n)       # 밤에 산 것을 시가 단일가에 판 돈
            S["night"] = None
            order(d)
        w, v, r = 0.0, 0.0, 0.0
        E = equity()
        if u["go"]:
            restc = 0
            w = min(cap, day * u["vw"]) * (day_mult.get(d, 1.0) if day_mult else 1.0)
            if park_n and S["pool"] and not w:
                pass                                                   # 낮 몫이 0인 날은 CD를 그대로 둔다
            if w > 0:
                if w * E > S["cash"] and S["pool"]:
                    sell_cd(w * E - S["cash"], n, d)
                v = min(w * E, max(0.0, S["cash"]))
                r = u["day"] - late
                if late_px and d in late_px:
                    p = late_px[d]
                    r = (u["c"] * (1 - fee) / (p * (1 + fee)) - 1) * 100
                I["낮"] += 1
                I["낮 몫"] += w
                I["못 산 낮 몫"] += max(0.0, w - v / E)
                if v > 0:
                    S["cash"] -= v
                    order(d, 2)                                        # 9시 1분 매수 + 종가 단일가 매도
        else:
            restc += 1
        if rest:
            buy_cd(max(0.0, S["cash"]), sl, d)                         # 낮 층에 안 쓰는 현금은 9시 1분에 CD로
        S["keep"], S["pool"] = S["keep"] * (1 + m2), S["pool"] * (1 + m2)
        got = v * (1 + r / 100)                                        # 종가 단일가에 판 낮 층
        E = equity() + got
        wn = min(cap, nf * u["vw"]) if u["nb"] and nf else 0.0
        z = 0.0
        if wn:
            kept = min(wn * E, got)                                    # 겹치는 몫은 팔지 않고 든다
            more = wn * E - kept
            if more > S["cash"] and S["pool"]:
                sell_cd(more - S["cash"], n, d)
            add = min(more, max(0.0, S["cash"]))
            S["cash"] -= add
            z = kept + add
            got -= kept
            I["밤"] += 1
            I["밤 몫"] += wn
            I["못 산 밤 몫"] += max(0.0, wn - z / E)
            if add > 0 or (kept > 0 and v == 0):
                order(d)
        if got > 0:
            credit(got, n)
        if z > 0:
            S["night"] = (z, u["night"])
        E = equity()
        out[d] = (E / E0 - 1) * 100
        E0, n = E, n + 1
    if info is not None:
        months = len({d[:6] for d in out}) or 1
        info.update({"낮": I["낮"], "밤": I["밤"], "주문 날/월": len(I["주문 날"]) / months, "주문/월": I["주문"] / months, "CD 비용": I["CD 비용"] * 100,
                     "못 산 낮 몫 %": 100 * I["못 산 낮 몫"] / I["낮 몫"] if I["낮 몫"] else 0.0, "못 산 밤 몫 %": 100 * I["못 산 밤 몫"] / I["밤 몫"] if I["밤 몫"] else 0.0,
                     "달": months, "n": n})
    return out


# ---------------------------------------------------------------- 채점 · 쓰기
def stats(R, a="0", b="9"):
    v = [r for d, r in sorted(R.items()) if a <= d <= b]
    if not v:
        return {"합": 0.0, "1년": 0.0, "폭": 0.0, "최악일": 0.0, "no10": 0.0, "n": 0}
    E = pk = 1.0
    m = 0.0
    for r in v:
        E *= 1 + r / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    no10 = (E / math.prod(1 + r / 100 for r in sorted(v)[-10:]) - 1) * 100
    return {"합": (E - 1) * 100, "1년": (E ** (245 / len(v)) - 1) * 100, "폭": m * 100, "최악일": min(v), "no10": no10, "n": len(v)}


def paired(c, b):
    d = [x - y for x, y in zip(c, b)]
    n = len(d)
    if n < 3:
        return 0.0, 0.0
    m = sum(d) / n
    v = sum((x - m) ** 2 for x in d) / (n - 1)
    return m, (m / math.sqrt(v / n) if v > 0 else 0.0)


def write_csv(name, rows):
    """rows: [(d, base, cand)] → collect/data/team9/r2_pensionops/<name>.csv"""
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name + ".csv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for d, b, c in rows:
            w.writerow([d, "%.5f" % b, "%.5f" % c])
    return p


def cli(run, default_from, lock):
    """얼린 후보 스크립트의 공통 명령줄: --from --to --csv. run(a, b) → [(날, base, cand)]"""
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", default=default_from)
    ap.add_argument("--to", dest="b", default="99999999")
    ap.add_argument("--csv")
    g = ap.parse_args()
    b = clamp(g.b, lock)
    if b != g.b and g.b != "99999999":
        print("탐색자 잠금: --to %s → %s (T9_ROLE=verify면 그대로 돈다)" % (g.b, b))
    rows = run(g.a, b)
    if g.csv:
        os.makedirs(os.path.dirname(os.path.abspath(g.csv)), exist_ok=True)
        with open(g.csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for d, x, y in rows:
                w.writerow([d, "%.5f" % x, "%.5f" % y])
    if rows:
        sb, sc = sum(r[1] for r in rows), sum(r[2] for r in rows)
        m, t = paired([r[2] for r in rows], [r[1] for r in rows])
        print("%s ~ %s  %d일  기준 %+.2f%%  후보 %+.2f%%  차이 %+.2f%%p (하루 %+.4f, t %+.2f)  바뀐 날 %d" % (
            rows[0][0], rows[-1][0], len(rows), sb, sc, sc - sb, m, t, sum(1 for r in rows if abs(r[1] - r[2]) > 1e-9)))
    else:
        print("날 없음")
    return rows


def check():
    """찾는 기간에서 t5_final.daily("pen", nf=0.5, rest=False)와 날마다 같은가(가정 S, 옮기기 없음)."""
    sys.path.insert(0, os.path.join(ROOT, "sim", "day_strats"))
    import t5_final as F
    ok = True
    for nm, mine, theirs in (("지금 추천(낮 + 밤 B 0.5 + CD 30%)", dict(), dict(nf=0.5, rest=False)),
                             ("밤 없음", dict(nf=0.0), dict(nf=0.0, rest=False)),
                             ("낮 없음", dict(day=0.0), dict(day=0.0, nf=0.5, rest=False)),
                             ("노는 돈 모두 CD", dict(rest=True), dict(nf=0.5, rest=True)),
                             ("비용 두 배", dict(x=2.0), dict(nf=0.5, rest=False, x=2.0))):
        A = compose("20220101", LOCK_DAY, **mine)
        B = F.daily("pen", "20220101", LOCK_DAY, **theirs)
        ds = sorted(set(A) & set(B))
        mx = max(abs(A[d] - B[d]) for d in ds)
        wd = max(ds, key=lambda d: abs(A[d] - B[d]))
        sa, sb = stats(A), F.stats(B)
        print("%-32s 날 %d / %d · 하루 차이 가장 큰 값 %.5f%%p(%s) · 합 %+.2f / %+.2f · 폭 %.2f / %.2f" % (nm, len(A), len(B), mx, wd, sa["합"], sb["합"], sa["폭"], sb["폭"]))
        ok = ok and mx < 0.02 and len(A) == len(B)
    return ok


if __name__ == "__main__":
    sys.exit(0 if check() else 1)
