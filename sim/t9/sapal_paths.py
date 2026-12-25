#!/usr/bin/env python3
"""팀 9 · sapal S3 ~ S7: 사는 날의 하루 안에서 '눌림 지정가 한 번 / 사다리 / 사다리 + 한꺼번에 탈출 / 든 채로 양쪽 지정가'를
지금 규칙(9시 1분쯤 한 번 사서 종가 단일가, base)과 같은 날 · 같은 돈 · 같은 비용으로 견준다. 쉬는 날의 인버스(S7 b · c)도 여기서. 주문 없음.

  DAY_EVAL_LOCK=20260630 python3 -m sim.t9.sapal_paths            # S3 ~ S6, 네 종목
  DAY_EVAL_LOCK=20260630 python3 -m sim.t9.sapal_paths s7         # 쉬는 날의 인버스(251340)

산 날 · 산 값 · 넣는 돈: sim/exit_study.py의 buy_days(지금 규칙을 sim/day_eval.py로 돌린 기록). 찾는 사람은 2026-06-30까지만 읽는다.
하루의 길 두 묶음(겹치지 않게):
  H  1시간봉(collect/data/newinfo/hour, 야후) 2023-12-21 ~ 2025-11-30
  M  1분봉(collect/data/kiwoom_min_<종목>.csv) 2025-12-01 ~ 2026-06-30, 9시 1분 뒤 ~ 15:19
체결(불리하게): 지정가는 그 봉의 저가(매수) · 고가(매도)가 내 값을 한 칸 넘게 지나가야 내 값에 체결. 시장가는 그 봉 종가 ± 한 칸.
  9시 1분 시장가 = 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%) (base와 같은 값). 마지막은 종가 단일가 그대로. 수수료 한쪽 0.015%.
  한 봉에서 사다리가 채워지면 그 봉에서는 탈출 · 되팔기를 하지 않는다(순서를 모르므로). 1시간봉에서는 이것이 탈출 쪽에 불리하다.
  1시간봉의 첫 봉은 9시 정각부터라 9시 0 ~ 1분의 저가가 섞인다(지정가를 9시 1분에 건다면 조금 유리하게 잡힌다. M 묶음에는 없다).
손익은 모두 계좌 대비 %(넣는 돈 w = base와 같은 출렁임 맞춤 비율).
"""
import csv
import json
import math
import os
import statistics as st
import sys

os.environ.setdefault("DAY_EVAL_LOCK", "20260630")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import exit_study as X  # noqa: E402
from sim import day_eval as DE  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "sapal")
H_FROM, H_UNTIL, M_FROM, M_UNTIL = "20231221", "20251130", "20251201", "20260630"
CODES = [("233740", 1.0, "gen"), ("233160", 1.0, "gen"), ("122630", 1.0, "gen"), ("229200", 0.7, "pen")]
ret = X.ret


def fl(x, tk):
    return math.floor(x / tk + 1e-9) * tk


def ce(x, tk):
    return math.ceil(x / tk - 1e-9) * tk


def load_days(code, frac=1.0, account="gen"):
    G = X.buy_days(code, frac, account, b=M_UNTIL)
    HP, MP = X.hour_paths(code), X.min_paths(code)
    out = []
    for g in G:
        d = g["d"]
        if H_FROM <= d <= H_UNTIL and d in HP:
            k = g["o"] / HP[d][0][1]
            out.append(dict(g, set="H", bars=[(t, o * k, h * k, l * k, c * k) for (t, o, h, l, c) in HP[d]]))
        elif M_FROM <= d <= M_UNTIL and d in MP:
            k = g["o"] / MP[d][0][1]
            out.append(dict(g, set="M", bars=[(t, o * k, h * k, l * k, c * k) for (t, o, h, l, c, v) in MP[d][1]]))
    return out


# ---------------------------------------------------------------- 규칙: g → (계좌 대비 %, 넣은 몫(0 ~ 1, w 대비), 사고판 횟수)
def r_base(g):
    return g["w"] * ret(g["px"], g["c"]), 1.0, 1


