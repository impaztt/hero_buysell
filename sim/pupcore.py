"""오를 가능성(pup2)의 재료와 모델 — sim/study_dayup.py(해마다 다시 배우는 계산)와 sim/fastpup.py(장 시작 1초 판정)가 같이 쓴다.
여기를 고치면 두 계산이 함께 바뀐다. 고친 뒤에는 python -m sim.fastpup --check 로 둘이 같은 값을 내는지 본다.

값(43가지): 1부 13가지(밤사이 간격, 전날 · 5일 · 20일 등락, 20 · 60 · 120일 평균 대비, 출렁임, 전날 종가 위치, 거래량, 간격 ÷ 출렁임)
  + 다른 종목의 간격 · 전날 · 5일 · 20일 평균 대비 + 두 종목 간격의 차 + 요일 넷
  + 전날 밤 나스닥 · 반도체 · S&P500(전날 대비 · 그날 시가 대비 · 5일), VIX(값 · 전날 대비), 코스닥 · 코스피 지수(전날 낮 · 전날 대비 · 오늘 시가의 간격), 환율(1일 · 5일)
  + 간격 − 2 × 나스닥 전날 등락, 간격 − 2 × 코스닥 지수 간격, 간격 − 2 × 코스피 지수 간격.
그날 판단에 쓰는 그날의 값은 시가뿐이다(두 ETF의 시가, 두 지수의 시가). 그 밖에는 모두 전날까지의 값이다.
"""
import bisect
import datetime
import json
import os
import time
import urllib.request

import numpy as np

NAMES = ["gap", "pd", "pn", "r5", "r20", "ma20", "ma60", "ma120", "vol5", "vol20", "cloc", "vr", "gapz"]
EXT_PATHS = (("nq", "foreign/index/.IXIC"), ("sox", "foreign/index/.SOX"), ("spx", "foreign/index/.INX"), ("vix", "foreign/index/.VIX"),
             ("kq", "domestic/index/KOSDAQ"), ("ks", "domestic/index/KOSPI"))
UA = {"User-Agent": "Mozilla/5.0"}


def _get(url, timeout=40):
    for i in range(4):                               # 아침 준비가 조회 한 번의 실패로 멈추지 않게(2026-12-22 고침)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception:
            if i == 3:
                raise
            time.sleep(1 + 2 * i)


def daily(code, end="99999999"):
    """네이버 공개 일봉 {날짜: (시, 고, 저, 종, 거래량)}, end 앞의 날만."""
    d = _get("https://api.stock.naver.com/chart/domestic/item/%s/day?startDateTime=200001010000&endDateTime=209912312359" % code)
    return {x["localDate"]: (x["openPrice"], x["highPrice"], x["lowPrice"], x["closePrice"], x.get("accumulatedTradingVolume") or 0)
            for x in d if x.get("openPrice") and x.get("closePrice") and x["localDate"] < end}


def _pre_at(ds, O, H, Lo, C, V, i):
    gap = np.log(O[i] / C[i - 1]) * 100
    if abs(gap) > 25:
        return None
    vol5 = float(((H[i - 5:i] - Lo[i - 5:i]) / O[i - 5:i]).mean() * 100)
    rng = H[i - 1] - Lo[i - 1]
    return {"gap": gap, "pd": np.log(C[i - 1] / O[i - 1]) * 100, "pn": np.log(O[i - 1] / C[i - 2]) * 100, "r5": np.log(C[i - 1] / C[i - 6]) * 100, "r20": np.log(C[i - 1] / C[i - 21]) * 100,
            "ma20": (C[i - 1] / C[i - 20:i].mean() - 1) * 100, "ma60": (C[i - 1] / C[i - 60:i].mean() - 1) * 100, "ma120": (C[i - 1] / C[i - 120:i].mean() - 1) * 100,
            "vol5": vol5, "vol20": float(((H[i - 20:i] - Lo[i - 20:i]) / O[i - 20:i]).mean() * 100), "cloc": (C[i - 1] - Lo[i - 1]) / rng if rng > 0 else 0.5,
            "vr": V[i - 1] / V[i - 21:i - 1].mean() if V[i - 21:i - 1].mean() > 0 else 1.0, "gapz": gap / vol5 if vol5 > 0 else 0.0,
            "y": np.log(C[i] / O[i]) * 100 - 0.03}


