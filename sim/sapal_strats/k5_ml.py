"""k5 — 학습 모형으로 매칭(다시 배우는 판, 1분봉 시험대 sim/sapal_min.py용).

생각: 'RSI 30 이하' 같은 고정 기준 대신, 종목마다 그날 앞의 W거래일 동안 "그 분의 상태(특징 66가지: RSI 3 · 5 · 9 · 14 · 28,
연속 하락 · 상승, 등락 1 ~ 60분, 고점 · 저점 · 시가 · 평균가 대비, 볼린저 · 스토캐스틱 · MACD, 꼬리, 출렁임, 거래량,
시각, 지수 · 1배 ETF · 쌍둥이 · 다른 시장, 그날 판정 pup2 · 간격)"에서 샀으면 결과가 어땠는지(정답: 비용 뺀 손익 %)를
모형으로 배워, 오늘 그 분의 예측이 '배운 날들 예측의 위 q'에 들 때만 산다. R거래일마다 다시 배운다(그날 앞의 날만 씀).

팔기(cfg = [tp, H, stop]): tp %(없으면 None) 위에 지정가 · H분 지나면 시장가 · 종가가 산 값 − stop %(없으면 None) 아래면 시장가 ·
15:19(그날 마지막 연속 매매 분)에 남은 것 시장가. 사는 시각은 9:01 ~ 15:10.
codes: 사는 종목(그 밖의 종목은 하루 0). numpy · scikit-learn 필요:
  SAPAL_MIN_LOCK=20260630 uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.sapal_min sim/sapal_strats/k5_ml.py --params '{...}'
같은 계산의 빠른 판(표로 미리 만든 것): collect/data/sapal_team3/k5/preds.py · wf.py. 이 파일은 그것과 날마다 같은 값이어야 한다.
"""
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import numpy as np

from sim.sapal_strats import k5_core as K

PARAMS = {"cfg": [None, 20, None], "model": "hgb", "W": 60, "R": 5, "mt": 20, "q": 0.99, "feats": "all", "size": 1.0,
          "last_hm": 1510, "codes": ["122630", "233740", "233160"], "seed": 0}
REB = ["tod", "rsi3", "rsi5", "rsi9", "rsi14", "rsi28", "rsi14_d3", "ndown", "nup", "runret", "ret1", "ret2", "ret3", "ret5", "ret10", "ret20", "ret30", "ret60",
       "dd_hi", "up_lo", "dd_hi30", "up_lo30", "vs_open", "vs_vwap", "vs_ema20", "vs_ema60", "bb20", "stoch14", "macdh", "rng", "lwick", "uwick", "body", "vola10", "vola30", "sd20", "vr1", "vr5", "dnvol10", "relcum", "dayrng", "daypos"]
NODAY = REB + ["iret1", "iret5", "iret15", "ivs_open", "ivs_pc", "irsi14", "resid_pc", "resid1", "resid3", "resid10", "tw_pc", "tw1", "tw5", "x_ret5", "x_ret15", "x_vs_pc"]
_MODELS = {}


def _cols(p):
    f = {"all": None, "reb": REB, "noday": NODAY}[p["feats"]] if isinstance(p["feats"], str) else p["feats"]
    return [K.NAMES.index(x) for x in f] if f else list(range(len(K.NAMES)))


def _tup(bars):
    a = np.array([(int(b[0]), b[1], b[2], b[3], b[4], b[5]) for b in bars], dtype=float)
    return (a[:, 0].astype(int), a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5])


def _model(kind, seed):
    from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
    from sklearn.linear_model import Ridge, LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    if kind == "hgb":
        return HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=1.0, random_state=seed)
    if kind == "ridge":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=100.0))
    if kind == "lr":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.05, max_iter=500))
    raise ValueError(kind)


def _pred(m, kind, X):
    return m.predict_proba(X)[:, 1] if kind == "lr" else m.predict(X)


def _fit(code, k, alldays, p):
    """alldays: [(날, 하루 tuple)] 이 종목의 그날 앞 날 전부(k개). k 앞 W일(1번 날부터)로 배운다."""
    key = (code, k, repr(sorted((a, repr(b)) for a, b in p.items() if a not in ("size", "last_hm", "codes"))))
    if key in _MODELS:
        return _MODELS[key]
    cfg = tuple(p["cfg"])
    cols = _cols(p)
    Xs, ys = [], []
    for i in range(max(1, k - p["W"]), k):
        d, full = alldays[i]
        past = alldays[max(0, i - 6):i]
        X = K.feats_day(code, d, full, past, K.aux_for(code, d))
        mask = K.entry_mask(full[0])
        idx, R, E = K.outcomes_day(full, [cfg], mask)
        Xs.append(X[idx][:, cols])
        ys.append(R[:, 0])
    X, y = np.vstack(Xs), np.concatenate(ys)
    if len(y) < 1000:
        _MODELS[key] = None
        return None
    m = _model(p["model"], p.get("seed", 0))
    m.fit(X, (y > 0).astype(int) if p["model"] == "lr" else np.clip(y, -3, 3))
    thr = float(np.quantile(_pred(m, p["model"], X), p["q"]))
    _MODELS[key] = (m, thr)
    return _MODELS[key]


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.on = day.code in self.p["codes"]
        self.mdl = None
        self.ready = False
        self.lots = {}            # lid → (산 분, 산 값)
        hm = np.array([int(b[0]) for b in day.bars])
        self.xb = K.exit_bar(hm)  # 그날 마지막 연속 매매 분(시각표만 봄)

    def _prepare(self, ctx):
        self.ready = True
        if not self.on:
            return
        past = ctx.past(100000)
        k = len(past)
        p = self.p
        if k < p["mt"]:
            return
        anchor = p["mt"] + (k - p["mt"]) // p["R"] * p["R"]
        allp = [(d, _tup(b)) for d, b in past]
        self.allp = allp
        r = _fit(ctx.day.code, anchor, allp, p)
        if r is not None:
            self.mdl, self.thr = r

    def on_bar(self, ctx):
        if not self.ready:
            self._prepare(ctx)
        m = ctx.m
        hm = int(ctx.bar[0])
        c = ctx.bar[4]
        p = self.p
        cfg = p["cfg"]
        held = {L["id"] for L in ctx.lots()}
        for lid in list(self.lots):                       # 지정가로 팔린 것 정리
            if lid not in held:
                del self.lots[lid]
        for lid, (m0, b) in list(self.lots.items()):      # 시간 · 손절 · 장 끝
            if m - m0 >= cfg[1] or m >= self.xb or (cfg[2] is not None and c <= b * (1 - cfg[2] / 100)):
                ctx.sell(lid)
                del self.lots[lid]
        if self.mdl is None or m < 1 or hm > p["last_hm"] or m >= self.xb:
            return
        today = _tup(ctx.bars_so_far())
        d = ctx.day.code
        X = K.feats_day(d, ctx.day.d, today, self.allp[-6:], K.aux_for(d, ctx.day.d, hm_cut=hm))
        x = X[-1:, _cols(p)]
        if _pred(self.mdl, p["model"], x)[0] < self.thr:
            return
        lid = ctx.buy(p["size"])
        if lid is None:
            return
        t = ctx.day.tick
        b = c + t
        self.lots[lid] = (m, b)
        if cfg[0] is not None:
            ctx.limit_sell(lid, b + np.ceil(cfg[0] / 100 * b / t - 1e-9) * t)


def make(p):
    return S(p)
