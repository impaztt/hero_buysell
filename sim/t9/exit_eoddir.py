"""팀 9 · exit — 그날 방향에 따라 파는 때를 가른다(X8, 1분봉). 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_eoddir

까닭: 레버리지 ETF는 그날 지수가 움직인 방향으로 장 끝에 다시 맞춘다 → 내린 날은 종가 단일가가 15:19보다 낮고 오른 날은 높을 것이다.
규칙: 파는 분 m(15:10 · 15:19)의 앞 분 종가가 전날 종가보다 θ × vol5 넘게 낮으면 m분에 시장가로 판다(m분 종가 − 한 칸). 아니면 종가 단일가.
1분봉 2025-12-01 ~ 2026-06-30. 모든 날(견줌)과 산 날(계좌 %). 수수료는 어느 쪽이든 같아 뺀다.
"""
import json
import os

from sim import day_eval as DE
from sim.t9 import exit_lib as L
from sim.t9.exit_eod import minute_days

RULES = [(m, th) for m in ("1510", "1519") for th in (0.0, 0.25, 0.5)]
BINS = [("내린 날(≤ −0.25폭)", -99, -0.25), ("가운데", -0.25, 0.25), ("오른 날(≥ +0.25폭)", 0.25, 99)]


def table(code, frac):
    M = minute_days(code)
    D = L.D()
    U = {u["d"]: u for u in L.days(code, frac, "20251201", L.LOCK_MIN)}
    rows = []
    for d in sorted(M):
        u = U.get(d)
        if not u or u["i"] == 0:
            continue
        pc = D.c[code][u["i"] - 1]
        reg, auc = M[d]
        bar = {b[0]: b for b in reg}
        if pc != pc or not all(t in bar for t in ("1509", "1510", "1518", "1519")):
            continue
        rows.append({"d": d, "u": u, "pc": pc, "auc": auc, "bar": bar, "z18": (bar["1518"][4] / pc - 1) * 100 / u["v5"], "z09": (bar["1509"][4] / pc - 1) * 100 / u["v5"],
                     "last": (auc / bar["1519"][4] - 1) * 100, "last10": (auc / bar["1509"][4] - 1) * 100})
    return rows


def main():
    if os.environ.get("DAY_EVAL_LOCK") != L.LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % L.LOCK_DAY)
    res, tests = {}, 0
    for code, frac in (("233740", 1.0), ("233160", 1.0), ("229200", 0.7)):
        R = table(code, frac)
        tk = [DE.tick(r["auc"]) / r["auc"] * 100 for r in R]
        print("\n%s %.0f%% · %d일(%s ~ %s) · 산 날 %d · 한 칸 평균 %.3f%%" % (code, frac * 100, len(R), R[0]["d"], R[-1]["d"], sum(r["u"]["go"] for r in R), sum(tk) / len(tk)))
        res[code] = {"n": len(R), "bins": {}, "rules": []}
        for key, lab in (("last", "15:19 종가 → 종가 단일가"), ("last10", "15:09 종가 → 종가 단일가")):
            zk = "z18" if key == "last" else "z09"
            for nm, lo, hi in BINS:
                xs = [r[key] for r in R if lo <= r[zk] < hi]
                g = [r[key] for r in R if lo <= r[zk] < hi and r["u"]["go"]]
                h = len(R) // 2
                a, b = [r[key] for r in R[:h] if lo <= r[zk] < hi], [r[key] for r in R[h:] if lo <= r[zk] < hi]
                s, sg = L.tstat(xs), L.tstat(g)
                print("  %-22s %-18s %s | 앞 절반 %+.3f(%d) · 뒤 절반 %+.3f(%d) | 산 날 n %d 평균 %+.3f" % (
                    lab, nm, L.fmt(s), sum(a) / len(a) if a else 0, len(a), sum(b) / len(b) if b else 0, len(b), sg["n"], sg["mean"]))
                res[code]["bins"][key + " " + nm] = dict(s, half1=(len(a), sum(a) / len(a) if a else None), half2=(len(b), sum(b) / len(b) if b else None), go=sg)
        for m, th in RULES:
            prev = "1509" if m == "1510" else "1518"
            zk = "z09" if m == "1510" else "z18"
            out = []
            for r in R:
                if r[zk] < -th or (th == 0.0 and r[zk] < 0):
                    px = r["bar"][m][4] - DE.tick(r["bar"][m][4])
                    out.append((r, (px / r["auc"] - 1) * 100))
                else:
                    out.append((r, 0.0))
            a = L.tstat([x for _, x in out if x != 0.0])
            g = L.tstat([r["u"]["w"] * x for r, x in out if r["u"]["go"]])
            gn = sum(1 for r, x in out if r["u"]["go"] and x != 0.0)
            h = len(out) // 2
            tests += 1
            print("  %s:%s에 전날 종가보다 %.2f폭 넘게 낮으면 그 분에 판다: 걸린 날 %s | 앞 절반 합 %+.2f · 뒤 절반 %+.2f | 산 날 계좌 합 %+.2f%%p(걸린 날 %d / %d)" % (
                m[:2], m[2:], th, L.fmt(a), sum(x for _, x in out[:h]), sum(x for _, x in out[h:]), g["sum"], gn, g["n"]))
            res[code]["rules"].append({"m": m, "th": th, "hit": a, "go_sum": g["sum"], "go_hit": gn, "go_n": g["n"], "half1": sum(x for _, x in out[:h]), "half2": sum(x for _, x in out[h:])})
            L.write_csv("x8_%s_%03d_%s" % (m, int(th * 100), code), [(r["d"], r["u"]["w"] * L.day_ret(r["u"]), r["u"]["w"] * (L.day_ret(r["u"]) + x * (1 + L.day_ret(r["u"]) / 100))) for r, x in out if r["u"]["go"]])
            L.write_csv("x8all_%s_%03d_%s" % (m, int(th * 100), code), [(r["d"], 0.0, x) for r, x in out])
    res["tests"] = tests
    print("\n돌린 시험 수: %d  (x8_*.csv는 산 날만: base = 종가 단일가에 판 그날 계좌 %%, cand = 규칙. x8all_*.csv는 모든 날, 판 값의 %%이고 base 0 = 종가 단일가)" % tests)
    with open(os.path.join(L.OUT, "eoddir.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
