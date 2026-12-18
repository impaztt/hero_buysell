#!/usr/bin/env python3
"""지금 구조(날을 골라 시가에 사서 종가에 팔기)를 상장 ETF 전체에 넣어 본다(§4-23).

  날을 고르는 값은 종목마다 새로 만들지 않는다. 코스닥150레버리지로 계산한 그날의 판단(오를 확률 0.434 이상 + 밤사이 간격의 차이 −0.13%p 이상)을
  '오늘 시장이 낮에 오르는 쪽인가'의 신호로 보고 모든 종목에 똑같이 쓴다. 그래서 종목마다의 성적은 "그 신호가 이 종목에도 통하는가"를 뜻한다.

  하는 날 : 시가(동시호가)에 사서 종가(동시호가)에 판다. 손익 = 종가 ÷ 시가 − 1 − 수수료 0.03%.
  매일    : 고르지 않고 모든 거래일에 같은 거래.
  들고 있기: 사서 그대로 들고 있었을 때(종가 기준).

사용(저장소 맨 위 폴더에서. 먼저 python collect/naver_etf.py 로 목록과 일봉을 받는다)
  python -m sim.etf_scan                 2025-01-02부터의 성적표(구분별 요약, 위 · 아래 종목)와 collect/data/etf_scan.json
  python -m sim.etf_scan --start 20260101

퇴직연금 가능 여부는 이름으로 어림한다: 레버리지 · 인버스 · 2X · 선물이 들어간 것은 못 사는 것으로 본다(파생상품 위험평가액 40% 초과).
정확한 것은 증권사 화면에서 확인해야 한다.
"""
import argparse
import csv
import json
import math
import os
import statistics

FEE2 = 0.03
TAB = {1: "국내 시장지수", 2: "국내 업종 · 테마", 3: "국내 파생", 4: "해외 주식", 5: "원자재", 6: "채권", 7: "기타"}
GO = "pup2 >= 0.434 and gap_diff >= -0.132"


def pension_ok(name):
    return not any(w in name for w in ("레버리지", "인버스", "2X", "선물", "곱버스"))