def _arrays(D):
    ds = sorted(D)
    return (ds, np.array([D[d][0] for d in ds], float), np.array([D[d][1] for d in ds], float), np.array([D[d][2] for d in ds], float),
            np.array([D[d][3] for d in ds], float), np.array([D[d][4] for d in ds], float))


def pre_features(D, dates=None):
    """날짜별 장 시작 전 값. D: {날짜: (시,고,저,종,량)}. 반환 {날짜: {이름: 값}} (앞의 130일은 뺀다). y는 그날 시가 → 종가(맞힐 것)."""
    ds, O, H, Lo, C, V = _arrays(D)
    out = {}
    for i in range(130, len(ds)):
        f = _pre_at(ds, O, H, Lo, C, V, i)
        if f is not None:
            out[ds[i]] = f
    return out


def pre_today(D, day, open_):
    """그날(day)의 장 시작 전 값만: day 앞의 일봉 + 그날 시가. 그날의 고가 · 저가 · 종가는 쓰지 않는다(y는 계산하지 않음)."""
    E = {d: v for d, v in D.items() if d < day}
    E[day] = (open_, open_, open_, open_, 0)
    ds, O, H, Lo, C, V = _arrays(E)
    if len(ds) <= 130:
        return None
    f = _pre_at(ds, O, H, Lo, C, V, len(ds) - 1)
    if f is not None:
        f.pop("y")
    return f


def series(path, end="99999999"):
    d = _get("https://api.stock.naver.com/chart/%s/day?startDateTime=200001010000&endDateTime=209912312359" % path)
    out = {x["localDate"]: (float(x["openPrice"]), float(x["highPrice"]), float(x["lowPrice"]), float(x["closePrice"])) for x in d if x.get("openPrice") and x.get("closePrice") and x["localDate"] < end}
    return out, sorted(out)


def fx_series():
    out = {}
    for page in range(1, 80):
        d = _get("https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices?page=%d&pageSize=60" % page)
        if not d:
            break
        for x in d:
            out[x["localTradedAt"][:10].replace("-", "")] = float(x["closePrice"].replace(",", ""))
        if len(d) < 60:
            break
    return out, sorted(out)


def fetch_ext(end="99999999"):
    """밖의 자료: {이름: (값 사전, 날짜 목록)}와 환율 (값 사전, 날짜 목록).
    VIX는 S&P500 거래일에 맞춘다(휴장일 줄을 버리고, 하루 앞 날짜로 붙은 줄은 제 날짜로, sim/uscal.py · §4-49)."""
    from sim.uscal import align
    E = {k: series(p, end) for k, p in EXT_PATHS}
    v = align(E["vix"][0], E["spx"][1])
    E["vix"] = (v, sorted(v))
    return E, fx_series()


def before(EXT, name, d, k=0):
    """그 자료에서 날짜가 d보다 앞선 것 중 가장 최근(k=0), 그 k개 앞. 미국 장은 한국 날짜 d의 새벽에 끝나므로 d보다 앞선 날짜까지만 쓴다."""
    S, keys = EXT[name]
    j = bisect.bisect_left(keys, d) - 1 - k
    return S[keys[j]] if j >= 0 else None