def r_dip(g, d, T):
    """S3: 시가 − d × vol5에 지정가 한 번. T까지 안 채워지면 그 봉 종가 + 한 칸에 시장가(T가 없으면 그날 쉼)."""
    tk = g["tk"]
    L = fl(g["o"] * (1 - d * g["v5"] / 100), tk)
    for (t, bo, bh, bl, bc) in g["bars"]:
        if bl <= L - tk:
            return g["w"] * ret(L, g["c"]), 1.0, 1
        if T and t == T:
            return g["w"] * ret(bc + tk, g["c"]), 1.0, 1
    return 0.0, 0.0, 0


def r_ladder(g, step, s0, wts, left):
    """S4: 9시 1분 몫 s0 + 사다리 3단(시가 − j × step × vol5). 남은 몫은 현금('cash') 또는 14시 시장가('1400'). 종가까지."""
    tk, c = g["tk"], g["c"]
    sh = [(1 - s0) * x / sum(wts) for x in wts]
    Ls = [fl(g["o"] * (1 - (j + 1) * step * g["v5"] / 100), tk) for j in range(3)]
    pnl, inv, n = (s0 * ret(g["px"], c) if s0 else 0.0), s0, (1 if s0 else 0)
    got = [False] * 3
    for (t, bo, bh, bl, bc) in g["bars"]:
        for j in range(3):
            if not got[j] and bl <= Ls[j] - tk:
                got[j] = True
                pnl += sh[j] * ret(Ls[j], c); inv += sh[j]; n += 1
        if left == "1400" and t == "1400":
            rest = sum(sh[j] for j in range(3) if not got[j])
            if rest > 0:
                pnl += rest * ret(bc + tk, c); inv += rest; n += 1
            got = [True] * 3
    return g["w"] * pnl, inv, n


def r_basket(g, step, s0, x, rearm):
    """S5: 사다리(같은 몫 3단) + 평균 산 값 × (1 + x × vol5%)에 한꺼번에 지정가 매도. rearm이면 판 값을 기준으로 사다리를 다시 건다(하루 3바퀴까지)."""
    tk, c, v5 = g["tk"], g["c"], g["v5"]
    pos = [(g["px"], s0)] if s0 else []
    rungs = [(fl(g["o"] * (1 - (j + 1) * step * v5 / 100), tk), (1 - s0) / 3) for j in range(3)]
    pnl, n, cyc, peak = 0.0, (1 if s0 else 0), 0, s0
    for (t, bo, bh, bl, bc) in g["bars"]:
        hit = [r for r in rungs if bl <= r[0] - tk]
        if hit:
            for r in hit:
                rungs.remove(r); pos.append(r); n += 1
            peak = max(peak, sum(s for _, s in pos))
            continue
        if pos:
            tot = sum(s for _, s in pos)
            avg = sum(p * s for p, s in pos) / tot
            tgt = ce(avg * (1 + x * v5 / 100), tk)
            if bh >= tgt + tk:
                pnl += sum(s * ret(p, tgt) for p, s in pos)
                pos, cyc = [], cyc + 1
                n += 1
                if rearm and cyc < 3:
                    rungs = [(fl(tgt * (1 - (j + 1) * step * v5 / 100), tk), 1 / 3) for j in range(3)]
                else:
                    rungs = []
    pnl += sum(s * ret(p, c) for p, s in pos)
    return g["w"] * pnl, peak, n


