"""팀 9 둘째 바퀴 · legsexit — 일봉으로 재는 것(C1 일봉 · E · G · K). 주문 없음. 찾는 기간(2021-01 ~ 2025-06-30)과 옛 기간(2019 ~ 2020)만.

  python3 -m sim.t9.r2_legsexit_day

C1  칸 A(fz < −0.5)에서만 익절 +k폭(고가로 근사)         E  낮에 산 날이 장 끝에 밤 B가 되면 전부 넘기기
G   눌림이 없던 산 날만 다음 날 시가까지                  K  밤 B의 VIX 수준별 · 2022년 빼고(측정)
"""
import json
import os
import sys

from sim import exit_study as X
from sim.t9 import exit_lib as L
from sim.t9 import r2_legsexit_lib as R

A_, B_ = "20210101", R.LOCK_DAY
TESTS = [0]
YEARS = ("2021", "2022", "2023", "2024", "2025")


def yline(rows):
    yy = R.by_year(rows)
    return " ".join("%s %+.2f(%d)" % (y, v[1] / v[0], v[0]) for y, v in yy.items())


def c1(tag, G, unit=False):
    """칸 A에서만 익절(일봉 근사). unit=True면 넣은 돈 대비(옛 기간)."""
    out = {}
    isA = lambda g: g["fz"] is not None and g["fz"] < -0.5
    for pick, pn in ((isA, "칸 A"), (lambda g: g["fz"] is not None and g["fz"] >= -0.5, "칸 A 아님")):
        for k in (0.5, 0.75, 1.0):
            for f in (1.0, 0.5):
                rows, hit, filled = [], [], 0
                for g in G:
                    if pick(g):
                        c, ok = R.r_take_daily(g, k, f)
                        filled += ok
                        hit.append((g["d"], c - g["base"]))
                    else:
                        c = g["base"]
                    rows.append((g["d"], g["w"] * g["base"], g["w"] * c))
                TESTS[0] += 1
                s = R.tstat([x for _, x in hit])
                df = [(d, c - b) for d, b, c in rows]
                top = sorted((x for _, x in df), reverse=True)[:10]
                print("  %s %-10s 익절 +%.2f폭 %s: 걸린 날 %3d(익절된 날 %3d) · 계좌 합 %+7.2f → %+7.2f (차이 %+6.2f%%p) · 걸린 날 평균 %+.3f%%(t %+.2f) · 해마다 %s · 좋은 10일 빼면 %+.2f" % (
                    tag, pn, k, "전부" if f == 1 else "절반", len(hit), filled, sum(b for _, b, _ in rows), sum(c for _, _, c in rows), sum(x for _, x in df),
                    s["mean"], s["t"], yline(hit), sum(x for _, x in df) - sum(top)))
                out["%s k%.2f f%.1f" % (pn, k, f)] = {"hit": len(hit), "filled": filled, "diff": sum(x for _, x in df), "mean": s["mean"], "t": s["t"],
                                                      "years": {y: v[1] for y, v in R.by_year(hit).items()}}
                if pn == "칸 A" and not unit and tag in ("233740", "229200"):
                    R.write_csv("C1d_A_take%03d_%s_%s" % (int(k * 100), "all" if f == 1 else "half", tag), rows)
    return out