def more(EXT, FX, FXK, d, idx_open=None):
    """밖의 값 19가지와 나스닥 전날 등락, 두 지수의 간격. idx_open: {"kq": 코스닥 지수 시가, "ks": 코스피 지수 시가}(그날 시가를 밖에서 줄 때)."""
    f = []
    for n in ("nq", "sox", "spx"):
        a, b_, c5 = before(EXT, n, d), before(EXT, n, d, 1), before(EXT, n, d, 5)
        f += [np.log(a[3] / b_[3]) * 100 if a and b_ else 0.0, np.log(a[3] / a[0]) * 100 if a else 0.0, np.log(a[3] / c5[3]) * 100 if a and c5 else 0.0]
    a, b_ = before(EXT, "vix", d), before(EXT, "vix", d, 1)
    f += [a[3] if a else 20.0, np.log(a[3] / b_[3]) * 100 if a and b_ else 0.0]
    gaps = {}
    for n in ("kq", "ks"):
        a, b_ = before(EXT, n, d), before(EXT, n, d, 1)
        S = EXT[n][0]
        o = idx_open.get(n) if idx_open else (S[d][0] if d in S else None)
        gaps[n] = np.log(o / a[3]) * 100 if a and o else 0.0
        f += [np.log(a[3] / a[0]) * 100 if a else 0.0, np.log(a[3] / b_[3]) * 100 if a and b_ else 0.0, gaps[n]]
    j = bisect.bisect_left(FXK, d) - 1
    f += [np.log(FX[FXK[j]] / FX[FXK[j - 1]]) * 100 if j >= 1 else 0.0, np.log(FX[FXK[j]] / FX[FXK[j - 5]]) * 100 if j >= 5 else 0.0]
    return f, f[0], gaps


def weekday(d):
    return [1.0 if datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])).weekday() == w else 0.0 for w in range(4)]


def row(pf_code, pf_other, d, ext_f, nq, gaps):
    """한 날의 값 43가지(순서가 모델의 입력 순서다)."""
    g = pf_code["gap"]
    return ([pf_code[k] for k in NAMES] + [pf_other[k] for k in ("gap", "pd", "r5", "ma20")] + [g - pf_other["gap"]] + weekday(d) + ext_f
            + [g - 2 * nq, g - 2 * gaps["kq"], g - 2 * gaps["ks"]])


def clip(X):
    return np.clip(np.nan_to_num(np.array(X, float)), -60, 60)


SEEDS = tuple(int(x) for x in os.environ.get("PUP_SEEDS", "0,1,2,3,4").split(","))   # PUP_SEEDS로 바꿔 흔들림을 잴 수 있다. 난수가 있는 두 모델(부스팅 · 숲)은 이 다섯 난수로 배워 평균한다(§4-49: 난수 하나에 해마다 기준이 흔들렸다)


def _gb(seed):
    from sklearn.ensemble import GradientBoostingClassifier
    return GradientBoostingClassifier(n_estimators=120, max_depth=2, learning_rate=0.04, subsample=0.8, random_state=seed)


def _rf(seed):
    from sklearn.ensemble import RandomForestClassifier
    return RandomForestClassifier(n_estimators=300, max_depth=4, min_samples_leaf=20, random_state=seed, n_jobs=-1)


class SeedAvg:
    """같은 모델을 난수만 바꿔 여러 번 배우고 확률을 평균한다(fit · predict_proba만, 피클 가능)."""

    def __init__(self, make, seeds=SEEDS):
        self.make, self.seeds = make, tuple(seeds)

    def fit(self, X, y):
        self.models_ = [self.make(s).fit(X, y) for s in self.seeds]
        self.classes_ = self.models_[0].classes_
        return self

    def predict_proba(self, X):
        return sum(m.predict_proba(X) for m in self.models_) / len(self.models_)


def models5():
    """pup2의 모델 다섯(평균을 쓴다)."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return {"비슷한 날 30일": lambda: make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=30)),
            "비슷한 날 60일": lambda: make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=60)),
            "로지스틱": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=800)),
            "부스팅": lambda: SeedAvg(_gb),
            "숲": lambda: SeedAvg(_rf)}
