#!/usr/bin/env python3
"""보정 규칙(§4-35): '하는 날'의 기준을 해마다 그 앞의 해들만 보고 다시 고른다(walk-forward).

  python -m sim.recal              주요 ETF 일봉을 받아(collect/data/long/) 해마다의 기준을 고르고 collect/data/recal.json에 쓴다. 해마다 · 종목마다의 성적표도 찍는다.
  python -m sim.recal --no-fetch   받아 둔 일봉으로만

규칙: 그날 아침의 '오를 가능성'(코스닥150레버리지로 계산한 pup2, sim/study_dayup.py)이 그해의 기준 이상이면 사서 종가에 판다. 힘 비교(gap_diff)와 손실 한도는 쓰지 않는다.
판정은 9시 시가가 찍힌 뒤에 나오므로 시가에는 살 수 없다. 늦게 사는 비용(SLIP_K × 직전 5일 평균 하루 폭 + 호가 반 칸, slip())을 낮 등락에서 뺀다(§4-36).
  1분봉 257일(관심 종목 20개, 2025-12 ~ 2026-12)에서 사는 날의 시가 → 09:01은 평균 +0.16%(가운데 +0.08%)이고, 하루 폭에 견준 비율은 평균 0.027(가운데 0.016)이었다.
  쉬는 날은 −0.05%로, 오르는 날을 고른 만큼 첫 1분에 이미 오른 몫이다. 평균 쪽(0.027)을 쓴다.
그해의 기준: 그 앞의 해들(2년 이상) 동안 코스닥 · 반도체 ETF 다섯(BASKET)의 평균 낮 등락(비용을 뺀 값) 합이 가장 컸던 값을 GRID에서 고른다. 그래서 그해의 성적은 기준을 고를 때 보지 않은 값이다.
비용을 넣고 고르면 기준이 높아진다(날이 줄고 날마다의 몫이 커진다). --ideal이면 시가에 샀다고 보고 고른다(비교용).
pup2 자체도 해마다 그 앞의 해로만 배운 값이다. 다만 '힘 비교를 빼고 오를 가능성만 쓴다'는 틀과 GRID · BASKET은 2019 ~ 2026년 전체를 본 뒤에 정했다.

진단(2019-01 ~ 2026-12, 코스닥150레버리지 낮 등락): 오를 가능성 0.55 이상인 날만 하루 평균 +0.50%(t = 2.7, 8년 중 7년 플러스), 0.434 ~ 0.55는 0 근처이거나 마이너스,
0.434 미만은 마이너스(t = −2.4 · −3.3). 힘 비교는 해마다 방향이 바뀌고 2026년이 거의 전부. 손실 한도 · KODEX 레버리지로 만든 오를 가능성(코스피 종목용)은 더 나빴다.
"""
import argparse
import csv
import datetime
import json
import math
import os
import statistics
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "collect", "data")
LONG = os.path.join(DATA, "long")
BASKET = ["233740", "229200", "091160", "232080", "091230"]            # 코스닥150레버리지, 코스닥150, KODEX 반도체, TIGER 코스닥150, TIGER 반도체
SHOW = BASKET + ["122630", "069500", "102110", "148020", "278530"]      # 성적표에 같이 찍는 코스피 쪽
NAMES = {"233740": "KODEX 코스닥150레버리지", "229200": "KODEX 코스닥150", "091160": "KODEX 반도체", "232080": "TIGER 코스닥150", "091230": "TIGER 반도체",
         "122630": "KODEX 레버리지", "069500": "KODEX 200", "102110": "TIGER 200", "148020": "RISE 200", "278530": "KODEX 200TR"}
GRID = (0.434, 0.45, 0.48, 0.50, 0.52, 0.55, 0.58, 0.60)
FEE2 = 0.03
MIN_YEARS = 2
SLIP_K = 0.027                 # 늦게 사는 비용 = SLIP_K × 직전 5일 평균 하루 폭(%) + 호가 반 칸


