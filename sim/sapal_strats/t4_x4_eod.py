#!/usr/bin/env python3
"""x4 후보 3: 쉬는 날 장 끝 20분 — 낮 층이 쉬는 날에만, 15:10에 사서 그날 종가 단일가(15:30)에 판다.

  SAPAL_MIN_LOCK=20260930 python3 sim/sapal_strats/t4_x4_eod.py                     기본: 테마 37개 묶음(live/theme_eod.json, 같은 돈씩)
  SAPAL_MIN_LOCK=20260930 python3 sim/sapal_strats/t4_x4_eod.py --codes 233740      한 종목
  --from · --to 기간, --at 1510 사는 분, --extra 0.03 사는 값에 더하는 호가 간격 몫(%), --cost2 비용 두 배, --all 하는 날에도, --base <json> 시험대 rows와 합쳐 보기

판단: 그날 아침의 지금 규칙(오를 가능성 pup2 ≥ a 또는 간격 ≥ g × 하루 폭, rethink.json의 그해 값)이 '쉰다'인 날만. 9시 1분에 이미 정해진다.
  그날 밤 층 B를 할 만한 날(코스닥 지수가 15:09까지 직전 5일 폭의 0.8배 넘게 빠지고 앞날 VIX ≥ 20)은 건너뛴다: 종가 단일가에서 팔면서 같은 단일가에 233740을 살 수 없기 때문(돈이 겹침).
  밤 층 U(t4_x4_nights.py의 ②, 1년 약 8번)도 같은 까닭으로 겹치는 날에는 둘 가운데 하나만 해야 한다. 여기서는 거르지 않는다.
체결: 사는 값 = 15:09 분(또는 그 앞 마지막 분) 종가 + 1칸, 여기에 extra%를 더함(테마 ETF의 실제 호가 간격이 12-21 · 12-22에 평균 0.09 ~ 0.11%로 한 칸 0.03%보다 넓어서). 파는 값 = 종가 단일가(15:30 봉, 없으면 그날 마지막 봉). 수수료 각 0.015%.
돈: 쉬는 날 낮에 노는 돈 전부(--w, 퇴직연금은 0.7)를 묶음에 똑같이 나눔. 낮 층 · 밤 층과 시간이 겹치지 않는다.
"""
import argparse
import bisect
import csv
import json
import math
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
LOCK = os.environ.get("SAPAL_MIN_LOCK", "99999999")


def tick(p):
    return 5 if p >= 2000 else 1


def bars(name, a, b):
    D = {}
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if a <= d <= min(b, LOCK):
                D.setdefault(d, []).append((r["tm"][8:12], float(r["c"])))
    return D


def last_before(B, hhmm):
    x = None
    for t, c in B:
        if t >= hhmm:
            break
        x = c
    return x


def closing(B):
    for t, c in B:
        if t == "1530":
            return c
    return B[-1][1]


def day_rules():
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    PL = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]

    def go(d):
        p, q = P.get(d), PL.get(d[:4])
        if not p or not q or p.get("pup2") is None:
            return None
        return p["pup2"] >= q["a"] or (p["gap"] / p["vol5"] if p.get("vol5") else 0) >= q["g"]
    return go


def night_b(a, b, hhmm):
    """그날 hhmm 앞의 코스닥 지수로 본 밤 층 B(0.8 · VIX 20)"""
    I = bars("kiwoom_idxmin_101.csv", a, b)
    K = {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(open(os.path.join(DATA, "long", "KOSDAQ.csv"), encoding="utf-8"))}
    V = {r["date"]: float(r["c"]) for r in csv.DictReader(open(os.path.join(DATA, "long", "VIX.csv"), encoding="utf-8"))}
    kd, vd = sorted(K), sorted(V)

    def f(d):
        j, v = bisect.bisect_left(kd, d), bisect.bisect_left(vd, d) - 1
        if j < 6 or v < 0 or d not in I:
            return False
        x = last_before(I[d], hhmm)
        rng = [(K[q][1] - K[q][2]) / K[q][0] * 100 for q in kd[j - 5:j]]
        return bool(x) and (x / 100 / K[kd[j - 1]][3] - 1) * 100 < -0.8 * sum(rng) / 5 and V[vd[v]] >= 20
    return f


def run(codes, a="20251201", b="99999999", at="1510", extra=0.03, k=1.0, every=False):
    M = {c: bars("kiwoom_min_%s.csv" % c, a, b) for c in codes}
    go, nb = day_rules(), night_b(a, b, at)
    out = []
    for d in sorted(set().union(*[set(m) for m in M.values()])):
        g = go(d)
        if g is None or (g and not every) or nb(d):
            continue
        r = []
        for c in codes:
            B = M[c].get(d)
            if not B or len(B) < 300:
                continue
            x = last_before(B, at)
            if x:
                r.append((closing(B) / ((x + k * tick(x)) * (1 + k * extra / 100)) - 1) * 100 - 0.03 * k)
        if r:
            out.append((d, st.mean(r), len(r)))
    return out


def report(rows, w, lab):
    x = [r[1] * w for r in rows]
    if len(x) < 3:
        print(lab, "날이 모자람")
        return
    E = pk = 1.0
    dd = 0.0
    for v in x:
        E *= 1 + v / 100
        pk = max(pk, E)
        dd = min(dd, E / pk - 1)
    s = sorted(x)
    print("%s %d날 평균 %+.3f%% t %.1f 이익 %.0f%% 합 %+.1f%% 줄어든 폭 %.1f%% 가장 나쁜 날 %+.2f%% 좋은 3일 · 5일 빼면 %+.1f · %+.1f" % (
        lab, len(x), st.mean(x), st.mean(x) / (st.stdev(x) / math.sqrt(len(x))), sum(v > 0 for v in x) / len(x) * 100, (E - 1) * 100, dd * 100, s[0], sum(s[:-3]), sum(s[:-5])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes")
    ap.add_argument("--from", dest="a", default="20251201")
    ap.add_argument("--to", dest="b", default="99999999")
    ap.add_argument("--at", default="1510")
    ap.add_argument("--extra", type=float, default=0.03)
    ap.add_argument("--w", type=float, default=1.0)
    ap.add_argument("--cost2", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--base", help="시험대 --json 결과(rows)와 날마다 곱해 보기")
    a = ap.parse_args()
    codes = a.codes.split(",") if a.codes else json.load(open(os.path.join(ROOT, "live", "theme_eod.json"), encoding="utf-8"))["codes"]
    R = run(codes, a.a, a.b, a.at, a.extra, 2.0 if a.cost2 else 1.0, a.all)
    report(R, a.w, "전체")
    for lo, hi in (("20251201", "20260331"), ("20260401", "20260630"), ("20260701", "20260930"), ("20261001", "20261231")):
        q = [r for r in R if lo <= r[0] <= hi]
        if q:
            report(q, a.w, " %s ~ %s" % (q[0][0], q[-1][0]))
    if a.base and R:
        J = {r[0]: r[1] for r in json.load(open(a.base, encoding="utf-8"))["rows"]}
        ds = [d for d in sorted(J) if a.a <= d <= min(a.b, LOCK)]
        X = {r[0]: r[1] * a.w for r in R}
        for lab, f in (("기준선만", lambda d: J[d]), ("기준선 + 장 끝", lambda d: ((1 + J[d] / 100) * (1 + X.get(d, 0) / 100) - 1) * 100)):
            report([(d, f(d), 1) for d in ds], 1.0, lab)


if __name__ == "__main__":
    main()