def r_coregrid(g, f, step):
    """S6: 9시 1분에 전부 사고, 그 가운데 f를 세 조각으로 위쪽 지정가(산 값 + j × step × vol5)에 팔고 판 값 − step × vol5에 지정가로 되산다."""
    tk, c, v5, px = g["tk"], g["c"], g["v5"], g["px"]
    pnl, n = (1 - f) * ret(px, c), 1
    for j in (1, 2, 3):
        S = ce(px * (1 + j * step * v5 / 100), tk)
        R = fl(S * (1 - step * v5 / 100), tk)
        hold, cost, sl = True, px, 0.0
        for (t, bo, bh, bl, bc) in g["bars"]:
            if hold and bh >= S + tk:
                sl += ret(cost, S); hold = False; n += 1
            elif (not hold) and bl <= R - tk:
                hold, cost = True, R; n += 1
        if hold:
            sl += ret(cost, c)
        pnl += f / 3 * sl
    return g["w"] * pnl, 1.0, n


def variants():
    V = [("S3 d%.1f T%s" % (d, T or "-"), "S3", lambda g, d=d, T=T: r_dip(g, d, T)) for d in (0.1, 0.2, 0.3, 0.5) for T in (None, "1000", "1200")]
    V += [("S4 step%.2f s0=%.2f %s %s" % (s, s0, "같게" if w == (1, 1, 1) else "깊을수록", left), "S4", lambda g, s=s, s0=s0, w=w, left=left: r_ladder(g, s, s0, w, left))
          for s in (0.15, 0.25, 0.4) for s0 in (0, 0.25, 0.5) for w in ((1, 1, 1), (1, 2, 3)) for left in ("cash", "1400")]
    V += [("S5 x%.2f s0=%.1f %s" % (x, s0, "다시" if r else "한 번"), "S5", lambda g, x=x, s0=s0, r=r: r_basket(g, 0.25, s0, x, r))
          for x in (0.1, 0.25, 0.5) for s0 in (0, 0.5) for r in (False, True)]
    V += [("S6 f%.2f step%.2f" % (f, s), "S6", lambda g, f=f, s=s: r_coregrid(g, f, s)) for f in (0.25, 0.5) for s in (0.15, 0.3, 0.5)]
    return V


CENTER = {"S3": "S3 d0.2 T1000", "S4": "S4 step0.25 s0=0.00 같게 cash", "S5": "S5 x0.25 s0=0.0 다시", "S6": "S6 f0.50 step0.30"}   # 돌리기 전에 정한 가운데 값(날마다 값 파일로 남긴다)


def tstat(v):
    if len(v) < 3:
        return 0.0
    s = st.pstdev(v) * math.sqrt(len(v) / (len(v) - 1))
    return st.mean(v) / (s / math.sqrt(len(v))) if s > 0 else 0.0


def summ(rows):
    """rows: [(d, base, cand, inv, w, n)]"""
    if not rows:
        return None
    b, c = [r[1] for r in rows], [r[2] for r in rows]
    diff = [y - x for x, y in zip(b, c)]
    cap = sum(r[3] * r[4] for r in rows)
    bcap = sum(r[4] for r in rows)
    half = len(rows) // 2
    return {"days": len(rows), "base": sum(b), "cand": sum(c), "diff": sum(diff), "t": tstat(diff), "worst_base": min(b), "worst": min(c), "in_days": sum(r[3] > 0 for r in rows),
            "cap": cap / bcap if bcap else 0, "per_cap": sum(c) / cap if cap else 0.0, "base_per_cap": sum(b) / bcap if bcap else 0.0, "trades": sum(r[5] for r in rows),
            "first": sum(diff[:half]), "second": sum(diff[half:]), "cand_first": sum(c[:half]), "cand_second": sum(c[half:])}


def run_code(code, frac, account):
    G = load_days(code, frac, account)
    V = variants()
    out = {}
    for name, fam, fn in V:
        rows = []
        for g in G:
            p, inv, n = fn(g)
            rows.append((g["d"], g["w"] * ret(g["px"], g["c"]), p, inv, g["w"], n, g["set"]))
        out[name] = {"fam": fam, "H": summ([r for r in rows if r[6] == "H"]), "M": summ([r for r in rows if r[6] == "M"]), "rows": rows}
    chk = max(abs(ret(g["px"], g["c"]) - g["base"]) for g in G) if G else 0.0      # buy_days의 base는 넣은 돈 대비(w를 곱하기 전) 손익이다
    return G, out, chk


