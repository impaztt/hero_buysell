#!/usr/bin/env python3
"""팀 5 i2 — 넓은 투매 밤: 밤 층 B를 '시장 전체가 같이 빠졌는가'로 가른다(주문 없음, 새 날로 지켜볼 것).

규칙(장 끝 15:19 무렵에 판정)
  ① 지금의 밤 층 B 그대로: 코스닥 지수 등락 < −0.8 × 직전 5일 평균 하루 폭((고 − 저) ÷ 전날 종가), 앞날(그날 아침에 끝난) VIX ≥ 20
  ② 넓은 투매: 그날 거래된 코스피 · 코스닥 보통주(스팩 · 우선주 · 코넥스 뺌, 뒤에 상장 폐지된 종목 넣음) 가운데 오른 종목이 20% 이하
  둘 다면 장 끝에 233740을 돈의 전부 × 출렁임 비율(vw)만큼 사서 다음 거래일 시가 단일가에 판다(그날 낮 층이 쓴 돈은 뺀다). ①만이면(좁은 투매) 사지 않는다.
  퇴직연금은 229200을 70% × vw.
까닭: 반대매매 · 바스켓처럼 값을 가리지 않고 한꺼번에 파는 날은 눌린 값이 밤에 돌아온다. 몇 개 큰 종목의 나쁜 소식으로 지수가 빠진 날은 돌아올 까닭이 없다.
자료: 개별 종목 일봉 collect/data/team5/i2/raw/(collect/data/team5/i2/fetch.py가 받음, 2010 ~ 2026-12-21). 실제로는 거래소가 내는 '상승 · 보합 · 하락 종목 수'로 장중에 바로 안다.
비용: 산 값 = 종가 + 반 칸 + 0.05%, 판 값 = 다음 날 시가, 수수료 0.03%. cost2는 두 배.

  python3 sim/day_strats/t5_i2_broadnight.py                    탐색 기간(2019-11 ~ 2025-06)
  T5_ROLE=verify python3 sim/day_strats/t5_i2_broadnight.py     처음 보는 기간까지(검증자만. 처음 한 번은 종목 파일을 읽느라 1 ~ 2분)
daily(account)는 {판 날: 계좌에 더해지는 %}. 밤 층이 없는 바탕에 더한다: L.add("gen_day", daily("gen")) · L.add("pen", daily("pen")). "gen"에는 밤 B 절반이 이미 있다.
"""
import bisect
import csv
import glob
import gzip
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim import t5lib as L  # noqa: E402
from sim.rethink import vol_weights  # noqa: E402

K, VIX, UP = 0.8, 20.0, 0.20
CODE, FRAC = {"gen": "233740", "pen": "229200"}, {"gen": 1.0, "pen": 0.7}
HOME = os.path.join(L.DATA, "team5", "i2")
_C = {}


def long(name):
    if name not in _C:
        with open(os.path.join(L.DATA, "long", name + ".csv"), encoding="utf-8") as f:
            _C[name] = {r["date"]: tuple(float(r[k] or 0) for k in "ohlc") for r in csv.DictReader(f)}
    return _C[name]


def breadth():
    """{날: (오른 종목 비율, 세는 종목 수)}. 앞 거래일(멈춘 날은 건너뜀) 종가보다 오른 종목."""
    if "br" in _C:
        return _C["br"]
    p = os.path.join(HOME, "breadth_%s.json" % L.ROLE)
    if not os.path.exists(p):
        up, n = {}, {}
        for fn in glob.glob(os.path.join(HOME, "raw", "*.csv.gz")):
            pc = None
            with gzip.open(fn, "rt") as f:
                for x in f:
                    r = x.split(",")
                    if not L._see("day", r[0]) or float(r[1]) <= 0 or float(r[5]) <= 0:
                        continue
                    c = float(r[4])
                    if pc:
                        n[r[0]] = n.get(r[0], 0) + 1
                        up[r[0]] = up.get(r[0], 0) + (c > pc)
                    pc = c
        with open(p, "w") as f:
            json.dump({d: (up[d] / n[d], n[d]) for d in sorted(n) if n[d] > 300}, f)
    with open(p) as f:
        _C["br"] = json.load(f)
    return _C["br"]


def is_b(day, k=K, vix=VIX):
    D, V = long("KOSDAQ"), long("VIX")
    if "kd" not in _C:
        _C["kd"], _C["vd"] = sorted(D), sorted(V)
        _C["ki"] = {d: i for i, d in enumerate(_C["kd"])}
    ks, i = _C["kd"], _C["ki"].get(day)
    if i is None or i < 6:
        return False
    r5 = st.mean((D[ks[j]][1] - D[ks[j]][2]) / D[ks[j - 1]][3] for j in range(i - 5, i))
    q = bisect.bisect_left(_C["vd"], day) - 1
    return D[day][3] / D[ks[i - 1]][3] - 1 < -k * r5 and q >= 0 and V[_C["vd"][q]][3] >= vix


