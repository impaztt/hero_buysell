#!/usr/bin/env python3
"""날을 고르는 판단을 다시 따져 보는 데 쓰는 자료와 계산(§4-25).

  table()        장 시작 때 아는 값 43가지(이 종목 · KODEX 레버리지 · 전날 밤 미국 · VIX · 환율 · 지수 간격)와 그날 낮의 등락(시가 → 종가), 그날 저가.
  roll_predict() 날마다(또는 며칠마다) 그 앞의 일정 기간만으로 다시 배워 그날을 맞힌다. 뒤의 자료는 쓰지 않는다.
  by_year()      해별 합을 한 줄로 찍는다.

해 본 결과(2026-12-17): 최근 120 · 250 · 500일로 다시 배우는 선형 · 나무 모델은 8년 합 +22 ~ +180%로,
지금 쓰는 '오를 확률'(sim/study_dayup.py의 pup2, 0.50 이상이면 +220%)보다 낫지 않았다. 그래서 날 고르기는 바꾸지 않고
'확신에 따라 넣는 돈을 다르게 + 하루 손실 한도'(rules/ledger.json의 tiers · stop_cap)로 고도화했다.

사용(저장소 맨 위 폴더에서. numpy · scikit-learn 필요)
  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/daymodel.py     다시 배우는 선형 모델의 해별 성적(2019년부터)

자료는 네이버 공개 시세에서 받는다(collect/data/dayraw.json에 그날 하루 동안 넣어 둔다. --refresh면 다시 받는다).
"""
import bisect
import datetime
import json
import math
import os
import sys
import urllib.request

import numpy as np

FEE2 = 0.03
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "collect", "data", "dayraw.json")
OWN = ["gap", "pd", "pn", "r5", "r20", "ma20", "ma60", "ma120", "vol5", "vol20", "cloc", "vr", "gapz"]


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode())


def fetch(refresh=False):
    """{이름: {날짜: [시, 고, 저, 종, 량]}}와 환율 {날짜: 값}."""
    today = datetime.date.today().isoformat()
    if not refresh and os.path.exists(CACHE):
        d = json.load(open(CACHE, encoding="utf-8"))
        if d.get("day") == today:
            return d["S"], d["fx"]
    S = {}
    for k, p in (("B", "domestic/item/233740"), ("A", "domestic/item/122630"), ("nq", "foreign/index/.IXIC"), ("sox", "foreign/index/.SOX"), ("spx", "foreign/index/.INX"),
                 ("vix", "foreign/index/.VIX"), ("kq", "domestic/index/KOSDAQ"), ("ks", "domestic/index/KOSPI")):
        d = _get("https://api.stock.naver.com/chart/%s/day?startDateTime=200001010000&endDateTime=209912312359" % p)
        S[k] = {x["localDate"]: [float(x["openPrice"]), float(x["highPrice"]), float(x["lowPrice"]), float(x["closePrice"]), float(x.get("accumulatedTradingVolume") or 0)]
                for x in d if x.get("openPrice") and x.get("closePrice")}
    fx = {}
    for page in range(1, 80):
        d = _get("https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices?page=%d&pageSize=60" % page)
        if not d:
            break
        for x in d:
            fx[x["localTradedAt"][:10].replace("-", "")] = float(x["closePrice"].replace(",", ""))
        if len(d) < 60:
            break
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump({"day": today, "S": S, "fx": fx}, open(CACHE, "w", encoding="utf-8"))
    return S, fx


def own_features(D):
    """한 종목의 날짜별 장 시작 전 값. 앞의 130일은 뺀다."""
    ds = sorted(D)
    O, H, Lo, C, V = (np.array([D[d][k] for d in ds], float) for k in range(5))
    out = {}
    for i in range(130, len(ds)):
        gap = math.log(O[i] / C[i - 1]) * 100
        if abs(gap) > 25:
            continue
        vol5 = float(((H[i - 5:i] - Lo[i - 5:i]) / O[i - 5:i]).mean() * 100)
        rng = H[i - 1] - Lo[i - 1]
        out[ds[i]] = {"gap": gap, "pd": math.log(C[i - 1] / O[i - 1]) * 100, "pn": math.log(O[i - 1] / C[i - 2]) * 100, "r5": math.log(C[i - 1] / C[i - 6]) * 100, "r20": math.log(C[i - 1] / C[i - 21]) * 100,
                      "ma20": (C[i - 1] / C[i - 20:i].mean() - 1) * 100, "ma60": (C[i - 1] / C[i - 60:i].mean() - 1) * 100, "ma120": (C[i - 1] / C[i - 120:i].mean() - 1) * 100,
                      "vol5": vol5, "vol20": float(((H[i - 20:i] - Lo[i - 20:i]) / O[i - 20:i]).mean() * 100), "cloc": (C[i - 1] - Lo[i - 1]) / rng if rng > 0 else 0.5,
                      "vr": V[i - 1] / V[i - 21:i - 1].mean() if V[i - 21:i - 1].mean() > 0 else 1.0, "gapz": gap / vol5 if vol5 > 0 else 0.0,
                      "oc": (C[i] / O[i] - 1) * 100, "lo": (Lo[i] / O[i] - 1) * 100, "hi": (H[i] / O[i] - 1) * 100}
    return out


