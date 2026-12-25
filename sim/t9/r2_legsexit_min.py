"""팀 9 둘째 바퀴 · legsexit — 1분봉으로만 되는 것(D의 10:30 · I · J · H). 주문 없음.
찾는 기간: 1분봉 2025-12-01 ~ 2026-06-30, 사팔사팔 1분봉 시험대 ~ 2026-09-30. 그 뒤의 봉은 읽은 뒤 날짜로 걸러 쓰지도 찍지도 않는다.

  python3 -m sim.t9.r2_legsexit_min

D   9시 1분 → 10:00 · 10:30 · 11:00에 전부(위험 대비)          I  9:05 · 9:15 · 9:30에 사서 10:00 · 10:30에 파는 한 번짜리
J   밤 B 판정을 14:30 · 15:00 · 15:19의 코스닥 낙폭으로(측정)   H  사는 날 사팔사팔을 칸 A · 칸 B로
"""
import csv
import json
import os
import sys

from sim import exit_study as X
from sim import sapal_min as SM
from sim.t9 import exit_lib as L
from sim.t9 import r2_legsexit_lib as R

A_, B_ = "20251201", R.LOCK_MIN
TESTS = [0]


def stats(rows):
    xs = [x for _, x in rows]
    m = R.mdd(xs)
    return {"n": len(xs), "sum": sum(xs), "mdd": m, "worst": min(xs), "sd": R.sd(xs), "ratio": sum(xs) / -m if m < 0 else float("inf"), "t": R.tstat(xs)["t"],
            "half": (sum(xs[:len(xs) // 2]), sum(xs[len(xs) // 2:]))}


def sline(nm, s):
    return "    %-26s %2d일 · 합 %+6.2f(t %+.2f) · 폭 %.2f · 가장 나쁜 날 %.2f · 흔들림 %.2f · 합÷폭 %.1f · 앞/뒤 %+.2f / %+.2f" % (
        nm, s["n"], s["sum"], s["t"], s["mdd"], s["worst"], s["sd"], s["ratio"], s["half"][0], s["half"][1])


def d_and_i(res):
    for code in ("233740", "233160", "229200"):
        G = R.buy_days(code, R.FRAC[code], A_, B_)
        M = R.mins(code, G)
        G = [g for g in G if g["d"] in M]
        base = [(g["d"], g["w"] * g["base"]) for g in G]
        sb = stats(base)
        print("\n%s %.0f%% · 사는 날 %d일(%s ~ %s, 1분봉)" % (code, R.FRAC[code] * 100, len(G), G[0]["d"], G[-1]["d"]))
        print(sline("지금: 9시 1분 → 종가", sb))
        res[code] = {"base": sb}
        early = {}
        for T in ("1000", "1030", "1100"):
            rows = [(g["d"], g["w"] * R.r_at(g, M[g["d"]][1], T)) for g in G]
            s = early[T] = stats(rows)
            TESTS[0] += 1
            k = sb["mdd"] / s["mdd"] if s["mdd"] < 0 else 0.0
            print(sline("D 9시 1분 → %s:%s" % (T[:2], T[2:]), s) + " | 같은 폭으로 ×%.2f → 합 %+.2f" % (k, s["sum"] * k))
            res[code]["D " + T] = dict(s, k_free=k, sum_free=s["sum"] * k)
            if code in ("233740", "229200"):
                R.write_csv("Dmin_%s_same_%s" % (T, code), [(d, b, c) for (d, b), (_, c) in zip(base, rows)])
        if code == "229200":
            continue
        for Tb in ("0905", "0915", "0930"):
            for Ts in ("1000", "1030"):
                rows = []
                for g in G:
                    bars = M[g["d"]][1]
                    pb, ps = R.val(bars, Tb), R.val(bars, Ts)
                    rows.append((g["d"], g["w"] * X.ret(pb + g["tk"], ps - g["tk"]) if pb and ps else 0.0))
                s = stats(rows)
                TESTS[0] += 1
                print(sline("I %s:%s에 사서 %s:%s에" % (Tb[:2], Tb[2:], Ts[:2], Ts[2:]), s) + " | 9시 1분에 사서 같은 시각에 판 것 %+.2f" % early[Ts]["sum"])
                res[code]["I %s %s" % (Tb, Ts)] = s
                if code == "233740":
                    R.write_csv("I_%s_%s_%s" % (Tb, Ts, code), [(d, b, c) for (d, b), (_, c) in zip(base, rows)])


def j_measure(res):
    """밤 B 판정을 장 끝 전에: 코스닥 지수 1분봉."""
    d = L.D()
    K = d.idx.get("KOSDAQ", {})
    IM = {}
    with open(os.path.join(L.DATA, "kiwoom_idxmin_101.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            day = r["tm"][:8]
            if A_ <= day <= B_:
                IM.setdefault(day, []).append((r["tm"][8:12], float(r["c"])))
    U = {u["d"]: u for u in R.all_days("233740", 1.0, A_, B_)}
    out = {T: {"both": [], "miss": [], "false": []} for T in ("1430", "1500", "1519")}
    n_days = n_vix = 0
    scale = None
    for day in sorted(IM):
        i = d.pos.get(day)
        if i is None or i < 6 or day not in K or d.days[i - 1] not in K or day not in U or U[day]["nxt_o"] is None:
            continue
        rng = [(K[d.days[i - j]][1] - K[d.days[i - j]][2]) / K[d.days[i - j]][0] * 100 for j in range(1, 6) if K.get(d.days[i - j])]
        if len(rng) < 3:
            continue
        w = sum(rng) / len(rng)
        vx = L.vix_before(day)
        n_days += 1
        if vx is None or vx < 20:
            continue
        n_vix += 1
        prev, cl = K[d.days[i - 1]][3], K[day][3]
        bars = sorted(IM[day])
        k = cl / bars[-1][1] if bars[-1][1] else 1.0           # 1분봉 지수의 단위(×100)를 일봉 종가에 맞춘다
        zc = (cl / prev - 1) * 100 / w
        nn = R.night_new(U[day]["c"], U[day]["nxt_o"])
        for T in out:
            v = [c for t, c in bars if t < T]
            if not v:
                continue
            zt = (v[-1] * k / prev - 1) * 100 / w
            a, b = zc < -0.8, zt < -0.8
            if a and b:
                out[T]["both"].append(nn)
            elif a:
                out[T]["miss"].append(nn)
            elif b:
                out[T]["false"].append(nn)
    print("\n[J] 밤 B 판정 시각(측정) · %s ~ %s · 지수 1분봉이 있는 날 %d일 · 앞날 VIX ≥ 20인 날 %d일" % (A_, B_, n_days, n_vix))
    for T, o in out.items():
        TESTS[0] += 1
        f = lambda v: "%d밤 평균 %+.2f%%" % (len(v), sum(v) / len(v)) if v else "0밤"
        print("    %s:%s의 낙폭으로 판정: 종가 판정과 같이 걸린 밤 %s · 놓친 밤(종가에만 걸림) %s · 헛 밤(그 시각에만 걸림) %s" % (T[:2], T[2:], f(o["both"]), f(o["miss"]), f(o["false"])))
    res["J"] = {T: {k: (len(v), sum(v) / len(v) if v else 0.0) for k, v in o.items()} for T, o in out.items()}
    res["J"]["days"] = [n_days, n_vix]


def h_sapal(res):
    """사는 날 사팔사팔을 칸으로(1분봉 시험대, 233740, ~ 2026-09-30)."""
    code, b = "233740", min(R.LOCK_SAPAL, os.environ.get("SAPAL_MIN_LOCK") or R.LOCK_SAPAL)
    G = {g["d"]: g for g in R.buy_days(code, 1.0, A_, b)}
    D = SM.load_code(code)
    m = SM.load_strategy(os.path.join(R.ROOT, "sim", "sapal_strats", "x_exit.py"))
    days = [x for x in sorted(D) if x in G and A_ <= x <= b]
    cellA = [x for x in days if G[x]["fz"] is not None and G[x]["fz"] < -0.5]
    cellB = [x for x in days if G[x]["fz"] is not None and G[x]["fz"] >= -0.5 and (G[x]["gap"] or 0) >= 0]
    print("\n[H] 사는 날 사팔사팔을 칸으로 · %s · 사는 날 %d일(%s ~ %s) · 칸 A %d일 · 칸 B %d일" % (code, len(days), days[0], days[-1], len(cellA), len(cellB)))
    res["H"] = {}
    for cn, ds, gs in (("칸 A(fz < −0.5)", cellA, (5, 12, 30, None)), ("칸 B(fz ≥ −0.5 · 간격 ≥ 0)", cellB, (None,)), ("그 밖의 사는 날", [x for x in days if x not in cellA and x not in cellB], (None,))):
        hold = [(x, G[x]["w"] * G[x]["base"]) for x in ds]
        sh = stats(hold) if hold else None
        if not hold:
            continue
        print("  %s %d일 · 견줌: 9시 1분에 한 번 사서 종가(출렁임에 맞춘 돈) 합 %+.2f · 가장 나쁜 날 %.2f · 앞/뒤 %+.2f / %+.2f" % (cn, len(ds), sh["sum"], sh["worst"], sh["half"][0], sh["half"][1]))
        for g in gs:
            p = dict(m.PARAMS, g=g, inner_params={"up": 3})
            rows = []
            for x in ds:
                pnl, tr = SM.run_day(m.make(p), SM.Day(code, x, D[x]), D)
                rows.append((x, pnl))
            s = stats(rows)
            TESTS[0] += 1
            nm = "익절 %d칸" % g if g else "안 판다(장 끝에만)"
            print(sline("사팔사팔 " + nm, s) + " | 한 번 사서 종가와의 차이 %+.2f%%p" % (s["sum"] - sh["sum"]))
            res["H"]["%s %s" % (cn, nm)] = dict(s, hold=sh["sum"])
            if cn.startswith("칸 A"):
                R.write_csv("H_A_%s_%s" % ("g%d" % g if g else "hold", code), [(x, hb, c) for (x, hb), (_, c) in zip(hold, rows)])


def main():
    res = {}
    d_and_i(res)
    j_measure(res)
    h_sapal(res)
    res["tests"] = TESTS[0]
    print("\n돌린 시험 수(이 스크립트): %d" % TESTS[0])
    with open(os.path.join(R.OUT, "min.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    sys.exit(main())