def day_go(day):
    """그날 낮 층을 샀나(그해 기준 rethink.json). 낮 층이 종가 단일가에 팔 돈으로는 같은 단일가에 살 수 없으므로 뺀다."""
    if "pj" not in _C:
        _C["pj"] = json.load(open(os.path.join(L.DATA, "pup_233740.json")))
        _C["pm"] = json.load(open(os.path.join(L.DATA, "rethink.json")))["params"]["B"]
    p, m = _C["pj"].get(day), _C["pm"].get(day[:4])
    return bool(m and p and p.get("pup2") is not None and (p["pup2"] >= m["a"] or p["gap"] >= m["g"] * p["vol5"]))


def nights(code="233740", up=UP, k=K, vix=VIX, cost2=False):
    """밤 층 B의 모든 밤 → [(산 날, 판 날, 손익 %, vw, 넓은 투매인가, 오른 비율, 낮 층을 샀나)]"""
    D, B = L.etfday(code), breadth()
    ds = [r[0] for r in D]
    vw = vol_weights(ds, {r[0]: r[1:5] for r in D})
    out = []
    for i in range(6, len(D) - 1):
        d, c, o = ds[i], D[i][4], D[i + 1][1]
        if d in B and is_b(d, k, vix):
            b = L.buy_close(c)
            out.append((d, ds[i + 1], L.net2(c, b, o, o) if cost2 else L.net(b, o), vw[i] or 1.0, B[d][0] <= up, B[d][0], day_go(d)))
    return out


def daily(account="gen", cost2=False, up=UP, broad=1.0, narrow=0.0, **kw):
    """{판 날: %}. broad · narrow = 넓은 · 좁은 투매 밤에 쓰는 돈의 비율(gen은 1.0 = 전부 × vw. narrow=broad=0.5면 지금의 밤 층 B)"""
    f, o = FRAC[account], {}
    for d, n, r, w, b, _, g in nights(CODE[account], up, cost2=cost2, **kw):
        x = (broad if b else narrow) * f * w
        if g:
            x = min(x, max(0.0, f * (1 - w)))
        if x:
            o[n] = r * x
    return o


def main():
    v = L.ROLE == "verify"
    end = "99999999" if v else "20250630"
    spans = [("20191101", "20250630")] + ([("20100101", "20151231"), ("20160101", "20191031"), ("20250701", end)] if v else [])
    for c in ("233740", "229200", "122630", "069500"):
        S = nights(c)
        for a, b in spans:
            S1 = [x for x in S if a <= x[0] <= b]
            print("%s %s ~" % (c, a))
            for nm, L1 in (("넓은 투매", [(x[0], x[2]) for x in S1 if x[4]]), ("좁은 투매", [(x[0], x[2]) for x in S1 if not x[4]])):
                if L.score(L1, "   " + nm) and nm[0] == "넓" and len(L1) < len(S1):
                    print("      B 밤에서 아무렇게나 같은 수를 골라도 이만큼 %.3f" % L.placebo([(x[0], x[2]) for x in S1], L1, 3000))
            print("      넓은 투매 해마다 " + " · ".join("%s %d번 %+.2f" % (y, len(q), st.mean(q)) for y in sorted({x[0][:4] for x in S1}) for q in [[x[2] for x in S1 if x[4] and x[0][:4] == y]] if q))
    for acc, under in (("gen", "gen_day"), ("pen", "pen")):
        for a, b in (("20220101", "20250630"),) + ((("20250701", end), ("20220101", end)) if v else ()):
            print("%s %s ~  밤 층 없음 %+.1f%%" % (acc, a, L.add(under, {}, a, b, show=False)["base"]))
            for nm, kw in (("B 모두 절반(지금)", dict(broad=.5, narrow=.5)), ("B 모두 전부", dict(broad=1., narrow=1.)), ("넓은 밤만 절반", dict(broad=.5)), ("넓은 밤만 전부(후보)", {}), ("  비용 두 배", dict(cost2=True)), ("  모두 절반 · 비용 두 배", dict(broad=.5, narrow=.5, cost2=True)), ("  15%", dict(up=.15)), ("  25%", dict(up=.25)), ("  30%", dict(up=.30))):
                x = {d: r for d, r in daily(acc, **kw).items() if a <= d <= b}
                o = L.add(under, x, a, b, show=False)
                t3 = sorted(x, key=x.get)[-3:]
                o3 = L.add(under, {d: r for d, r in x.items() if d not in t3}, a, b, show=False)
                print("   %-22s %3d밤 → %+.1f%%(폭 %.1f, 최악일 %.1f) 좋은 3밤 빼면 %+.1f%%" % (nm, len(x), o["new"], o["mdd"], o["worst"], o3["new"]))


if __name__ == "__main__":
    main()
