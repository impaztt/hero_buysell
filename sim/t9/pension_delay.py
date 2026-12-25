"""팀 9 · pension · P1 · P2 · P7: 퇴직연금 계좌를 손으로 주문할 때 늦게 사면 얼마가 깎이는가(주문 없음).

지금 규칙이 '산다'인 날(sim/exit_study.buy_days, 퇴직연금 70% × 출렁임), 사는 시각만 바꾸고 종가 단일가에 파는 것은 그대로 둔다.
  P1 1분봉(산 날 2025-12-01 ~ 2026-06-30): 9:02 · 9:05 · 9:10 · 9:30 · 10:00 · 11:00 · 13:00에 그 분 종가 + 한 칸(시장가)
  P2 1시간봉(산 날 2023-12-21 ~ 2025-12-31): 10 · 11 · 12 · 13 · 14시 값 + 한 칸
  P7 1분봉: 9:02에 시가(또는 시가 − 한 칸)에 지정가를 걸어 둔다. 저가가 지정가 − 한 칸 이하인 분에 체결. 기한까지 안 되면 쉼 / 기한 값 + 한 칸
1분봉 · 1시간봉의 값은 그날 일봉 시가에 맞춘다(분배금으로 고친 일봉과 실제 값이 어긋나는 종목 때문에).

  DAY_EVAL_LOCK=20260630 python3 -m sim.t9.pension_delay          # 탐색자: 1분봉은 2026-06-30까지, 1시간봉은 2025-12-31까지만 본다
결과: collect/data/team9/pension/p1_<종목>_<시각>.csv(d,base,cand) · p2_… · p7_… · delay.json
"""
import csv
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "collect", "data", "team9", "pension")
MIN_CODES = ("229200", "232080", "069500", "091160", "396500", "305720")
HOUR_CODES = ("229200", "232080", "069500", "091160")
MIN_TIMES = ("0901", "0902", "0905", "0910", "0920", "0930", "0940", "0950", "1000", "1100", "1300")
HOUR_TIMES = ("1000", "1100", "1200", "1300", "1400")
MIN_AB = ("20251201", "20260630")
HOUR_AB = ("20231221", "20251231")
FRAC = 0.7


def paired(a, b):
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    if n < 3:
        return 0.0, 0.0
    m = sum(d) / n
    v = sum((x - m) ** 2 for x in d) / (n - 1)
    return m, (m / math.sqrt(v / n) if v > 0 else 0.0)


def line(rows):
    """rows: [(날, base, cand)] → 요약"""
    b, c = [r[1] for r in rows], [r[2] for r in rows]
    m, t = paired(c, b)
    h = len(rows) // 2
    return {"n": len(rows), "base": sum(b), "cand": sum(c), "diff": sum(c) - sum(b), "diff_mean": m, "t": t,
            "share": sum(c) / sum(b) if abs(sum(b)) > 1e-9 else None, "worst": min(c) if c else 0.0, "win": sum(x > 0 for x in c),
            "first_half": sum(c[:h]) - sum(b[:h]), "second_half": sum(c[h:]) - sum(b[h:])}