def show(code, G, R, chk):
    nH, nM = sum(g["set"] == "H" for g in G), sum(g["set"] == "M" for g in G)
    bH, bM = sum(g["w"] * g["base"] for g in G if g["set"] == "H"), sum(g["w"] * g["base"] for g in G if g["set"] == "M")
    print("\n#### %s · H(1시간봉 %s ~ %s) %d일 base %+.2f%% · M(1분봉 %s ~ %s) %d일 base %+.2f%% · 넣은 돈 대비 손익을 다시 계산한 값과 buy_days 값의 가장 큰 차이 %.4f%%p" % (code, H_FROM, H_UNTIL, nH, bH, M_FROM, M_UNTIL, nM, bM, chk))
    print("  %-34s |  H: 합    base와의 차이(t)   들어간 날  가장 나쁜 날  넣은 돈  1원당 | M: 합    차이(t)   들어간 날  가장 나쁜 날  넣은 돈  1원당  횟수" % "규칙")
    for name, v in R.items():
        h, m = v["H"], v["M"]
        f = lambda s: "%+7.2f  %+7.2f(%+4.1f)  %3d/%3d   %+6.2f   %4.2f  %+5.2f" % (s["cand"], s["diff"], s["t"], s["in_days"], s["days"], s["worst"], s["cap"], s["per_cap"]) if s else "-"
        print("  %-34s | %s | %s  %d" % (name, f(h), f(m), (m or h)["trades"]))
    for s, lab in (("H", "H"), ("M", "M")):
        any_ = next(iter(R.values()))[s]
        if any_:
            print("  base %s: 합 %+.2f%% · 가장 나쁜 날 %+.2f%% · 1원당 %+.3f%%" % (lab, any_["base"], any_["worst_base"], any_["base_per_cap"]))
    for fam in ("S3", "S4", "S5", "S6"):
        for s in ("H", "M"):
            xs = [v[s]["diff"] for v in R.values() if v["fam"] == fam and v[s]]
            ts = [v[s]["t"] for v in R.values() if v["fam"] == fam and v[s]]
            if xs:
                print("  %s %s: base와의 차이 %+.2f ~ %+.2f%%p (t %+.1f ~ %+.1f), 플러스 %d/%d" % (fam, s, min(xs), max(xs), min(ts), max(ts), sum(x > 0 for x in xs), len(xs)))
        both = sum(1 for v in R.values() if v["fam"] == fam and v["H"] and v["M"] and v["H"]["diff"] > 0 and v["M"]["diff"] > 0)
        print("  %s: 두 묶음 모두 base보다 큰 것 %d/%d" % (fam, both, sum(v["fam"] == fam for v in R.values())))


