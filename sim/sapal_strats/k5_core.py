"""k5(학습 모형으로 매칭) 공용: 1분봉 상태 값(특징) · 정답(살 때마다의 결과) · 자료 읽기.

모든 특징은 '그 분이 끝난 순간'까지의 값만 쓴다(인과적). feats_day(...)를 하루 전체로 부르든 그 분까지 자른 앞부분으로
부르든 그 분의 줄은 같다(collect/data/sapal_team3/k5/check_causal.py로 확인).
자료 잠금: 환경 변수 SAPAL_MIN_LOCK(없으면 20260630) 뒤의 날은 읽지 않는다.
"""
import csv
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "collect", "data")
FEE = 0.00015
WARM = 120                     # 앞날 마지막 몇 분을 지표 예열에 쓰나

AUX = {  # 지수 · 1배 ETF · 쌍둥이 · 다른 시장
    "122630": {"idx": "idx001", "one": "069500", "twin": None, "cross": "233740", "pup": "122630"},
    "233740": {"idx": "idx101", "one": "229200", "twin": "233160", "cross": "122630", "pup": "233740"},
    "233160": {"idx": "idx101", "one": "229200", "twin": "233740", "cross": "122630", "pup": "233740"},
}


def lock():
    return os.environ.get("SAPAL_MIN_LOCK", "20260630")


def tick(p):
    return 5 if p >= 2000 else 1


_S = {}