def e_test(code, frac, U, old=False):
    """낮에 산 날이 밤 B와 겹친 밤 대 안 겹친 밤 B."""
    cap = frac
    ov, non = [], []
    rows = {k: [] for k in ("E0", "E1", "E2", "S075", "S100")}
    for u in U:
        if u["nxt_o"] is None:
            continue
        day = u["w"] * u["base"] if u["go"] else 0.0
        nn, nk = R.night_new(u["c"], u["nxt_o"]), R.night_keep(u["c"], u["nxt_o"])
        if u["nb"]:
            (ov if u["go"] else non).append((u["d"], nn, L.vix_before(u["d"])))
        if old:
            continue
        wn = min(cap, 0.5 * u["vw"]) if u["nb"] else 0.0
        base = day + wn * nn
        w = u["w"] if u["go"] else 0.0
        both = bool(u["go"] and u["nb"])

        def share(s):                                      # 밤 몫 s: 들고 있던 만큼은 그대로 넘기고(nk) 모자란 만큼만 새로 산다(nn)
            q = min(w, s)
            return day + q * nk + (s - q) * nn
        rows["E0"].append((u["d"], base, share(wn) if both else base))
        rows["E1"].append((u["d"], base, share(w) if both else base))
        rows["E2"].append((u["d"], base, share(min(cap, 0.75 * u["vw"])) if both else base))
        rows["S075"].append((u["d"], base, share(min(cap, 0.75 * u["vw"])) if u["nb"] else base))
        rows["S100"].append((u["d"], base, share(min(cap, 1.0 * u["vw"])) if u["nb"] else base))
    a, b = [x for _, x, _ in ov], [x for _, x, _ in non]
    sa, sb = R.tstat(a), R.tstat(b)
    TESTS[0] += 1
    print("  %s 겹친 밤(낮에 산 날 · 밤 B) %s" % (code, L.fmt(sa)))
    print("  %s 안 겹친 밤 B               %s" % (code, L.fmt(sb)))
    print("  %s 두 무리의 차이 %+.3f%%p · 웰치 t %+.2f · 해마다 겹친 밤 %s | 안 겹친 밤 %s" % (
        code, sa["mean"] - sb["mean"], R.welch(a, b), yline([(d, x) for d, x, _ in ov]), yline([(d, x) for d, x, _ in non])))
    a2, b2 = [x for d, x, _ in ov if d[:4] != "2022"], [x for d, x, _ in non if d[:4] != "2022"]
    if a2 and b2:
        print("  %s 2022년 빼고: 겹친 밤 %d밤 %+.3f%% · 안 겹친 밤 %d밤 %+.3f%% · 웰치 t %+.2f" % (code, len(a2), sum(a2) / len(a2), len(b2), sum(b2) / len(b2), R.welch(a2, b2)))
    out = {"overlap": sa, "non": sb, "welch": R.welch(a, b), "ex2022": [len(a2), sum(a2) / len(a2) if a2 else 0, len(b2), sum(b2) / len(b2) if b2 else 0]}
    if not old:
        for k, nm in (("E0", "E0 다시 사는 비용만 아낌"), ("E1", "E1 겹친 밤은 낮 몫 그대로(1.0 × vw)"), ("E2", "E2 겹친 밤 0.75 × vw"), ("S075", "견줌: 모든 밤 B 0.75 × vw"), ("S100", "견줌: 모든 밤 B 1.0 × vw")):
            rw = rows[k]
            df = [(d, c - b) for d, b, c in rw]
            ch = [x for _, x in df if abs(x) > 1e-12]
            s = R.tstat(ch)
            top = sorted(ch, reverse=True)[:3 if len(ch) < 20 else 10]
            TESTS[0] += 1
            print("    %-32s 계좌 합 %+7.2f → %+7.2f (차이 %+6.2f%%p, 바뀐 밤 %d, t %+.2f) · 해마다 %s · 좋은 밤 %d개 빼면 %+.2f · 폭 %.2f → %.2f · 가장 나쁜 날 %.2f → %.2f" % (
                nm, sum(b for _, b, _ in rw), sum(c for _, _, c in rw), sum(ch), len(ch), s["t"], " ".join("%s %+.2f" % (y, v[1]) for y, v in R.by_year(df).items()),
                len(top), sum(ch) - sum(top), R.mdd([b for _, b, _ in rw]), R.mdd([c for _, _, c in rw]), min(b for _, b, _ in rw), min(c for _, _, c in rw)))
            out[k] = {"diff": sum(ch), "n": len(ch), "t": s["t"], "ex_top": sum(ch) - sum(top)}
            R.write_csv("%s_%s" % (k, code), rw)
    return out, ov, non


