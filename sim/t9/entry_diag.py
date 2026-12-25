"""팀 9 · entry: 1분봉 결과의 뜯어 보기(결과를 본 뒤에 더한 진단 — 등록부의 가설이 아니다. 돌린 수는 따로 센다).

  python3 -m sim.t9.entry_diag

1) 견줌: 시각만 바꾼 시장가(9시 2 ~ 60분) — '지정가' 효과와 '9시 5분에 사기' 효과를 가른다
2) 시가 지정가 → T에 시장가에서 T를 촘촘히(2 ~ 30분): 9시 5분이 뾰족한 봉우리인지 고원인지
3) 몰림: 좋았던 2 · 3일을 빼면, 앞 절반 / 뒤 절반, 채워진 날 / 쫓아간 날로 가른 몫
4) 모든 날(사는 날 · 쉬는 날)의 첫 10분: 시가 → 9:01 → 9:05의 되돌림이 사는 날만의 것인가
"""
import json
import os
import sys

from sim.t9 import entry_lib as L


def r_mkt(D, p):
    return [(1.0, D.mkt(p["m"]))]


def conc(xs):
    s = sorted(xs, reverse=True)
    return sum(s[2:]), sum(s[3:]), sum(s[:-3]) if len(s) > 3 else 0.0


def panel_days(days, fn, p, which="B"):
    per = {}
    for c in L.PANEL:
        for D in days[c]:
            v = L.apply(D, fn, p)[0]
            per.setdefault(D.d, []).append(v - (D.baseB if which == "B" else D.base))
    ds = sorted(per)
    return ds, [sum(per[d]) / len(per[d]) for d in ds]