def save(name, rows):
    with open(os.path.join(OUT, name + ".csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for d, b, c in rows:
            w.writerow([d, "%.5f" % b, "%.5f" % c])


def minute_part(X, code):
    G = [g for g in X.buy_days(code, frac=FRAC, account="pen", a=MIN_AB[0], b=MIN_AB[1])]
    MP = X.min_paths(code)
    res, drift = {}, {t: [] for t in MIN_TIMES}
    rows = {t: [] for t in MIN_TIMES}
    lim = {}
    for g in G:
        if g["d"] not in MP or not (MIN_AB[0] <= g["d"] <= MIN_AB[1]):
            continue
        first, bars = MP[g["d"]]
        f = g["o"] / first[1]
        tk = g["tk"]
        at = {"0901": first[4] * f}
        at.update({b[0]: b[4] * f for b in bars})
        base = g["w"] * g["base"]
        for t in MIN_TIMES:
            if t not in at:
                continue
            px = at[t] + tk
            rows[t].append((g["d"], base, g["w"] * X.ret(px, g["c"])))
            drift[t].append((at[t] / g["o"] - 1) * 100)
        # P7 지정가: 9:02에 걸어 둔다(끝나는 시각이 0903 이상인 봉부터 본다)
        for off in (0, 1):
            L = g["o"] - off * tk
            for dl in ("0930", "1000", "1519"):
                fill = None
                last = None
                for b in bars:
                    if b[0] < "0903":
                        continue
                    if b[0] > dl:
                        break
                    last = b
                    if b[3] * f <= L - tk + 1e-9:
                        fill = L
                        break
                for miss in ("skip", "mkt"):
                    k = "L%d_%s_%s" % (off, dl, miss)
                    if fill is not None:
                        c = g["w"] * X.ret(fill, g["c"])
                    elif miss == "mkt" and last is not None and dl != "1519":
                        c = g["w"] * X.ret(last[4] * f + tk, g["c"])
                    else:
                        c = 0.0
                    lim.setdefault(k, []).append((g["d"], base, c, fill is not None))
    for t in MIN_TIMES:
        if rows[t]:
            save("p1_%s_%s" % (code, t), rows[t])
            res[t] = dict(line(rows[t]), drift_mean=sum(drift[t]) / len(drift[t]))
    out7 = {}
    for k, R in lim.items():
        if k.endswith("1519_mkt"):
            continue
        save("p7_%s_%s" % (code, k), [(d, b, c) for d, b, c, _ in R])
        out7[k] = dict(line([(d, b, c) for d, b, c, _ in R]), filled=sum(1 for r in R if r[3]),
                       filled_base=sum(r[1] for r in R if r[3]), missed_base=sum(r[1] for r in R if not r[3]))
    # 견줌: 쉬는 날의 같은 시각 움직임(시가 대비 %)
    buy = {g["d"] for g in G}
    rest = {t: [] for t in MIN_TIMES}
    for d, (first, bars) in MP.items():
        if d in buy or not (MIN_AB[0] <= d <= MIN_AB[1]):
            continue
        at = {"0901": first[4]}
        at.update({b[0]: b[4] for b in bars})
        for t in MIN_TIMES:
            if t in at:
                rest[t].append((at[t] / first[1] - 1) * 100)
    return res, out7, {t: (sum(v) / len(v) if v else None, len(v)) for t, v in rest.items()}


def hour_part(X, code):
    G = X.buy_days(code, frac=FRAC, account="pen", a=HOUR_AB[0], b=HOUR_AB[1])
    HP = X.hour_paths(code)
    rows = {t: [] for t in HOUR_TIMES}
    for g in G:
        if g["d"] not in HP or not (HOUR_AB[0] <= g["d"] <= HOUR_AB[1]):
            continue
        B = HP[g["d"]]
        if len(B) < 5 or B[0][1] <= 0:
            continue
        f = g["o"] / B[0][1]
        base = g["w"] * g["base"]
        for b in B:
            if b[0] in rows:
                px = min(g["h"], max(g["l"], b[4] * f)) + g["tk"]
                rows[b[0]].append((g["d"], base, g["w"] * X.ret(px, g["c"])))
    res = {}
    for t in HOUR_TIMES:
        if rows[t]:
            save("p2_%s_%s" % (code, t), rows[t])
            res[t] = line(rows[t])
            ys = sorted({r[0][:4] for r in rows[t]})
            res[t]["by_year"] = {y: [sum(r[1] for r in rows[t] if r[0][:4] == y), sum(r[2] for r in rows[t] if r[0][:4] == y), sum(1 for r in rows[t] if r[0][:4] == y)] for y in ys}
    return res


def main():
    sys.path.insert(0, ROOT)
    from sim import exit_study as X
    os.makedirs(OUT, exist_ok=True)
    J = {"min": {}, "limit": {}, "rest_drift": {}, "hour": {}}
    n = 0
    for code in MIN_CODES:
        r, l7, rest = minute_part(X, code)
        J["min"][code], J["limit"][code], J["rest_drift"][code] = r, l7, rest
        print("\n[P1 1분봉] %s  산 날 %s ~ %s" % (code, *MIN_AB))
        for t, s in r.items():
            n += 1
            print("  %s  날 %2d  base %+6.2f  늦게 %+6.2f  차 %+6.2f(하루 %+.3f, t %+.1f)  몫 %s  시가 대비 그 시각 %+.3f%% (쉬는 날 %s)  앞/뒤 %+.2f / %+.2f" % (
                t, s["n"], s["base"], s["cand"], s["diff"], s["diff_mean"], s["t"], "%.0f%%" % (s["share"] * 100) if s["share"] is not None else "-",
                s["drift_mean"], "%+.3f%%" % rest[t][0] if rest[t][0] is not None else "-", s["first_half"], s["second_half"]))
        if code in ("229200", "232080"):
            print("[P7 지정가] %s" % code)
            for k, s in l7.items():
                n += 1
                print("  %-16s 체결 %2d/%2d  base %+6.2f  후보 %+6.2f  차 %+6.2f(t %+.1f)  체결된 날의 base %+6.2f · 놓친 날의 base %+6.2f" % (
                    k, s["filled"], s["n"], s["base"], s["cand"], s["diff"], s["t"], s["filled_base"], s["missed_base"]))
    for code in HOUR_CODES:
        r = hour_part(X, code)
        J["hour"][code] = r
        print("\n[P2 1시간봉] %s  산 날 %s ~ %s" % (code, *HOUR_AB))
        for t, s in r.items():
            n += 1
            print("  %s  날 %3d  base %+6.2f  늦게 %+6.2f  차 %+6.2f(하루 %+.3f, t %+.1f)  몫 %s  앞/뒤 %+.2f / %+.2f  해마다 %s" % (
                t, s["n"], s["base"], s["cand"], s["diff"], s["diff_mean"], s["t"], "%.0f%%" % (s["share"] * 100) if s["share"] is not None else "-",
                s["first_half"], s["second_half"], " ".join("%s %+.1f→%+.1f(%d)" % (y, v[0], v[1], v[2]) for y, v in s["by_year"].items())))
    J["tests"] = n
    with open(os.path.join(OUT, "delay.json"), "w", encoding="utf-8") as f:
        json.dump(J, f, ensure_ascii=False, indent=1)
    print("\n시험 수 %d" % n)


if __name__ == "__main__":
    main()
