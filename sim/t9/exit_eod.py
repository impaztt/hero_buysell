"""팀 9 · exit — 장 끝 10분에 지정가로 나눠 팔기 대 종가 단일가(X6, 1분봉). 주문 없음.

  DAY_EVAL_LOCK=20250630 python3 -m sim.t9.exit_eod

1분봉 2025-12-01 ~ 2026-06-30(탐색자가 볼 수 있는 범위). 시작 시각 S부터 15:19까지 매 분 남은 것을 고르게 나눠 매도 지정가(직전 분 종가 + k칸)를 건다.
그 분의 고가가 지정가보다 한 칸 넘게 위(고가 ≥ 지정가 + 한 칸)여야 지정가에 팔린 것으로 친다. 안 팔린 것은 종가 단일가(15:30 봉).
견줌 = 전부 종가 단일가. 수수료는 어느 쪽이든 같아 뺀다. 차이는 판 값의 % (산 날은 넣은 비율을 곱해 계좌 %).
"""
import csv
import json
import os

from sim import day_eval as DE
from sim.t9 import exit_lib as L

RULES = [(s, k) for s in ("1500", "1510", "1515") for k in (1, 2)]


def minute_days(code):
    """{날: ([(HHMM, 시, 고, 저, 종)] 15:19까지, 종가 단일가)} — 보통 날(15:30 단일가 봉이 있는 날)만."""
    p = os.path.join(L.DATA, "kiwoom_min_%s.csv" % code)
    R = {}
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if d <= L.LOCK_MIN:
                R.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])))
    out = {}
    for d, B in R.items():
        B.sort()
        reg = [b for b in B if b[0] <= "1519"]
        auc = [b for b in B if b[0] == "1530"]
        if len(reg) < 300 or not auc or any(b[0] == "1630" for b in B):
            continue
        out[d] = (reg, auc[0][4])
    return out


def sell_split(reg, close, start, k):
    """→ (종가 단일가에 전부 판 것 대비 %, 지정가에 팔린 비율)"""
    idx = [j for j, b in enumerate(reg) if start <= b[0] <= "1519"]
    left, got = 1.0, 0.0
    for n, j in enumerate(idx):
        if j == 0:
            continue
        tk = DE.tick(reg[j - 1][4])
        lim = reg[j - 1][4] + k * tk
        q = left / (len(idx) - n)
        if reg[j][2] >= lim + tk:
            got += q * (lim / close - 1) * 100
            left -= q
    return got, 1.0 - left


def main():
    if os.environ.get("DAY_EVAL_LOCK") != L.LOCK_DAY:
        raise SystemExit("DAY_EVAL_LOCK=%s 을 걸고 돌린다" % L.LOCK_DAY)
    res, tests = {}, 0
    for code, frac in (("233740", 1.0), ("233160", 1.0), ("229200", 0.7)):
        M = minute_days(code)
        go = {u["d"]: u for u in L.days(code, frac, "20251201", L.LOCK_MIN) if u["go"]}
        ds = sorted(M)
        last = [(d, (M[d][1] / M[d][0][-1][4] - 1) * 100) for d in ds]
        s_all = L.tstat([x for _, x in last])
        s_go = L.tstat([x for d, x in last if d in go])
        tkp = [DE.tick(M[d][1]) / M[d][1] * 100 for d in ds]
        print("\n%s %.0f%% · 1분봉 %d일(%s ~ %s) · 산 날 %d일 · 한 칸 %.3f ~ %.3f%%" % (code, frac * 100, len(ds), ds[0], ds[-1], sum(d in go for d in ds), min(tkp), max(tkp)))
        print("  15:19 종가 → 종가 단일가: 모든 날 %s" % L.fmt(s_all))
        print("  %-36s 산 날 %s" % ("", L.fmt(s_go)))
        res[code] = {"days": len(ds), "go_days": sum(d in go for d in ds), "last_all": s_all, "last_go": s_go, "rules": []}
        for s, k in RULES:
            X = {d: sell_split(M[d][0], M[d][1], s, k) for d in ds}
            a = L.tstat([X[d][0] for d in ds])
            g = L.tstat([go[d]["w"] * X[d][0] for d in ds if d in go])
            fill = sum(X[d][1] for d in ds) / len(ds)
            half = len(ds) // 2
            h1, h2 = sum(X[d][0] for d in ds[:half]), sum(X[d][0] for d in ds[half:])
            tests += 1
            print("  %s:%s부터 +%d칸  모든 날 평균 %+.4f%%(t %+.2f, 합 %+.2f, 앞 절반 %+.2f · 뒤 절반 %+.2f, 가장 나쁜 날 %+.2f) · 지정가에 팔린 몫 %.0f%% · 산 날 계좌 합 %+.2f%%p(t %+.2f, n %d)" % (
                s[:2], s[2:], k, a["mean"], a["t"], a["sum"], h1, h2, a["worst"], fill * 100, g["sum"], g["t"], g["n"]))
            res[code]["rules"].append({"start": s, "k": k, "all": a, "go": g, "fill": fill, "half1": h1, "half2": h2})
            L.write_csv("x6_%s_k%d_%s" % (s, k, code), [(d, go[d]["w"] * L.day_ret(go[d]), go[d]["w"] * (L.day_ret(go[d]) + X[d][0] * (1 + L.day_ret(go[d]) / 100))) for d in ds if d in go])
    res["tests"] = tests
    print("\n돌린 시험 수: %d  (CSV는 산 날만: base = 종가 단일가에 판 그날 계좌 %%, cand = 나눠 판 것)" % tests)
    with open(os.path.join(L.OUT, "eod.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
