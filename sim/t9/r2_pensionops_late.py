"""팀 9 둘째 바퀴 · pensionops · M-A · H1 · H3 · H6: 손으로 주문할 때의 시각(낮 층). 주문 없음.

  얼린 값(운용 규칙): 낮 층의 주문 시한 T = 9:30 — '산다'인 날 9:30까지 시장가로 산다. 넘기면 그날은 사지 않는다.     ← FROZEN
  python3 -m sim.t9.r2_pensionops_late --from 20251201 --to 20260630 --csv 파일      # run(a, b) → [(산 날, base, cand)] 계좌 대비 %
        base = 9시 1분 모델 값에 산 것(w × 종가 매도 손익), cand = 9:30에 끝난 1분봉의 종가 + 한 칸에 산 것. 판 값은 둘 다 종가 단일가
  python3 -m sim.t9.r2_pensionops_late --from 20231221 --to 20251231 --T 1000 --hour   # '늦으면'의 숫자: 10시(1시간봉)
  python3 -m sim.t9.r2_pensionops_late --study                                         # M-A(첫 바퀴 재현) · H1 · H3 · H6 표(탐색자 잠금 안에서만)

산 날 · 산 값 · 넣는 돈은 sim/t9/exit_lib.days(시험대와 같은 식, DAY_EVAL_LOCK과 상관없이 날짜 인자로만 자른다).
장중 봉(실제 값)은 sim.exit_study.align으로 그날 일봉 시가에 맞춘다.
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
from sim import exit_study as X  # noqa: E402

FROZEN = {"T": "0930"}
FRAC = 0.7
MIN_T = ("0902", "0905", "0910", "0920", "0930", "0940", "0950", "1000")
_C = {}


def buy_days(code, a, b):
    """산 날의 표(exit_study.buy_days와 같은 열)."""
    out = []
    for u in L.days(code, FRAC, a=a, b=b):
        if u["go"]:
            out.append(dict(u, base=L.day_ret(u)))
    return out


def mpaths(code, G):
    k = ("m", code)
    if k not in _C:
        _C[k] = X.min_paths(code)
    return X.align({g["d"]: _C[k][g["d"]] for g in G if g["d"] in _C[k]}, G)


def hpaths(code, G):
    k = ("h", code)
    if k not in _C:
        _C[k] = X.hour_paths(code)
    return X.align({g["d"]: _C[k][g["d"]] for g in G if g["d"] in _C[k]}, G)


def at_min(first, bars):
    at = {"0901": first[4]}
    at.update({b[0]: b[4] for b in bars})
    return at


def run(a="20251201", b="99999999", T=None, hour=False, code=P.CODE):
    """[(산 날, base, cand)] — T시에 시장가로 산 것 대 9시 1분 모델"""
    T = T or FROZEN["T"]
    b = P.clamp(b, P.LOCK_HOUR if hour else P.LOCK_MIN)
    G = buy_days(code, a, b)
    rows = []
    if hour:
        HP = hpaths(code, G)
        for g in G:
            B = HP.get(g["d"])
            if not B or len(B) < 5:
                continue
            v = {x[0]: x[4] for x in B}
            if T in v:
                px = min(g["h"], max(g["l"], v[T])) + g["tk"]
                rows.append((g["d"], g["w"] * g["base"], g["w"] * X.ret(px, g["c"])))
        return rows
    MP = mpaths(code, G)
    for g in G:
        if g["d"] not in MP:
            continue
        at = at_min(*MP[g["d"]])
        if T in at:
            rows.append((g["d"], g["w"] * g["base"], g["w"] * X.ret(at[T] + g["tk"], g["c"])))
    return rows


def summ(rows):
    b, c = [r[1] for r in rows], [r[2] for r in rows]
    m, t = P.paired(c, b)
    h = len(rows) // 2
    df = sorted((y - x for x, y in zip(b, c)), reverse=True)
    return {"n": len(rows), "base": sum(b), "cand": sum(c), "diff": sum(c) - sum(b), "m": m, "t": t, "share": sum(c) / sum(b) if abs(sum(b)) > 1e-9 else float("nan"),
            "worst": min(c) if c else 0.0, "h1": sum(c[:h]) - sum(b[:h]), "h2": sum(c[h:]) - sum(b[h:]), "ex2": sum(df[2:]), "win": sum(1 for x in c if x > 0)}


def old_csv(name):
    p = os.path.join(P.DATA, "team9", "pension", name + ".csv")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return {r["d"]: (float(r["base"]), float(r["cand"])) for r in csv.DictReader(f)}


def study():
    n = 0
    print("== M-A 첫 바퀴 P1 · P2의 재현(맞춘 값) ==")
    for code in ("229200", "232080", "069500", "091160"):
        for kind, times in (("p1", ("0901", "0902", "0905", "0910", "0920", "0930", "0940", "0950", "1000", "1100", "1300")), ("p2", ("1000", "1100", "1200", "1300", "1400"))):
            mx, cnt, miss = 0.0, 0, 0
            for T in times:
                a, b = ("20251201", P.LOCK_MIN) if kind == "p1" else ("20231221", P.LOCK_HOUR)
                R = run(a, b, T=T, hour=(kind == "p2"), code=code)
                O = old_csv("%s_%s_%s" % (kind, code, T))
                if O is None:
                    miss += 1
                    continue
                for d, x, y in R:
                    if d in O:
                        mx = max(mx, abs(O[d][0] - x), abs(O[d][1] - y))
                        cnt += 1
                    else:
                        miss += 1
                miss += len(set(O) - {r[0] for r in R})
            print("  %s %s  맞댄 날 × 시각 %d · 한쪽에만 %d · 하루 값 차이 가장 큰 값 %.5f%%p" % (kind, code, cnt, miss, mx))
    print("\n== H1 낮 층의 주문 시한(229200 70%%, 1분봉 산 날 2025-12-01 ~ %s) ==" % P.clamp("99999999", P.LOCK_MIN))
    for T in ("0901",) + MIN_T:
        R = run("20251201", P.LOCK_MIN, T=T)
        s = summ(R)
        n += T != "0901"
        print("  %s  산 날 %2d · base %+6.2f · 그 시각 %+6.2f(기준의 %3.0f%%) · 차 %+6.2f(하루 %+.3f, t %+.1f) · 이익 %2d일 · 가장 나쁜 날 %+.2f · 앞/뒤 %+.2f / %+.2f · 좋은 이틀 빼면 %+.2f" % (
            T, s["n"], s["base"], s["cand"], 100 * s["share"], s["diff"], s["m"], s["t"], s["win"], s["worst"], s["h1"], s["h2"], s["ex2"]))
        P.write_csv("h1_min_%s" % T, R)
    print("  1시간봉 산 날 2023-12-21 ~ %s" % P.clamp("99999999", P.LOCK_HOUR))
    for T in ("1000", "1100"):
        R = run("20231221", P.LOCK_HOUR, T=T, hour=True)
        s = summ(R)
        n += T == "1000"
        ys = sorted({r[0][:4] for r in R})
        print("  %s  산 날 %2d · base %+6.2f · 그 시각 %+6.2f(기준의 %3.0f%%) · 차 %+6.2f(하루 %+.3f, t %+.1f) · 이익 %2d일 · 해마다 %s" % (
            T, s["n"], s["base"], s["cand"], 100 * s["share"], s["diff"], s["m"], s["t"], s["win"],
            " ".join("%s %+.1f→%+.1f" % (y, sum(r[1] for r in R if r[0][:4] == y), sum(r[2] for r in R if r[0][:4] == y)) for y in ys)))
        P.write_csv("h1_hour_%s" % T, R)

    print("\n== H3 종가 단일가 매도를 못 넣는 날(229200 1분봉, 2025-12-01 ~ %s) ==" % P.clamp("99999999", P.LOCK_MIN))
    b = P.clamp("99999999", P.LOCK_MIN)
    ALL = [dict(u, base=L.day_ret(u)) for u in L.days(P.CODE, FRAC, a="20251201", b=b)]
    MP = mpaths(P.CODE, ALL)
    for T in ("1510", "1515", "1519"):
        d_all, d_buy, acct = [], [], []
        for u in ALL:
            if u["d"] not in MP:
                continue
            at = at_min(*MP[u["d"]])
            if T not in at:
                continue
            x = ((at[T] - u["tk"]) / u["c"] - 1) * 100            # 그 시각 시장가(한 칸 불리) ÷ 종가 단일가
            d_all.append(x)
            if u["go"]:
                d_buy.append(x)
                acct.append((u["d"], u["w"] * u["base"], u["w"] * X.ret(u["px"], at[T] - u["tk"])))
        sa, sb = L.tstat(d_all), L.tstat(d_buy)
        s = summ(acct)
        n += 1
        print("  %s 시장가 − 종가 단일가: 모든 날 %s | 산 날 %s | 계좌(산 날 %d): base %+.2f → %+.2f (차 %+.2f, t %+.1f)" % (
            T, L.fmt(sa), L.fmt(sb), s["n"], s["base"], s["cand"], s["diff"], s["t"]))
        P.write_csv("h3_sell_%s" % T, acct)
    tk = [u["tk"] / u["c"] * 100 for u in ALL]
    print("  229200 한 칸 = 종가의 %.3f%%(가운데 값)" % sorted(tk)[len(tk) // 2])
    # 아예 못 판 날: 다음 날 시가 단일가에(일봉, 찾는 기간의 산 날)
    U = P.units(P.CODE, "20220101", P.LOCK_DAY)
    nts = [(d, (u["o_next"] / u["c"] - 1) * 100, min(0.7, FRAC * u["vw"])) for d, u in sorted(U.items()) if u["go"] and "o_next" in u]
    s = L.tstat([x[1] for x in nts])
    sa = L.tstat([x[1] * x[2] for x in nts])
    n += 1
    print("  못 판 날 → 다음 날 시가 단일가(일봉 2022-01 ~ 2025-06 산 날의 밤): 한 단위 %s | 계좌 %s" % (L.fmt(s), L.fmt(sa)))
    nb = [(d, (u["o_next"] / u["c"] - 1) * 100) for d, u in sorted(U.items()) if u["go"] and "o_next" in u and not u["nb"]]
    print("    그 가운데 밤 B가 아닌 밤만: %s" % L.fmt(L.tstat([x[1] for x in nb])))

    print("\n== H6 깎아 둔 몫(0.7 − w)을 9시 1분 → 11시만 들기(229200 1시간봉, 산 날 2023-12-21 ~ %s) ==" % P.clamp("99999999", P.LOCK_HOUR))
    G = buy_days(P.CODE, "20231221", P.clamp("99999999", P.LOCK_HOUR))
    HP = hpaths(P.CODE, G)
    rows, same, used = [], [], 0
    for g in G:
        B = HP.get(g["d"])
        if not B or len(B) < 5:
            continue
        v = {x[0]: x[4] for x in B}
        if "1100" not in v:
            continue
        ex = max(0.0, FRAC - g["w"])
        p11 = min(g["h"], max(g["l"], v["1100"])) - g["tk"]
        add = ex * X.ret(g["px"], p11)
        used += ex > 1e-9
        rows.append((g["d"], g["w"] * g["base"], g["w"] * g["base"] + add))
        same.append((g["d"], FRAC * g["base"], g["w"] * g["base"] + add))        # 같은 돈 기준선: 깎지 않고 0.7을 종가까지
    P.write_csv("h6_cut_1100", rows)
    P.write_csv("h6_cut_1100_samemoney", same)
    s, s2 = summ(rows), summ(same)
    df = sorted((r[2] - r[1] for r in rows), reverse=True)
    n += 1
    print("  산 날 %d(깎인 날 %d, 깎인 몫 평균 %.3f) · base %+.2f → %+.2f · 차 %+.2f(하루 %+.4f, t %+.1f) · 좋은 10일 빼면 %+.2f · 가장 나쁜 날 %+.2f → %+.2f · 앞/뒤 %+.2f / %+.2f" % (
        s["n"], used, sum(max(0.0, FRAC - g["w"]) for g in G) / len(G), s["base"], s["cand"], s["diff"], s["m"], s["t"], sum(df[10:]),
        min(r[1] for r in rows), min(r[2] for r in rows), s["h1"], s["h2"]))
    print("  같은 돈 기준선(깎지 않고 0.7을 종가까지 %+.2f)과의 차 %+.2f(t %+.1f)" % (s2["base"], s2["diff"], s2["t"]))
    print("\n시험 수 %d" % n)


def main():
    if "--study" in sys.argv:
        return study()
    T, hour = None, "--hour" in sys.argv
    if "--T" in sys.argv:
        i = sys.argv.index("--T")
        T = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    if hour:
        sys.argv.remove("--hour")
    P.cli(lambda a, b: run(a, b, T=T, hour=hour), "20231221" if hour else "20251201", P.LOCK_HOUR if hour else P.LOCK_MIN)


if __name__ == "__main__":
    main()