def fetch(codes, start="20180101"):
    """네이버 공개 일봉을 collect/data/long/<종목>.csv로 받는다. 장이 끝나기 전(15:40 전)이면 오늘 줄은 저장하지 않는다."""
    os.makedirs(LONG, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    skip = now.strftime("%Y%m%d") if now.strftime("%H%M") < "1540" else None
    for c in codes:
        url = "https://api.stock.naver.com/chart/domestic/item/%s/day?startDateTime=%s0000&endDateTime=209912312359" % (c, start)
        for k in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
                    d = json.loads(r.read().decode())
                break
            except Exception:
                if k == 3:
                    raise
                time.sleep(2)
        rows = [(x["localDate"], x["openPrice"], x["highPrice"], x["lowPrice"], x["closePrice"], x.get("accumulatedTradingVolume") or 0)
                for x in d if x.get("openPrice") and x.get("closePrice") and x["localDate"] != skip]
        with open(os.path.join(LONG, c + ".csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "o", "h", "l", "c", "v"])
            w.writerows(rows)


def load(code):
    with open(os.path.join(LONG, code + ".csv"), encoding="utf-8") as f:
        return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f)}


def slip(o, vol5, k=SLIP_K):
    """판정을 보고 9시 1분쯤 살 때 시가보다 더 내는 몫(%): k × 직전 5일 평균 하루 폭 + 호가 반 칸."""
    return k * vol5 + 0.5 * (5 if o >= 2000 else 1) / o * 100


def day_returns(codes, real=True):
    """{종목: {날짜: 시가 → 종가 % − 수수료 − (real이면) 늦게 사는 비용}}"""
    out = {}
    for c in codes:
        D = load(c)
        ds = sorted(D)
        out[c] = {}
        for j, d in enumerate(ds):
            o, _, _, cl = D[d]
            if o <= 0:
                continue
            prev = ds[max(0, j - 5):j]
            vol5 = statistics.mean((D[q][1] - D[q][2]) / D[q][0] * 100 for q in prev) if prev else 3.0
            out[c][d] = (cl / o - 1) * 100 - FEE2 - (slip(o, vol5) if real else 0.0)
    return out


def pick(days, pup, R, basket, grid=GRID, min_years=MIN_YEARS):
    """해마다 그 앞의 해들로 기준을 고른다. days: 날짜들, pup: {날짜: 오를 가능성}, R: day_returns 결과. → {해: 기준}
    목표: 그 앞의 해들에서 '오를 가능성 ≥ 기준'인 날의, 바구니 종목 평균 낮 등락의 합. 같으면 작은 기준(날이 많은 쪽)."""
    years = sorted({d[:4] for d in days})
    mean = {d: statistics.mean(v) for d in days for v in [[R[c][d] for c in basket if d in R[c]]] if v}
    th = {}
    for k, y in enumerate(years + [str(int(years[-1]) + 1)]):
        prev = years[:k]
        if len(prev) < min_years:
            continue
        tr = [d for d in days if d[:4] in prev and d in mean]
        th[y] = max(grid, key=lambda a: (round(sum(mean[d] for d in tr if pup[d] >= a), 9), -a))
    return th


def tstat(a):
    return statistics.mean(a) / (statistics.stdev(a) / math.sqrt(len(a))) if len(a) > 2 and statistics.stdev(a) > 0 else 0.0


def main():
    ap = argparse.ArgumentParser(description="하는 날의 기준을 해마다 그 앞의 해들로 다시 고른다")
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--ideal", action="store_true", help="시가에 샀다고 보고(늦게 사는 비용 없이) 고르고 찍는다. 비교용")
    a = ap.parse_args()
    if not a.no_fetch:
        fetch(SHOW)
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    R, R0 = day_returns(SHOW, real=True), day_returns(SHOW, real=False)
    days = [d for d in sorted(P) if P[d].get("pup2") is not None and all(d in R[c] for c in ("233740", "229200"))]
    pup = {d: P[d]["pup2"] for d in days}
    th, th0 = pick(days, pup, R, BASKET), pick(days, pup, R0, BASKET)
    if a.ideal:
        R, th = R0, th0
    years = sorted({d[:4] for d in days})
    print("오를 가능성(pup2) %s ~ %s %d일. 해마다 그 앞의 해들로 고른 기준(%s): %s" % (days[0], days[-1], len(days), "시가에 샀다고 봄" if a.ideal else "9시 1분에 산다고 보고 비용을 뺌", " ".join("%s:%.3g" % (y, v) for y, v in th.items())))
    print("\n종목마다 · 해마다 '오를 가능성 ≥ 그해 기준'인 날의 낮 등락 합(%%, 산 날%s). 고를 때 본 적 없는 값이다." % ("" if a.ideal else ", 늦게 사는 비용을 뺌"))
    summ = {}
    for c in SHOW:
        cells, allv = [], []
        for y in years:
            if y not in th:
                continue
            v = [R[c][d] for d in days if d[:4] == y and pup[d] >= th[y] and d in R[c]]
            cells.append("%s %+6.1f(%3d)" % (y, sum(v), len(v)))
            allv += v
        summ[c] = {"sum": round(sum(allv), 2), "n": len(allv), "mean": round(statistics.mean(allv), 4) if allv else 0, "t": round(tstat(allv), 2)}
        print("  %-24s %s | 합 %+7.1f · 하루 평균 %+.3f%% (t=%+.1f)" % (NAMES[c], " ".join(cells), sum(allv), summ[c]["mean"], summ[c]["t"]))
    if a.ideal:
        print("\n--ideal은 비교용이라 recal.json을 쓰지 않는다.")
        return
    out = {"made": datetime.date.today().isoformat(), "rule": "pup2 >= th[해]", "basket": BASKET, "grid": list(GRID), "min_years": MIN_YEARS, "slip_k": SLIP_K,
           "th": th, "th_ideal": th0, "summary": summ, "data": [days[0], days[-1]]}
    with open(os.path.join(DATA, "recal.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("\n→ %s (올해 %s의 기준 %.3g)" % (os.path.join(DATA, "recal.json"), years[-1], th.get(years[-1], float("nan"))))


if __name__ == "__main__":
    main()