def save(code, R):
    js = {name: {"fam": v["fam"], "H": v["H"], "M": v["M"]} for name, v in R.items()}
    json.dump(js, open(os.path.join(OUT, "paths_%s.json" % code), "w", encoding="utf-8"), ensure_ascii=False)
    with open(os.path.join(OUT, "paths_%s_daily.csv" % code), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        names = list(R)
        w.writerow(["d", "set", "base"] + names)
        rows0 = R[names[0]]["rows"]
        for i, r in enumerate(rows0):
            w.writerow([r[0], r[6], "%.4f" % r[1]] + ["%.4f" % R[n]["rows"][i][2] for n in names])
    for fam, name in CENTER.items():
        with open(os.path.join(OUT, "%s_%s.csv" % (fam, code)), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for r in R[name]["rows"]:
                w.writerow([r[0], "%.4f" % r[1], "%.4f" % r[2]])


# ---------------------------------------------------------------- S7 (b)(c): 쉬는 날의 인버스
def s7(code="251340"):
    from sim import sapal_buyday as BD
    GO = BD.go_days()
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    D = {}
    with open(os.path.join(DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["tm"][:8] <= M_UNTIL:
                D.setdefault(r["tm"][:8], []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])))
    days = sorted(d for d in D if len(D[d]) > 300)
    rng = {d: (max(b[2] for b in D[d]) - min(b[3] for b in D[d])) / D[d][0][1] * 100 for d in days}
    print("\n#### 쉬는 날의 인버스 %s · 1분봉 %s ~ %s %d일" % (code, days[0], days[-1], len(days)))
    res = {}
    for thr in (0.40, 0.45, 0.50, 9.9):
        rows = []
        for i, d in enumerate(days):
            if i < 5 or GO.get(d) or d not in P or P[d]["pup2"] > thr:
                continue
            B = D[d]
            cut = "1620" if any(b[0] >= "1600" for b in B) else "1520"
            reg = [b for b in B if b[0] < cut]
            o, c = B[0][1], B[-1][4]
            v5 = sum(rng[x] for x in days[i - 5:i]) / 5
            tk = DE.tick(o)
            px = o * (1 + (DE.SLIP_K * v5 + DE.half_tick(o)) / 100)
            g = {"d": d, "o": o, "c": c, "v5": v5, "px": px, "w": 1.0, "tk": tk, "bars": [(b[0], b[1], b[2], b[3], b[4]) for b in reg[1:]]}
            hold = ret(px, c)
            lad = r_ladder(g, 0.25, 0, (1, 1, 1), "cash")
            dip = r_dip(g, 0.2, None)
            rows.append((d, hold, lad[0], lad[1], dip[0], dip[1]))
        if not rows:
            continue
        h, la, di = [r[1] for r in rows], [r[2] for r in rows], [r[4] for r in rows]
        half = len(rows) // 2
        res["%.2f" % thr] = {"days": len(rows), "hold": sum(h), "hold_t": tstat(h), "hold_worst": min(h), "ladder": sum(la), "ladder_t": tstat(la), "ladder_worst": min(la),
                             "ladder_cap": st.mean(r[3] for r in rows), "dip": sum(di), "dip_t": tstat(di), "hold_first": sum(h[:half]), "hold_second": sum(h[half:]),
                             "ladder_first": sum(la[:half]), "ladder_second": sum(la[half:]), "rows": rows}
        x = res["%.2f" % thr]
        print("  pup2 ≤ %s: %3d일 | (b) 9시 1분 → 종가 합 %+7.2f%% (t %+.1f, 가장 나쁜 날 %+.2f, 앞 %+.2f · 뒤 %+.2f) | (c) 사다리 합 %+7.2f%% (t %+.1f, 가장 나쁜 날 %+.2f, 넣은 돈 %.2f, 앞 %+.2f · 뒤 %+.2f) | 눌림 한 번 %+7.2f%% (t %+.1f)" % (
            ("%.2f" % thr) if thr < 9 else "모든 쉬는 날", x["days"], x["hold"], x["hold_t"], x["hold_worst"], x["hold_first"], x["hold_second"],
            x["ladder"], x["ladder_t"], x["ladder_worst"], x["ladder_cap"], x["ladder_first"], x["ladder_second"], x["dip"], x["dip_t"]))
    json.dump(res, open(os.path.join(OUT, "s7_inverse.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for thr, fam in (("0.45", "S7b"), ("0.45", "S7c")):
        if thr in res:
            with open(os.path.join(OUT, "%s_%s.csv" % (fam, code)), "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["d", "base", "cand"])
                for r in res[thr]["rows"]:
                    w.writerow([r[0], "0.0000", "%.4f" % (r[1] if fam == "S7b" else r[2])])


def main():
    os.makedirs(OUT, exist_ok=True)
    if sys.argv[1:] and sys.argv[1] == "s7":
        return s7()
    codes = [c for c in CODES if not sys.argv[1:] or c[0] in sys.argv[1:]]
    for code, frac, account in codes:
        G, R, chk = run_code(code, frac, account)
        show(code, G, R, chk)
        save(code, R)


if __name__ == "__main__":
    main()
