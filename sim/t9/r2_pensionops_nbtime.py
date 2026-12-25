"""팀 9 둘째 바퀴 · pensionops · H2: 밤 B의 판정을 장 끝 전에 내면(손 주문) 같은 밤을 고르는가. 주문 없음.

지금 규칙(백테스트): 코스닥 지수의 '종가' 등락 ÷ 직전 5일 하루 폭 < −0.8 이고 앞날 VIX ≥ 20 → 종가 단일가에 229200 0.5 × vw를 사서 다음 날 시가 단일가에 판다.
손으로 주문하면 종가를 보고 살 수 없다. T시의 지수로 판정하고 15:20 ~ 15:30에 종가 단일가 주문을 넣거나(가), T시에 바로 시장가로 산다(나).

  얼린 값(운용 규칙): T = 15:00, c = −0.8, 사는 법 = 종가 단일가(가)     ← FROZEN. 검증자는 이 값을 바꾸지 않는다(--buy mkt는 등록한 다른 사는 법: 15:00 시장가)
  python3 -m sim.t9.r2_pensionops_nbtime --from 20251201 --to 20260630 --csv 파일     # run(a, b) → [(날, base, cand)] 계좌 대비 %
  python3 -m sim.t9.r2_pensionops_nbtime --table                                       # 등록한 값 전부(탐색자: 2026-06-30까지만)
  python3 -m sim.t9.r2_pensionops_nbtime --proxy                                       # 대용: 229200 1시간봉으로 2023-12-21 ~ 2025-12-31

값: 코스닥 지수 1분봉(collect/data/kiwoom_idxmin_101.csv, 2025-12-01 ~). 'T시의 값' = T에 끝난 1분봉의 종가(15:19 = 15:18 ~ 15:19 봉).
229200 1분봉은 그날 일봉 시가에 맞춘다. base · cand는 그날 산 밤의 계좌 손익(min(0.7, 0.5 × vw) × 밤 한 단위 %), 안 산 날은 0.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim.t9 import r2_pensionops_lib as P  # noqa: E402
from sim.t9 import exit_lib as L  # noqa: E402

FROZEN = {"T": "1500", "c": -0.8, "buy": "close"}
TIMES = ("1430", "1500", "1510", "1519")
NF, CAP = 0.5, 0.7
_C = {}


def idx_minutes():
    """{날: {끝나는 시각: 값}} 코스닥 지수 1분봉(값 ÷ 100)."""
    if "im" not in _C:
        R = {}
        nxt = lambda t: "%02d%02d" % divmod(int(t[:2]) * 60 + int(t[2:]) + 1, 60)
        with open(os.path.join(P.DATA, "kiwoom_idxmin_101.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                R.setdefault(r["tm"][:8], {})[nxt(r["tm"][8:12])] = float(r["c"]) / 100
        _C["im"] = R
    return _C["im"]


def etf_minutes(code=P.CODE):
    if ("em", code) not in _C:
        from sim import exit_study as X
        _C[("em", code)] = X.min_paths(code)
    return _C[("em", code)]


def asof(M, T, back=30):
    """T에 끝난 봉의 값. 없으면 T보다 앞선 back분 안의 마지막 값(그 시각에 화면에 보이는 값. 2026-06-08은 14:40 ~ 15:07의 지수 봉이 없다)."""
    m = int(T[:2]) * 60 + int(T[2:])
    for k in range(back + 1):
        v = M.get("%02d%02d" % divmod(m - k, 60))
        if v is not None:
            return v
    return None


def z_parts(day):
    """(전날 지수 종가, 직전 5일 하루 폭 평균 %, 앞날 VIX) — 아침에 이미 아는 값. L.night_b와 같은 식."""
    d = L.D()
    K = d.idx.get("KOSDAQ", {})
    i = d.pos.get(day)
    if i is None or i < 6 or d.days[i - 1] not in K:
        return None
    rng = []
    for j in range(1, 6):
        b = K.get(d.days[i - j])
        if b and b[0]:
            rng.append((b[1] - b[2]) / b[0] * 100)
    if len(rng) < 3:
        return None
    return K[d.days[i - 1]][3], sum(rng) / len(rng), L.vix_before(day)


def table(a, b, times=TIMES, cs=(-0.8,), proxy=False):
    """날마다 {d, nb_close, z_close, z[T], wn, night(종가 단일가 매수), night_T[T](T시 시장가 매수)}"""
    b = P.clamp(b, P.LOCK_HOUR if proxy else P.LOCK_MIN)
    U = P.units(P.CODE, a, b)
    d0 = L.D()
    K = d0.idx.get("KOSDAQ", {})
    out = []
    if proxy:
        from sim import exit_study as X
        HP = X.hour_paths(P.CODE)
    else:
        IM, EM = idx_minutes(), etf_minutes()
    for d in sorted(U):
        u = U[d]
        zp = z_parts(d)
        if zp is None or "o_next" not in u or d not in K:
            continue
        pc, w5, vx = zp
        row = {"d": d, "vix": vx, "w5": w5, "z_close": (K[d][3] / pc - 1) * 100 / w5, "nb_close": bool(u["nb"]), "wn": min(CAP, NF * u["vw"]),
               "night": u["night"], "z": {}, "night_T": {}, "go": u["go"]}
        fee = P.FEE / 100
        if proxy:
            B = HP.get(d)
            if not B or len(B) < 5 or B[0][1] <= 0:
                continue
            k = u["o"] / B[0][1]
            last = B[-1]
            for T, pv in (("1400", last[1] * k), ("1500", last[4] * k)):
                if last[0] != "1500":
                    continue
                row["z"][T] = (K[d][3] * (pv / u["c"]) / pc - 1) * 100 / w5      # 지수_T ≈ 지수 종가 × (ETF_T ÷ ETF 종가)
                row["night_T"][T] = (u["o_next"] * (1 - fee) / ((pv + u["tk"]) * (1 + fee)) - 1) * 100
        else:
            if d not in IM or d not in EM:
                continue
            first, bars = EM[d]
            k = u["o"] / first[1] if first[1] > 0 else 1.0
            at = {x[0]: x[4] * k for x in bars}
            for T in times:
                iv, ev = asof(IM[d], T), asof(at, T)                   # 그 분의 봉이 빠진 날은 30분 안의 앞선 값
                if iv is not None:
                    row["z"][T] = (iv / pc - 1) * 100 / w5
                if ev is not None:
                    row["night_T"][T] = (u["o_next"] * (1 - fee) / ((ev + u["tk"]) * (1 + fee)) - 1) * 100
            row["idx_close_min"] = IM[d].get("1531") or IM[d].get("1530")
            row["idx_close_day"] = K[d][3]
        out.append(row)
    return out


def run(a="20251201", b="99999999", T=None, c=None, buy=None):
    """[(날, base, cand)] — base: 종가로 판정 · 종가 단일가 매수, cand: 얼린 값(T시 판정)"""
    T, c, buy = T or FROZEN["T"], FROZEN["c"] if c is None else c, buy or FROZEN["buy"]
    rows = []
    run.table = table(a, b)
    for r in run.table:
        base = r["wn"] * r["night"] if r["nb_close"] else 0.0
        cand = 0.0
        if T in r["z"] and r["z"][T] < c and r["vix"] is not None and r["vix"] >= 20:
            cand = r["wn"] * (r["night"] if buy == "close" else r["night_T"].get(T, r["night"]))
        rows.append((r["d"], base, cand))
    return rows


def show(R, times, cs_at, label):
    n_days = len(R)
    vix_days = sum(1 for r in R if r["vix"] is not None and r["vix"] >= 20)
    base = [r for r in R if r["nb_close"]]
    sb = sum(r["wn"] * r["night"] for r in base)
    print("%s  %s ~ %s  %d일 · 앞날 VIX ≥ 20인 날 %d(%.0f%%) · 종가 판정 밤 %d · 기준 계좌 손익 합 %+.2f%% (밤 평균 한 단위 %+.3f%%, 이익 %d밤)" % (
        label, R[0]["d"], R[-1]["d"], n_days, vix_days, 100 * vix_days / n_days, len(base), sb,
        sum(r["night"] for r in base) / len(base) if base else 0.0, sum(1 for r in base if r["night"] > 0)))
    n = 0
    for T in times:
        for c in cs_at.get(T, (-0.8,)):
            pick = [r for r in R if T in r["z"] and r["z"][T] < c and r["vix"] is not None and r["vix"] >= 20]
            both = [r for r in pick if r["nb_close"]]
            miss = [r for r in base if r not in pick]
            wrong = [r for r in pick if not r["nb_close"]]
            s_close = sum(r["wn"] * r["night"] for r in pick)
            s_mkt = sum(r["wn"] * r["night_T"].get(T, r["night"]) for r in pick)
            n += 2
            print("  T %s c %+.1f  고른 밤 %2d · 같은 밤 %2d/%2d(%.0f%%) · 놓친 밤 %2d(손익 %+.2f) · 잘못 산 밤 %2d(손익 %+.2f) | (가) 종가 단일가 %+.2f%% (기준의 %s) · (나) T시 시장가 %+.2f%% (%s)" % (
                T, c, len(pick), len(both), len(base), 100 * len(both) / len(base) if base else 0, len(miss), sum(r["wn"] * r["night"] for r in miss),
                len(wrong), sum(r["wn"] * r["night"] for r in wrong), s_close, "%.0f%%" % (100 * s_close / sb) if abs(sb) > 1e-9 else "-",
                s_mkt, "%.0f%%" % (100 * s_mkt / sb) if abs(sb) > 1e-9 else "-"))
            if miss or wrong:
                print("      놓친 밤: %s" % " ".join("%s(z_T %+.2f → 종가 %+.2f, %+.2f)" % (r["d"][2:], r["z"][T], r["z_close"], r["wn"] * r["night"]) for r in miss if T in r["z"]))
                print("      잘못 산 밤: %s" % " ".join("%s(z_T %+.2f → 종가 %+.2f, %+.2f)" % (r["d"][2:], r["z"][T], r["z_close"], r["wn"] * r["night"]) for r in wrong))
    return n


def near(R, T, band=0.15):
    """T시의 z가 문턱(−0.8)에서 band 안인 날(VIX ≥ 20인 날만) — 판정이 뒤집힐 수 있어 15:19에 다시 봐야 하는 날."""
    V = [r for r in R if r["vix"] is not None and r["vix"] >= 20 and T in r["z"]]
    N = [r for r in V if abs(r["z"][T] + 0.8) < band]
    flip = [r for r in N if (r["z"][T] < -0.8) != r["nb_close"]]
    allflip = [r for r in V if (r["z"][T] < -0.8) != r["nb_close"]]
    return len(V), len(N), len(flip), len(allflip)


def main():
    import argparse
    buy = None
    if "--buy" in sys.argv:                                            # --buy mkt: 15:00에 바로 시장가로(등록한 다른 사는 법)
        i = sys.argv.index("--buy")
        buy = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", default="20251201")
    ap.add_argument("--to", dest="b", default="99999999")
    ap.add_argument("--csv")
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--proxy", action="store_true")
    g = ap.parse_args()
    if g.table:
        R = table(g.a, g.b)
        bad = [r for r in R if r.get("idx_close_min") and abs(r["idx_close_min"] / r["idx_close_day"] - 1) > 0.0005]
        print("지수 1분봉의 마지막 값 대 일봉 종가: %d일 가운데 0.05%% 넘게 다른 날 %d" % (len(R), len(bad)))
        n = show(R, TIMES, {"1500": (-0.7, -0.8, -0.9)}, "[지수 1분봉]")
        for T in TIMES:
            v, m, f, af = near(R, T)
            print("  T %s: VIX ≥ 20인 %d일 가운데 문턱 ± 0.15 안 %d일(그 가운데 종가 판정과 다른 날 %d) · 띠 밖까지 다른 날 모두 %d" % (T, v, m, f, af))
        # 대용이 맞는가: 같은 기간에 229200 값으로 어림한 z와 진짜 z
        EM = etf_minutes()
        U = P.units(P.CODE, g.a, P.clamp(g.b, P.LOCK_MIN))
        err = []
        for r in R:
            first, bars = EM[r["d"]]
            k = U[r["d"]]["o"] / first[1]
            at = {x[0]: x[4] * k for x in bars}
            if "1500" in at and "1500" in r["z"]:
                zc = r["z_close"] * r["w5"] / 100 + 1
                zp = (zc * at["1500"] / U[r["d"]]["c"] - 1) * 100 / r["w5"]
                err.append((zp - r["z"]["1500"], r))
        if err:
            e = [abs(x[0]) for x in err]
            dis = sum(1 for x, r in err if r["vix"] is not None and r["vix"] >= 20 and ((r["z"]["1500"] < -0.8) != (r["z"]["1500"] + x < -0.8)))
            print("  대용 점검(15:00): 229200으로 어림한 z − 진짜 z의 |차이| 평균 %.3f · 가장 큰 값 %.3f · 판정이 갈린 날 %d / %d" % (sum(e) / len(e), max(e), dis, len(err)))
        print("시험 수 %d" % n)
        return
    if g.proxy:
        R = table("20231221" if g.a == "20251201" else g.a, g.b, proxy=True)
        n = show(R, ("1400", "1500"), {}, "[대용: 229200 1시간봉]")
        for T in ("1400", "1500"):
            v, m, f, af = near(R, T)
            print("  T %s: VIX ≥ 20인 %d일 가운데 문턱 ± 0.15 안 %d일(그 가운데 종가 판정과 다른 날 %d) · 다른 날 모두 %d" % (T, v, m, f, af))
        print("시험 수 %d" % n)
        return
    rows = P.cli(lambda a, b: run(a, b, buy=buy), "20251201", P.LOCK_MIN)
    if rows:
        T, c = FROZEN["T"], FROZEN["c"]
        R = {r["d"]: r for r in run.table}
        base = [d for d, x, y in rows if R[d]["nb_close"]]
        pick = [d for d, x, y in rows if T in R[d]["z"] and R[d]["z"][T] < c and R[d]["vix"] is not None and R[d]["vix"] >= 20]
        both = [d for d in pick if d in base]
        print("종가 판정 밤 %d · %s:%s 판정 밤 %d · 같은 밤 %d(%.0f%%) · 놓친 밤 %d · 잘못 산 밤 %d" % (
            len(base), T[:2], T[2:], len(pick), len(both), 100 * len(both) / len(base) if base else 0.0, len(base) - len(both), len(pick) - len(both)))


if __name__ == "__main__":
    main()