def k_test(code, ov, non):
    al = ov + non
    for nm, pick in (("VIX 20 ~ 25", lambda v: v < 25), ("VIX 25 ~ 30", lambda v: 25 <= v < 30), ("VIX ≥ 30", lambda v: v >= 30)):
        for tag, ok in (("전체", lambda d: True), ("2022년 빼고", lambda d: d[:4] != "2022")):
            xs = [x for d, x, v in al if v is not None and pick(v) and ok(d)]
            TESTS[0] += 1
            print("  %s 밤 B · %-11s · %-10s %s" % (code, nm, tag, L.fmt(R.tstat(xs)) if xs else "밤 없음"))


def g_test(tag, G, unit=False):
    out = {}
    for k in (0.1, 0.2, 0.3):
        hit, dip, rows = [], [], []
        for g in G:
            b = g["w"] * g["base"]
            if g["nxt_o"] is None or g["nb"]:
                rows.append((g["d"], b, b))
                continue
            nk = R.night_keep(g["c"], g["nxt_o"])
            if g["l"] >= g["o"] * (1 - k * g["v5"] / 100):
                hit.append((g["d"], nk))
                rows.append((g["d"], b, b + g["w"] * (X.ret(g["px"], g["nxt_o"]) - X.ret(g["px"], g["c"]))))
            else:
                dip.append((g["d"], nk))
                rows.append((g["d"], b, b))
        s, s2 = R.tstat([x for _, x in hit]), R.tstat([x for _, x in dip])
        TESTS[0] += 1
        print("  %s 안 눌린 날(저가 ≥ 시가 − %.1f폭) 밤: %s · 해마다 %s | 눌린 날의 밤 n %d 평균 %+.3f%%(t %+.2f) | 계좌 차이 %+.2f%%p" % (
            tag, k, L.fmt(s), yline(hit), s2["n"], s2["mean"], s2["t"], sum(c - b for _, b, c in rows)))
        out["k%.1f" % k] = {"hit": s, "dip": s2, "years": {y: v[1] / v[0] for y, v in R.by_year(hit).items()}}
        if not unit and tag in ("233740", "229200"):
            R.write_csv("G_nodip_k%02d_%s" % (int(k * 10), tag), rows)
    return out


def main():
    res = {"C1": {}, "E": {}, "G": {}}
    for code, frac in (("233740", 1.0), ("229200", 0.7), ("122630", 1.0)):
        U = R.all_days(code, frac, A_, B_)
        G = [u for u in U if u["go"]]
        nA = sum(1 for g in G if g["fz"] is not None and g["fz"] < -0.5)
        print("\n===== %s %.0f%% · 일봉 %s ~ %s · 산 날 %d일(칸 A %d일) · 종가 매도 계좌 합 %+.2f%%" % (code, frac * 100, A_, B_, len(G), nA, sum(g["w"] * g["base"] for g in G)))
        print("[C1 일봉] 칸 A에서만 익절(고가 ≥ 목표 + 한 칸이면 목표 값)")
        res["C1"][code] = c1(code, G)
        if code != "122630":
            print("[E] 낮에 산 날이 장 끝에 밤 B")
            res["E"][code], ov, non = e_test(code, frac, U)
            print("[K] 밤 B의 VIX 수준별(밤 손익: 종가 단일가 매수 → 다음 날 시가 단일가 매도, 비용 뺌)")
            k_test(code, ov, non)
        print("[G] 눌림이 없던 산 날만 다음 날 시가까지(밤 B와 겹친 밤은 뺌)")
        res["G"][code] = g_test(code, G)
    for code in ("233740", "229200"):
        O = R.old_days(code)
        G = [u for u in O if u["go"]]
        print("\n===== [옛 기간 2019 ~ 2020] %s · 산 날(pup2 ≥ 0.58) %d일 · 넣은 돈 대비" % (code, len(G)))
        res["C1"]["old " + code] = c1("옛 " + code, G, unit=True)
        res["E"]["old " + code], _, _ = e_test("옛 " + code, 1.0, [u for u in O if u["nb"] is not None], old=True)
        res["G"]["old " + code] = g_test("옛 " + code, G, unit=True)
    res["tests"] = TESTS[0]
    print("\n돌린 시험 수(이 스크립트): %d" % TESTS[0])
    with open(os.path.join(R.OUT, "day.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    sys.exit(main())