def series(name):
    """name: 종목 코드 또는 idx001 · idx101 → {날: (hhmm int 배열, o, h, l, c, v)}. 잠금 뒤 날은 버린다."""
    if name in _S:
        return _S[name]
    fn = "kiwoom_idxmin_%s.csv" % name[3:] if name.startswith("idx") else "kiwoom_min_%s.csv" % name
    L = lock()
    D = {}
    with open(os.path.join(DATA, fn), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if d > L:
                continue
            D.setdefault(d, []).append((int(r["tm"][8:12]), float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    out = {}
    for d, b in D.items():
        a = np.array(b, dtype=float)
        out[d] = (a[:, 0].astype(int), a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5])
    _S[name] = out
    return out


_P = {}


def pup(code):
    k = AUX[code]["pup"]
    if k not in _P:
        p = os.path.join(DATA, "pup_%s.json" % k)
        _P[k] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _P[k]


def cont_mask(hm):
    """연속 매매 분(9:00 ~ 15:19). 15:30 종가 단일가 · 15:35 시간외는 뺀다."""
    return hm <= 1519


def _ema(x, a):
    """x[0]에서 시작하는 지수 평균(가중 a). 길이 ≤ 600에서 반복문과 같다(1e-9 안)."""
    n = len(x)
    if n == 0:
        return x.copy()
    q = 1.0 - a
    out = np.empty(n)
    # 길게 쌓이면 수치가 커지므로 200개씩 끊어 이어 붙인다
    s = x[0]
    i = 0
    while i < n:
        j = min(n, i + 200)
        seg = x[i:j]
        k = np.arange(j - i)
        pw = q ** k                                  # q^0 .. q^(len-1)
        # y_t = q^(t+1) s_prev + a Σ_{u≤t} q^(t-u) seg_u   (i == 0일 때는 y_0 = x0)
        if i == 0:
            acc = np.cumsum(seg[1:] / pw[1:]) if j - i > 1 else np.array([])
            y = np.empty(j - i)
            y[0] = s
            if j - i > 1:
                y[1:] = pw[1:] * (s + a * acc)
        else:
            acc = np.cumsum(seg / pw)
            y = q * pw * s + a * pw * acc
        out[i:j] = y
        s = y[-1]
        i = j
    return out


def _rsi(c, n):
    ch = np.diff(c, prepend=c[0])
    g, l = np.maximum(ch, 0), np.maximum(-ch, 0)
    ag, al = _ema(g, 1.0 / n), _ema(l, 1.0 / n)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(al <= 1e-12, np.where(ag <= 1e-12, 50.0, 100.0), 100 - 100 / (1 + ag / np.maximum(al, 1e-12)))
    return r


def _roll(x, w, fn):
    pad = np.concatenate([np.full(w - 1, x[0]), x])
    v = np.lib.stride_tricks.sliding_window_view(pad, w)
    return fn(v, axis=1)


def _roll_mean_prev(x, w):
    """직전 w개(지금 것 뺌)의 평균. 모자라면 있는 만큼."""
    cs = np.concatenate([[0.0], np.cumsum(x)])
    i = np.arange(len(x))
    a = np.maximum(0, i - w)
    cnt = i - a
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(cnt > 0, (cs[i] - cs[a]) / np.maximum(cnt, 1), np.nan)


def _runs(c):
    """연속 하락 · 상승 분 수와 그 흐름 동안의 등락(%)."""
    n = len(c)
    nd = np.zeros(n)
    nu = np.zeros(n)
    rr = np.zeros(n)
    st = 0
    for i in range(1, n):
        if c[i] < c[i - 1]:
            nd[i] = nd[i - 1] + 1
            nu[i] = 0
        elif c[i] > c[i - 1]:
            nu[i] = nu[i - 1] + 1
            nd[i] = 0
        else:
            nd[i], nu[i] = nd[i - 1], nu[i - 1]
        k = int(max(nd[i], nu[i]))
        rr[i] = (c[i] / c[max(0, i - k)] - 1) * 100 if k else 0.0
    return nd, nu, rr


def _align(hm_own, aux_day):
    """aux 하루(hhmm, ..., c)를 우리 분에 맞춘다: hhmm ≤ 우리 hhmm인 마지막 aux 종가. 없으면 nan."""
    if aux_day is None:
        return np.full(len(hm_own), np.nan)
    ah, ac = aux_day[0], aux_day[4]
    j = np.searchsorted(ah, hm_own, side="right") - 1
    out = np.where(j >= 0, ac[np.maximum(j, 0)], np.nan)
    return out


def prev_close(day_tuple):
    hm, c = day_tuple[0], day_tuple[4]
    k = np.where(hm <= 1530)[0]
    return float(c[k[-1]]) if len(k) else float(c[-1])


NAMES = (["tod", "rsi3", "rsi5", "rsi9", "rsi14", "rsi28", "rsi14_d3", "ndown", "nup", "runret"] +
         ["ret%d" % k for k in (1, 2, 3, 5, 10, 20, 30, 60)] +
         ["dd_hi", "up_lo", "dd_hi30", "up_lo30", "vs_open", "gap", "vs_vwap", "vs_ema20", "vs_ema60", "bb20", "stoch14", "macdh",
          "rng", "lwick", "uwick", "body", "vola10", "vola30", "sd20", "vr1", "vr5", "dnvol10", "relcum", "dayrng", "daypos", "tickpct",
          "pup2", "gapz", "prev_ret", "prev_intra", "vol5d",
          "iret1", "iret5", "iret15", "ivs_open", "ivs_pc", "irsi14",
          "resid_pc", "resid1", "resid3", "resid10",
          "tw_pc", "tw1", "tw5",
          "x_ret5", "x_ret15", "x_vs_pc"])


def feats_day(code, d, today, past, aux):
    """today: (hm, o, h, l, c, v) — 오늘 앞부분이든 전체든. past: [(날, 하루 tuple)] 앞날들(최근 6일이면 충분).
    aux: {'idx' | 'one' | 'twin' | 'cross': (오늘 aux tuple 또는 None, 앞날 종가 또는 None)}.
    → (n × len(NAMES)) 배열."""
    hm, o, h, l, c, v = today
    n = len(c)
    pd_ = past[-1][1] if past else None
    pc = prev_close(pd_) if pd_ is not None else o[0]
    if pd_ is not None:
        m = cont_mask(pd_[0]) | (pd_[0] == 1530)
        w = [x[m][-WARM:] for x in pd_]
        Hc = np.concatenate([w[4], c])
        Hh = np.concatenate([w[2], h])
        Hl = np.concatenate([w[3], l])
        Hv = np.concatenate([w[5], v])
        Ho = np.concatenate([w[1], o])
    else:
        Hc, Hh, Hl, Hv, Ho = c, h, l, v, o
    P = len(Hc) - n                      # 오늘이 시작하는 자리
    sl = slice(P, None)
    F = {}
    tmin = (hm // 100 - 9) * 60 + hm % 100
    F["tod"] = tmin / 390.0
    for k in (3, 5, 9, 14, 28):
        F["rsi%d" % k] = _rsi(Hc, k)[sl]
    r14 = _rsi(Hc, 14)
    F["rsi14_d3"] = (r14 - np.concatenate([np.full(3, r14[0]), r14[:-3]]))[sl]
    nd, nu, rr = _runs(Hc)
    F["ndown"], F["nup"], F["runret"] = nd[sl], nu[sl], rr[sl]
    lc = np.log(Hc)
    for k in (1, 2, 3, 5, 10, 20, 30, 60):
        F["ret%d" % k] = ((lc - np.concatenate([np.full(k, lc[0]), lc[:-k]])) * 100)[sl]
    chi, clo = np.maximum.accumulate(h), np.minimum.accumulate(l)
    F["dd_hi"] = (c / chi - 1) * 100
    F["up_lo"] = (c / clo - 1) * 100
    F["dd_hi30"] = (Hc / _roll(Hh, 30, np.max) - 1)[sl] * 100
    F["up_lo30"] = (Hc / _roll(Hl, 30, np.min) - 1)[sl] * 100
    F["vs_open"] = (c / o[0] - 1) * 100
    F["gap"] = np.full(n, (o[0] / pc - 1) * 100)
    tp = (h + l + c) / 3
    cv = np.cumsum(v)
    vw = np.where(cv > 0, np.cumsum(tp * v) / np.maximum(cv, 1e-9), c)
    F["vs_vwap"] = (c / vw - 1) * 100
    F["vs_ema20"] = (Hc / _ema(Hc, 2 / 21.0) - 1)[sl] * 100
    F["vs_ema60"] = (Hc / _ema(Hc, 2 / 61.0) - 1)[sl] * 100
    ma = _roll(Hc, 20, np.mean)
    sd = _roll(Hc, 20, np.std)
    F["bb20"] = ((Hc - ma) / np.maximum(2 * sd, 1e-9))[sl]
    lo14, hi14 = _roll(Hl, 14, np.min), _roll(Hh, 14, np.max)
    F["stoch14"] = ((Hc - lo14) / np.maximum(hi14 - lo14, 1e-9))[sl]
    e12, e26 = _ema(Hc, 2 / 13.0), _ema(Hc, 2 / 27.0)
    md = e12 - e26
    F["macdh"] = ((md - _ema(md, 2 / 10.0)) / Hc)[sl] * 100
    t = tick(c[0])
    F["rng"] = (h - l) / c * 100
    F["lwick"] = (np.minimum(o, c) - l) / (h - l + t)
    F["uwick"] = (h - np.maximum(o, c)) / (h - l + t)
    F["body"] = (c - o) / c * 100
    Hr = (Hh - Hl) / Hc * 100
    F["vola10"] = _roll(Hr, 10, np.mean)[sl]
    F["vola30"] = _roll(Hr, 30, np.mean)[sl]
    r1 = np.diff(lc, prepend=lc[0]) * 100
    F["sd20"] = _roll(r1, 20, np.std)[sl]
    with np.errstate(divide="ignore", invalid="ignore"):
        F["vr1"] = (Hv / _roll_mean_prev(Hv, 20))[sl]
        s5 = _roll(Hv, 5, np.sum)
        F["vr5"] = (s5 / (5 * _roll_mean_prev(Hv, 30)))[sl]
        dv = Hv * (Hc < Ho)
        F["dnvol10"] = (_roll(dv, 10, np.sum) / np.maximum(_roll(Hv, 10, np.sum), 1))[sl]
    # 앞 5일의 같은 분 번호까지 쌓인 거래량 대비
    prof = []
    for _, x in past[-5:]:
        mm = cont_mask(x[0])
        prof.append(np.cumsum(x[5][mm]))
    if prof:
        L = max(len(p) for p in prof)
        A = np.full((len(prof), L), np.nan)
        for i, p in enumerate(prof):
            A[i, :len(p)] = p
        ref = np.nanmean(A, axis=0)
        idx = np.minimum(np.arange(n), L - 1)
        F["relcum"] = cv / np.maximum(ref[idx], 1)
    else:
        F["relcum"] = np.full(n, np.nan)
    F["dayrng"] = (chi - clo) / o[0] * 100
    F["daypos"] = (c - clo) / np.maximum(chi - clo, t)
    F["tickpct"] = t / c * 100
    P_ = pup(code).get(d) or {}
    F["pup2"] = np.full(n, P_.get("pup2", np.nan) if P_.get("pup2") is not None else np.nan)
    F["gapz"] = np.full(n, P_["gap"] / P_["vol5"] if P_.get("vol5") else np.nan)
    if len(past) >= 2:
        ppc = prev_close(past[-2][1])
        F["prev_ret"] = np.full(n, (pc / ppc - 1) * 100)
    else:
        F["prev_ret"] = np.full(n, np.nan)
    F["prev_intra"] = np.full(n, (pc / pd_[1][0] - 1) * 100 if pd_ is not None else np.nan)
    if past:
        F["vol5d"] = np.full(n, np.mean([(x[2][cont_mask(x[0])].max() - x[3][cont_mask(x[0])].min()) / x[1][0] * 100 for _, x in past[-5:]]))
    else:
        F["vol5d"] = np.full(n, np.nan)

    def aux_ret(key, k):
        a, apc = aux.get(key, (None, None))
        s = _align(hm, a)
        if a is None:
            return s
        s0 = np.concatenate([np.full(k, apc if apc else s[0]), s])[:n] if k else s
        return np.log(s / s0) * 100

    def aux_pc(key):
        a, apc = aux.get(key, (None, None))
        s = _align(hm, a)
        if a is None or not apc:
            return np.full(n, np.nan)
        return (s / apc - 1) * 100

    F["iret1"], F["iret5"], F["iret15"] = aux_ret("idx", 1), aux_ret("idx", 5), aux_ret("idx", 15)
    ia, _ = aux.get("idx", (None, None))
    if ia is not None:
        si = _align(hm, ia)
        F["ivs_open"] = (si / ia[1][0] - 1) * 100
        ok = ~np.isnan(si)
        rr_ = np.full(n, np.nan)
        if ok.any():
            k0 = np.argmax(ok)
            rr_[k0:] = _rsi(np.where(np.isnan(si[k0:]), si[k0], si[k0:]), 14)
        F["irsi14"] = rr_
    else:
        F["ivs_open"] = F["irsi14"] = np.full(n, np.nan)
    F["ivs_pc"] = aux_pc("idx")
    own_pc = (c / pc - 1) * 100
    F["resid_pc"] = own_pc - 2 * aux_pc("one")
    for k in (1, 3, 10):
        F["resid%d" % k] = F["ret%d" % k] - 2 * aux_ret("one", k) if k <= 10 else None
    F["tw_pc"] = own_pc - aux_pc("twin")
    F["tw1"] = F["ret1"] - aux_ret("twin", 1)
    F["tw5"] = F["ret5"] - aux_ret("twin", 5)
    F["x_ret5"], F["x_ret15"], F["x_vs_pc"] = aux_ret("cross", 5), aux_ret("cross", 15), aux_pc("cross")
    X = np.column_stack([np.asarray(F[k], dtype=float) for k in NAMES])
    X[~np.isfinite(X)] = np.nan
    return X


def aux_for(code, d, past_days_by_name=None, hm_cut=None):
    """그날의 aux 묶음. hm_cut이 있으면 그 hhmm까지만 남긴다(전략에서 그 분까지만)."""
    out = {}
    for key in ("idx", "one", "twin", "cross"):
        nm = AUX[code][key]
        if nm is None:
            out[key] = (None, None)
            continue
        S = series(nm)
        ds = sorted(S)
        a = S.get(d)
        if a is not None and hm_cut is not None:
            k = np.searchsorted(a[0], hm_cut, side="right")
            a = tuple(x[:k] for x in a) if k > 0 else None
        j = np.searchsorted(ds, d) - 1
        apc = prev_close(S[ds[j]]) if j >= 0 else None
        out[key] = (a, apc)
    return out


# ---- 정답(살 때마다의 결과) ----
def exit_bar(hm):
    """장 끝 정리 분(15:19 또는 그 앞 마지막 연속 매매 분)."""
    k = np.where(cont_mask(hm))[0]
    return int(k[-1])


def entry_mask(hm, last_hm=1510):
    m = np.arange(len(hm))
    return (m >= 1) & (hm <= last_hm) & (m < exit_bar(hm))


def outcome(today, m0, tp_pct, H, stop_pct):
    """m0 분 종가 + 1칸에 사서: 지정가 tp(%)(없으면 None) · H분 뒤 시장가 · 손절(%) · 15:19 정리 → (손익 % , 판 분, 까닭)."""
    hm, o, h, l, c, v = today
    t = tick(c[0])
    b = c[m0] + t
    lim = None
    if tp_pct is not None:
        lim = b + math.ceil(tp_pct / 100 * b / t - 1e-9) * t
    xb = exit_bar(hm)
    for j in range(m0 + 1, len(c)):
        if lim is not None and h[j] >= lim + t:
            s, why = lim, 0
        elif j - m0 >= H or j >= xb:
            s, why = c[j] - t, 1
        elif stop_pct is not None and c[j] <= b * (1 - stop_pct / 100):
            s, why = c[j] - t, 2
        else:
            continue
        return (s - b - (b + s) * FEE) / b * 100, j, why
    s = c[-1] - t
    return (s - b - (b + s) * FEE) / b * 100, len(c) - 1, 1


def outcomes_day(today, cfgs, mask):
    """mask인 분마다 cfgs [(tp, H, stop)] 각각의 결과 → (R (k × J), E (k × J))."""
    hm, o, h, l, c, v = today
    t = tick(c[0])
    idx = np.where(mask)[0]
    n = len(c)
    xb = exit_bar(hm)
    R = np.zeros((len(idx), len(cfgs)))
    E = np.zeros((len(idx), len(cfgs)), dtype=np.int16)
    b = c[idx] + t
    for jj, (tp, H, stop) in enumerate(cfgs):
        lim = b + np.ceil(tp / 100 * b / t - 1e-9) * t if tp is not None else np.full(len(idx), np.inf)
        done = np.zeros(len(idx), dtype=bool)
        s = np.zeros(len(idx))
        e = np.zeros(len(idx), dtype=int)
        Hm = min(H, n)
        for k in range(1, n):
            j = idx + k
            live = ~done & (j < n)
            if not live.any():
                break
            jj_ = np.minimum(j, n - 1)
            hit = live & (h[jj_] >= lim + t)
            s[hit], e[hit] = lim[hit], jj_[hit]
            done |= hit
            live &= ~hit
            tx = live & ((k >= Hm) | (jj_ >= xb))
            if stop is not None:
                tx |= live & (c[jj_] <= b * (1 - stop / 100))
            s[tx], e[tx] = c[jj_][tx] - t, jj_[tx]
            done |= tx
        rest = ~done
        s[rest], e[rest] = c[-1] - t, n - 1
        R[:, jj] = (s - b - (b + s) * FEE) / b * 100
        E[:, jj] = e
    return idx, R, E