def load_daily(path):
    out = {}
    for r in csv.DictReader(open(path, encoding="utf-8")):
        out[r["date"]] = (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"]))
    return out


def day_moves(D, days):
    """일봉 D({날짜: (시, 고, 저, 종, 량)})에서 날짜별 낮 등락(시가 → 종가 %), 전날 종가 대비 등락(%), 거래대금들. 자료가 없거나 분할처럼 건너뛴 날은 None."""
    ds = sorted(D)
    prev = {d: ds[i - 1] for i, d in enumerate(ds) if i}
    oc, cc, val = [], [], []
    for d in days:
        if d not in D or d not in prev or D[d][0] <= 0:
            oc.append(None)
            cc.append(None)
            continue
        o, h, l, c, v = D[d]
        a, b = (c / o - 1) * 100, (c / D[prev[d]][3] - 1) * 100
        if abs(b) > 35 or abs(a) > 35:                       # 액면 분할 같은 건너뜀
            oc.append(None)
            cc.append(None)
            continue
        oc.append(a)
        cc.append(b)
        val.append(c * v)
    return oc, cc, val


def scan(data="collect/data", start="20250101", when=GO, go_fn=None):
    """go_fn(날짜, 그날의 판단 값) → 하는 날인지. 주면 when 대신 쓴다(보정 규칙처럼 해마다 기준이 바뀌는 경우, §4-35)."""
    P = json.load(open(os.path.join(data, "pup_233740.json"), encoding="utf-8"))
    cond = compile(when, "<when>", "eval")
    days = [d for d in sorted(P) if d >= start and P[d].get("pup2") is not None]
    go = []
    for d in days:
        vals = {k: v for k, v in P[d].items() if v is not None}
        go.append(bool(go_fn(d, vals)) if go_fn else bool(eval(cond, {"__builtins__": {}}, vals)))
    items = json.load(open(os.path.join(data, "etf", "list.json"), encoding="utf-8"))
    out = []
    for x in items:
        path = os.path.join(data, "etf", x["code"] + ".csv")
        if not os.path.exists(path):
            continue
        D = load_daily(path)
        oc, cc, val = day_moves(D, days)
        have = [i for i, v in enumerate(oc) if v is not None]
        if len(have) < 20:
            continue
        g = [oc[i] - FEE2 for i in have if go[i]]
        r = [oc[i] - FEE2 for i in have if not go[i]]
        bh = 1.0
        for i in have:
            bh *= 1 + cc[i] / 100
        t = 0.0
        if len(g) > 2 and len(r) > 2:
            se = math.sqrt(statistics.variance(g) / len(g) + statistics.variance(r) / len(r))
            t = (statistics.mean(g) - statistics.mean(r)) / se if se > 0 else 0.0
        out.append({"code": x["code"], "name": x["name"], "tab": x["tab"], "pension": pension_ok(x["name"]), "lev": "레버리지" in x["name"] or "2X" in x["name"],
                    "first": days[have[0]], "n": len(have), "ng": len(g), "go": sum(g), "rest": sum(r), "every": sum(g) + sum(r), "win": sum(v > 0 for v in g) / len(g) * 100 if g else 0,
                    "worst": min(g) if g else 0, "avg_go": statistics.mean(g) if g else 0, "avg_rest": statistics.mean(r) if r else 0, "t": t, "bh": (bh - 1) * 100,
                    "amt": statistics.median(val) / 1e8 if val else 0, "oc": oc, "cc": cc})
    return days, go, out


def main():
    ap = argparse.ArgumentParser(description="지금 구조를 상장 ETF 전체에 넣어 본다")
    ap.add_argument("--start", default="20250101")
    ap.add_argument("--out", default="collect/data/etf_scan.json")
    a = ap.parse_args()
    days, go, R = scan(start=a.start)
    json.dump({"days": days, "go": [int(x) for x in go], "etf": R}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
    print("%s ~ %s %d거래일, 하는 날 %d일. ETF %d개(인버스 제외, 20일 이상 거래된 것) → %s" % (days[0], days[-1], len(days), sum(go), len(R), a.out))
    full = [x for x in R if x["first"] == days[0]]
    print("\n구분별(기간 처음부터 있던 %d개): 종목 수 | 하는 날 합의 중앙값 | 쉬는 날 합의 중앙값 | 들고 있기 중앙값 | 하는 날 합이 플러스인 종목 | 하는 날이 쉬는 날보다 뚜렷이 나은 종목(t ≥ 2)" % len(full))
    groups = [(TAB[k], [x for x in full if x["tab"] == k]) for k in sorted(TAB)] + [("퇴직연금 가능(이름으로 어림)", [x for x in full if x["pension"]]), ("레버리지", [x for x in full if x["lev"]]), ("전체", full)]
    for name, g in groups:
        if not g:
            continue
        print("  %-22s %4d | %+7.1f%% | %+7.1f%% | %+7.1f%% | %4d (%2.0f%%) | %4d (%2.0f%%)" % (
            name, len(g), statistics.median(x["go"] for x in g), statistics.median(x["rest"] for x in g), statistics.median(x["bh"] for x in g),
            sum(x["go"] > 0 for x in g), sum(x["go"] > 0 for x in g) / len(g) * 100, sum(x["t"] >= 2 for x in g), sum(x["t"] >= 2 for x in g) / len(g) * 100))
    liquid = [x for x in full if x["amt"] >= 10]
    print("\n하루 거래대금 10억 원 이상인 %d개 가운데 하는 날 합이 큰 것" % len(liquid))
    for x in sorted(liquid, key=lambda x: -x["go"])[:15]:
        print("  %s %-34s %-10s | 하는 날 %+7.1f%% (%3d일, 이익 %2.0f%%, 최악 %+5.1f%%) | 쉬는 날 %+7.1f%% | 들고 있기 %+6.1f%% | t=%+.1f%s" % (
            x["code"], x["name"], TAB[x["tab"]], x["go"], x["ng"], x["win"], x["worst"], x["rest"], x["bh"], x["t"], "" if x["pension"] else " · 퇴직연금 불가"))
    pen = [x for x in liquid if x["pension"]]
    print("\n그중 퇴직연금으로 살 수 있는 것(이름으로 어림) %d개 가운데 하는 날 합이 큰 것" % len(pen))
    for x in sorted(pen, key=lambda x: -x["go"])[:15]:
        print("  %s %-34s %-10s | 하는 날 %+7.1f%% (%3d일, 이익 %2.0f%%, 최악 %+5.1f%%) | 쉬는 날 %+7.1f%% | 들고 있기 %+6.1f%% | t=%+.1f" % (
            x["code"], x["name"], TAB[x["tab"]], x["go"], x["ng"], x["win"], x["worst"], x["rest"], x["bh"], x["t"]))


if __name__ == "__main__":
    main()