def table(code="B", other="A", refresh=False, end="99999999"):
    """→ (날짜들, 값 이름들, X, 그날 낮의 등락 %(수수료 빼기 전), 그날 저가의 시가 대비 %)"""
    S, fx = fetch(refresh)
    PF = {k: own_features(S[k]) for k in (code, other)}
    fxk = sorted(fx)
    keys = {k: sorted(S[k]) for k in S}

    def before(name, d, k=0):
        j = bisect.bisect_left(keys[name], d) - 1 - k
        return S[name][keys[name][j]] if j >= 0 else None

    names = [code + "_" + k for k in OWN] + [other + "_" + k for k in ("gap", "pd", "r5", "ma20")] + ["gap_diff", "mon", "tue", "wed", "thu"]
    names += [n + s for n in ("nq", "sox", "spx") for s in ("_ret", "_day", "_r5")] + ["vix", "vix_chg", "kq_pd", "kq_ret", "kq_gap", "ks_pd", "ks_ret", "ks_gap", "fx1", "fx5", "gap_nq", "gap_kq", "gap_ks"]
    days, rows, y, lo = [], [], [], []
    for d in sorted(PF[code]):
        if d not in PF[other] or d >= end:
            continue
        f = PF[code][d]
        r = [f[k] for k in OWN] + [PF[other][d][k] for k in ("gap", "pd", "r5", "ma20")] + [f["gap"] - PF[other][d]["gap"]]
        r += [1.0 if datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])).weekday() == w else 0.0 for w in range(4)]
        nq = 0.0
        for n in ("nq", "sox", "spx"):
            a, b, c5 = before(n, d), before(n, d, 1), before(n, d, 5)
            v = [math.log(a[3] / b[3]) * 100 if a and b else 0.0, math.log(a[3] / a[0]) * 100 if a else 0.0, math.log(a[3] / c5[3]) * 100 if a and c5 else 0.0]
            if n == "nq":
                nq = v[0]
            r += v
        a, b = before("vix", d), before("vix", d, 1)
        r += [a[3] if a else 20.0, math.log(a[3] / b[3]) * 100 if a and b else 0.0]
        gaps = {}
        for n in ("kq", "ks"):
            a, b = before(n, d), before(n, d, 1)
            gaps[n] = math.log(S[n][d][0] / a[3]) * 100 if a and d in S[n] else 0.0
            r += [math.log(a[3] / a[0]) * 100 if a else 0.0, math.log(a[3] / b[3]) * 100 if a and b else 0.0, gaps[n]]
        j = bisect.bisect_left(fxk, d) - 1
        r += [math.log(fx[fxk[j]] / fx[fxk[j - 1]]) * 100 if j >= 1 else 0.0, math.log(fx[fxk[j]] / fx[fxk[j - 5]]) * 100 if j >= 5 else 0.0]
        r += [f["gap"] - 2 * nq, f["gap"] - 2 * gaps["kq"], f["gap"] - 2 * gaps["ks"]]
        days.append(d)
        rows.append(r)
        y.append(f["oc"])
        lo.append(f["lo"])
    return days, names, np.clip(np.nan_to_num(np.array(rows, float)), -60, 60), np.array(y), np.array(lo)


def roll_predict(X, y, make, window=500, step=5, start=400, target="ret"):
    """i번째 날을 그 앞의 window일만으로 배워 맞힌다(step일마다 다시 배운다). target "ret"이면 그날 등락 자체를, "up"이면 오를 확률을 낸다."""
    out = np.full(len(y), np.nan)
    mdl = None
    for i in range(start, len(y)):
        if mdl is None or (i - start) % step == 0:
            a = max(0, i - window) if window else 0
            mdl = make().fit(X[a:i], y[a:i] if target == "ret" else (y[a:i] > 0).astype(int))
        out[i] = mdl.predict(X[i:i + 1])[0] if target == "ret" else mdl.predict_proba(X[i:i + 1])[0, 1]
    return out


def by_year(days, pnl, traded, label):
    """해별 합을 한 줄로."""
    ys = sorted(set(d[:4] for d in days))
    parts, pos = [], 0
    for yv in ys:
        ix = [i for i, d in enumerate(days) if d[:4] == yv]
        s = sum(pnl[i] for i in ix)
        pos += s > 0
        parts.append("%s %+5.0f(%3d)" % (yv[2:], s, sum(traded[i] for i in ix)))
    tr = [pnl[i] for i in range(len(days)) if traded[i]]
    t = np.mean(tr) / (np.std(tr, ddof=1) / len(tr) ** 0.5) if len(tr) > 2 else 0
    print("  %-34s 합 %+6.0f%% | 거래 %4d일 | 평균 %+.3f%% (t=%+.1f) | 이익 난 날 %2.0f%% | 최악 %+5.1f%% | 플러스인 해 %d/%d | %s" % (
        label, sum(pnl), len(tr), np.mean(tr) if tr else 0, t, np.mean(np.array(tr) > 0) * 100 if tr else 0, min(tr) if tr else 0, pos, len(ys), " ".join(parts)))


if __name__ == "__main__":
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    days, names, X, y, lo = table(refresh="--refresh" in sys.argv)
    print("%d일 (%s ~ %s), 값 %d가지" % (len(days), days[0], days[-1], X.shape[1]))
    ridge = lambda: make_pipeline(StandardScaler(), Ridge(alpha=50.0))
    pred = roll_predict(X, y, ridge, window=500, step=5)
    ok = ~np.isnan(pred)
    d2 = [d for d, k in zip(days, ok) if k]
    for th in (0.0, 0.1, 0.2):
        tr = (pred[ok] > th)
        by_year(d2, np.where(tr, y[ok] - FEE2, 0.0), tr, "기대 등락 %+.1f%% 넘는 날" % th)