def main():
    L.lock("min")
    X = L._x()
    days = {c: L.load_min(c) for c in L.PANEL}
    all_d = sorted({D.d for c in L.PANEL for D in days[c]})
    leg = L.legs_of(all_d)
    half = all_d[len(all_d) // 2]
    n = 0
    out = {"ctrl": {}, "fineT": {}}

    def line(tag, fn, p):
        nonlocal n
        A = days["233740"]
        dB = [L.apply(D, fn, p)[0] - D.baseB for D in A]
        dA = [L.apply(D, fn, p)[0] - D.base for D in A]
        ds, pb = panel_days(days, fn, p)
        _, pa = panel_days(days, fn, p, "A")
        n += len(L.PANEL)
        c2, c3, w3 = conc(pb)
        h1 = sum(x for x, d in zip(pb, ds) if d < half)
        h2 = sum(x for x, d in zip(pb, ds) if d >= half)
        pos = sum(1 for x in pb if x > 0)
        r = {"a_dA": sum(dA), "a_dB": sum(dB), "a_tB": L.tstat(dB), "a_no2": conc(dB)[0], "p_dB": sum(pb), "p_tB": L.tstat(pb), "p_dA": sum(pa), "p_tA": L.tstat(pa),
             "p_no2": c2, "p_no3": c3, "p_noworst3": w3, "p_h1": h1, "p_h2": h2, "p_pos": pos, "p_n": len(pb)}
        print("  %-34s 233740 A%+6.2f B%+6.2f(t%+4.1f) 좋은2일빼면%+6.2f | 패널 B합%+6.2f(t%+4.1f) A합%+6.2f(t%+4.1f) 좋은2일빼면%+5.2f 3일빼면%+5.2f 앞%+5.2f 뒤%+5.2f 이긴날 %d/%d" % (
            tag, r["a_dA"], r["a_dB"], r["a_tB"], r["a_no2"], r["p_dB"], r["p_tB"], r["p_dA"], r["p_tA"], c2, c3, h1, h2, pos, len(pb)))
        return r

    print("[1] 견줌: 시각만 바꾼 시장가(그 분 종가 + 한 칸). 기준 B = 9시 1분 시장가. 찾는 기간 %s ~ %s, %d일" % (all_d[0], all_d[-1], len(all_d)))
    for m in (2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 30, 45, 60):
        out["ctrl"][m] = line("9시 %d분 시장가" % m, r_mkt, {"m": m})
    print("\n[2] 시가 지정가(k=0) → T분에 시장가, T를 촘촘히")
    for T in (2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 30):
        out["fineT"]["k000_%d" % T] = line("시가 지정가, %d분에 시장가" % T, L.r_lim, {"ref": "o", "k": 0.0, "T": T, "fb": "mkt"})
    print("\n[2b] 시가 × (1 − 0.1폭) 지정가 → T분에 시장가")
    for T in (2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 30):
        out["fineT"]["k010_%d" % T] = line("0.1폭 아래 지정가, %d분에 시장가" % T, L.r_lim, {"ref": "o", "k": 0.1, "T": T, "fb": "mkt"})

    print("\n[3] 233740 날마다: 시가 지정가 → 9:05 시장가 / 9:10 시장가 (계좌 대비 %p, 기준 B 대비)")
    print("  날        다리  w    시가→9:01  9:05  9:10  채움(5분) 산값÷시가  B대비(5분) B대비(10분)  9:05시장가B대비  그날 기준A")
    tot = {"fill": [0, 0.0], "chase": [0, 0.0]}
    for D in days["233740"]:
        h5 = D.limit(D.o, 5)
        v5 = L.apply(D, L.r_lim, {"ref": "o", "k": 0.0, "T": 5, "fb": "mkt"})
        v10 = L.apply(D, L.r_lim, {"ref": "o", "k": 0.0, "T": 10, "fb": "mkt"})
        m5 = L.apply(D, r_mkt, {"m": 5})
        key = "fill" if h5 else "chase"
        tot[key][0] += 1
        tot[key][1] += v5[0] - D.baseB
        print("  %s %-2s %.2f  %+6.2f  %+6.2f %+6.2f  %-6s %+6.2f   %+6.3f   %+6.3f   %+6.3f   %+6.2f" % (
            D.d, leg[D.d], D.w, (D.p1 / D.o - 1) * 100, (D.last(5) / D.o - 1) * 100, (D.last(10) / D.o - 1) * 100, ("%d분" % h5[1]) if h5 else "쫓음", v5[2], v5[0] - D.baseB, v10[0] - D.baseB, m5[0] - D.baseB, D.base))
    print("  채워진 날 %d일 합 %+.2f · 쫓아간 날 %d일 합 %+.2f" % (tot["fill"][0], tot["fill"][1], tot["chase"][0], tot["chase"][1]))
    out["fill_chase_233740"] = tot

    print("\n[4] 모든 날(~ 2026-06-30)의 첫 10분, 1분봉. 값은 %(비용 전). 사는 날 / 쉬는 날")
    buy = set(all_d)
    out["alldays"] = {}
    for c in L.PANEL:
        MP = X.min_paths(c)
        rows = {"buy": [], "rest": []}
        for d in sorted(MP):
            if d > L.LIMIT["min"]:
                continue
            first, bars = MP[d]
            o, p1 = first[1], first[4]
            tk = 5 if o >= 2000 else 1
            t0 = int(first[0][:2]) * 60 + int(first[0][2:])
            e = lambda b: int(b[0][:2]) * 60 + int(b[0][2:]) - t0
            p5 = [b[4] for b in bars if e(b) <= 5]
            p10 = [b[4] for b in bars if e(b) <= 10]
            if not p5 or not p10:
                continue
            lo5 = min(b[3] for b in bars if e(b) <= 5)
            lo10 = min(b[3] for b in bars if e(b) <= 10)
            rows["buy" if d in buy else "rest"].append(((p1 / o - 1) * 100, (p5[-1] / p1 - 1) * 100, (p10[-1] / p1 - 1) * 100, lo5 <= o - tk, lo10 <= o - tk, p1 > o))
        out["alldays"][c] = {}
        for k in ("buy", "rest"):
            R = rows[k]
            if not R:
                continue
            up = [r for r in R if r[5]]
            st = {"n": len(R), "o_1": sum(r[0] for r in R) / len(R), "t_o_1": L.tstat([r[0] for r in R]), "1_5": sum(r[1] for r in R) / len(R), "t_1_5": L.tstat([r[1] for r in R]),
                  "1_10": sum(r[2] for r in R) / len(R), "t_1_10": L.tstat([r[2] for r in R]), "back5": sum(r[3] for r in R) / len(R), "back10": sum(r[4] for r in R) / len(R),
                  "n_up": len(up), "back5_up": sum(r[3] for r in up) / len(up) if up else 0, "back10_up": sum(r[4] for r in up) / len(up) if up else 0}
            out["alldays"][c][k] = st
            n += 1
            print("  %s %-4s %3d일 · 시가→9:01 %+.3f(t%+.1f) · 9:01→9:05 %+.3f(t%+.1f) · 9:01→9:10 %+.3f(t%+.1f) · 시가 아래로 되돌아온 날 5분 %2.0f%% 10분 %2.0f%% · 9:01에 시가 위였던 %d일 가운데 5분 %2.0f%% 10분 %2.0f%%" % (
                c, "사는날" if k == "buy" else "쉬는날", st["n"], st["o_1"], st["t_o_1"], st["1_5"], st["t_1_5"], st["1_10"], st["t_1_10"], 100 * st["back5"], 100 * st["back10"], st["n_up"], 100 * st["back5_up"], 100 * st["back10_up"]))
    out["n_tests"] = n
    with open(os.path.join(L.OUT, "diag_results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print("\n돌린 시험: %d" % n)


if __name__ == "__main__":
    sys.exit(main())
