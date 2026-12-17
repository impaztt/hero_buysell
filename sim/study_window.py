"""어느 기간(기본 2026-11-02 ~ 12-16)에 가장 잘 맞는 구조를 찾는다 — 방식 하나 + 그 방식이 사는 시각까지 아는 조건 0 ~ 2개 (§4-16).

  python -m sim.study_window table                 # 날짜별 표를 만든다: 1분봉이 있는 약 256일 × (특징 54가지, 방식 174가지) → collect/data/daytab.json
  PYTHONPATH=. uv run --with numpy python sim/study_window.py fit      # 표에서 구조를 찾는다(맞춘 기간 / 그 앞 기간을 나란히)
  PYTHONPATH=. uv run --with numpy python sim/study_window.py show "B 시가→종가, 손절 0.75×폭" "B_pup2 ≥ 0.434" "gap_diff ≥ -0.132"

  방식은 모두 그날 안에 끝난다(장 끝 정리). 손익은 넣은 돈 대비 %, 수수료 왕복 0.03%, 장중 시장가는 한 칸 불리하게(시가·종가 동시호가는 그대로).
  A = KODEX 레버리지(122630), B = KODEX 코스닥150레버리지(233740). 틱띠기 방식은 실제 틱이 있는 날은 실제 틱(줄 서기 체결), 없는 날은 1분봉 가상 틱이다.
  특징: _gap 밤사이 간격, _pd 전날 낮 등락, _d20 20일 등락, _ma20·_ma60 평균 대비, _vol5 직전 5일 평균 하루 폭, _cloc 전날 종가의 위치, _pup·_pup2 오를 확률,
        _rT·_vwT·_rngT 장 시작 T분의 등락·평균가 대비·폭(그 시각 뒤에 사는 방식에만 쓴다), nq·sox·spx·vix·fx 전날 밤 미국, gap_diff = B_gap − A_gap.

  ※ 여기서 나오는 것은 그 기간에 '맞춘' 결과다. 맞춘 기간의 합이 아니라 그 앞 기간과 다른 해, 그리고 장부(sim.ledger)의 새 날로 판단한다.
  ※ 일봉과 전날 밤 미국 값은 네이버 공개 시세에서 받는다(table을 돌릴 때 인터넷이 필요하다).
"""
import bisect, datetime, json, math, re, sys, urllib.request

from sim import lab as L, rules as R, rsi_split as S, synth

TICK = 5
Q = 100000                                       # 줄 서기 체결에서 내 앞에 서 있는 주식 수(코스닥150레버리지)
OUT = "collect/data/daytab.json"


def virtual_day(tv, k=1.0, seed=0):
    """tv: [(시작 초, 시, 고, 저, 종, 거래량)] → rules.prepare_q() 형식. 1분봉 안의 걸음을 60초에 고르게 편 가상 틱(어림 계산용)."""
    rows, prev_c = [], None
    for j, (s, o, h, l, c, v) in enumerate(tv):
        seg = synth.day_path([(0, o, h, l, c)], TICK, k, seed * 100003 + j)
        if prev_c is not None and seg[0] != prev_c:            # 분봉 사이 간격은 곧게 잇는다
            d = 1 if seg[0] > prev_c else -1
            seg = list(range(prev_c + d, seg[0], d)) + seg
        n = len(seg)
        q = max(1, int(v / n))
        for i, x in enumerate(seg):
            t = s + min(59, int(60 * i / n))
            rows.append((t // 3600 * 10000 + t % 3600 // 60 * 100 + t % 60, x * TICK, q))
        prev_c = seg[-1]
    return R.prepare_q(rows)


def build(data="collect/data", end="20261217", start="20261101", out=OUT):
    """날짜별 표를 만든다. end: 그 날 앞까지, start: 맞추는 기간의 첫날(요약을 찍을 때만 쓴다)."""
    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=40) as r: return json.loads(r.read().decode())
    def series(path):
        d = get("https://api.stock.naver.com/chart/%s/day?startDateTime=200001010000&endDateTime=209912312359" % path)
        out = {x["localDate"]: (float(x["openPrice"]), float(x["highPrice"]), float(x["lowPrice"]), float(x["closePrice"]), float(x.get("accumulatedTradingVolume") or 0)) for x in d if x.get("openPrice") and x.get("closePrice") and x["localDate"] < end}
        return out, sorted(out)
    def fx():
        out = {}
        for page in range(1, 80):
            d = get("https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices?page=%d&pageSize=60" % page)
            if not d: break
            for x in d: out[x["localTradedAt"][:10].replace("-", "")] = float(x["closePrice"].replace(",", ""))
            if len(d) < 60: break
        return out, sorted(out)
    DLY = {k: series(p) for k, p in (("B", "domestic/item/233740"), ("A", "domestic/item/122630"), ("nq", "foreign/index/.IXIC"), ("sox", "foreign/index/.SOX"), ("spx", "foreign/index/.INX"), ("vix", "foreign/index/.VIX"), ("kq", "domestic/index/KOSDAQ"), ("ks", "domestic/index/KOSPI"))}
    FX, FXK = fx()
    def bef(name, d, k=0):
        Sx, keys = DLY[name]; j = bisect.bisect_left(keys, d) - 1 - k
        return Sx[keys[j]] if j >= 0 else None
    lg = lambda a, b: math.log(a / b) * 100
    TV = {"B": L.load_bars_tv(data + "/kiwoom_min_233740.csv"), "A": L.load_bars_tv(data + "/kiwoom_min_122630.csv")}
    PUP = {"B": json.load(open(data + "/pup_233740.json")), "A": json.load(open(data + "/pup_122630.json"))}
    days = [d for d in TV["B"] if d < end and d in TV["A"] and len(TV["B"][d]) >= 300 and len(TV["A"][d]) >= 300 and d in DLY["B"][0] and d in DLY["A"][0]]
    print("날 수", len(days), days[0], days[-1])
    def grid(tv, k):
        """09:00부터 380칸(늦게 여는 날은 그날 첫 봉부터)으로 맞춘 값. k: 1 시 2 고 3 저 4 종 5 량"""
        t0 = tv[0][0]; g = [None] * 380
        for x in tv:
            i = (x[0] - t0) // 60
            if 0 <= i < 380: g[i] = x[k]
        last = tv[0][1]
        for i in range(380):
            if g[i] is None: g[i] = last if k != 5 else 0
            elif k != 5: last = g[i]
        return g
    F, M = {}, {}                                    # 특징, 방식별 손익
    def put(dic, name, i, v): dic.setdefault(name, [None] * len(days))[i] = v
    for i, d in enumerate(days):
        for key in ("B", "A"):
            Sx, keys = DLY[key]; j = keys.index(d); o, h, l, c, v = Sx[d]; pc = Sx[keys[j - 1]]
            cl = [Sx[keys[k]][3] for k in range(j - 120, j)]
            put(F, key + "_gap", i, lg(o, pc[3])); put(F, key + "_pd", i, lg(pc[3], pc[0])); put(F, key + "_d20", i, lg(cl[-1], cl[-21]))
            put(F, key + "_ma20", i, (cl[-1] / (sum(cl[-20:]) / 20) - 1) * 100); put(F, key + "_ma60", i, (cl[-1] / (sum(cl[-60:]) / 60) - 1) * 100)
            put(F, key + "_vol5", i, sum((Sx[keys[k]][1] - Sx[keys[k]][2]) / Sx[keys[k]][0] for k in range(j - 5, j)) / 5 * 100)
            put(F, key + "_cloc", i, (pc[3] - pc[2]) / (pc[1] - pc[2]) if pc[1] > pc[2] else 0.5)
            put(F, key + "_pup", i, (PUP[key].get(d) or {}).get("pup") or 0.5); put(F, key + "_pup2", i, (PUP[key].get(d) or {}).get("pup2") or 0.5)
            # 방식: 일봉으로 되는 것(시가·종가 동시호가)
            tv = TV[key][d]; O = grid(tv, 1); Hh = grid(tv, 2); Lo = grid(tv, 3); C = grid(tv, 4); V = grid(tv, 5)
            o0 = O[0]; tick = TICK / o0 * 100; n = 380
            put(M, key + " 시가→종가", i, lg(c, o) - 0.03)
            vol5 = F[key + "_vol5"][i]
            put(M, key + " 시가→종가(돈을 출렁임에 맞춤)", i, (lg(c, o) - 0.03) * min(1.0, 3 / vol5))
            for k_ in (0.5, 0.75, 1.0):
                put(M, key + " 시가→종가, 손절 %.2f×폭" % k_, i, (-k_ * vol5 - 0.03 - tick) if (l / o - 1) * 100 <= -k_ * vol5 else lg(c, o) - 0.03)
            # 시간대만 들기(장중 진입·청산은 한 칸씩 불리하게)
            def win(a, b_):   # a분의 시가에 사서 b_분(끝이면 종가 동시호가)에 판다
                buy = o if a == 0 else O[a] + TICK; sell = c if b_ >= n else C[b_ - 1] - TICK
                return lg(sell, buy) - 0.03
            for a, b_, nm in ((0, 30, "09:00→09:30"), (0, 60, "09:00→10:00"), (0, 150, "09:00→11:30"), (5, n, "09:05→종가"), (10, n, "09:10→종가"), (30, n, "09:30→종가"), (60, n, "10:00→종가"), (150, n, "11:30→종가"),
                              (210, n, "12:30→종가"), (270, n, "13:30→종가"), (330, n, "14:30→종가"), (30, 150, "09:30→11:30"), (60, 240, "10:00→13:00"), (210, 330, "12:30→14:30")):
                put(M, key + " " + nm, i, win(a, b_))
            # 장 초반 방향을 보고(특징으로도 쓴다)
            cv = cpv = 0.0; vw = []
            for k in range(n):
                cv += V[k]; cpv += V[k] * (Hh[k] + Lo[k] + C[k]) / 3; vw.append(cpv / cv if cv else C[k])
            for T in (5, 10, 30, 60):
                put(F, key + "_r%d" % T, i, lg(C[T - 1], o0)); put(F, key + "_vw%d" % T, i, (C[T - 1] / vw[T - 1] - 1) * 100)
                put(F, key + "_rng%d" % T, i, (max(Hh[:T]) - min(Lo[:T])) / o0 * 100)
            # 평균가 위에 있는 동안만 들기: T분에 사서 평균가 아래(-x%)로 내려가면 판다
            # 평균가 따라가기: T분에 사서, 1분봉 종가가 그날 평균가보다 x% 아래로 내려가면 다음 1분봉 시가에 판다(한 칸 불리하게)
            for T in (1, 5, 10, 15, 20, 30, 45, 60, 90):
                for x in (0.0, 0.15, 0.3, 0.5, 1.0):
                    buy = O[T] + TICK; out_ = None
                    for k in range(T, n - 1):
                        if C[k] < vw[k] * (1 - x / 100): out_ = O[k + 1] - TICK; break
                    put(M, key + " 평균가 따라가기 %d분·%.2f%%" % (T, x), i, lg(out_ if out_ else c, buy) - 0.03)
                # 그 시각에 평균가 위에 있을 때만 사는 것
                if C[T - 1] >= vw[T - 1]:
                    buy = O[T] + TICK; out_ = None
                    for k in range(T, n - 1):
                        if C[k] < vw[k] * (1 - 0.3 / 100): out_ = O[k + 1] - TICK; break
                    put(M, key + " 평균가 위일 때만 따라가기 %d분·0.30%%" % T, i, lg(out_ if out_ else c, buy) - 0.03)
                else:
                    put(M, key + " 평균가 위일 때만 따라가기 %d분·0.30%%" % T, i, 0.0)
            # 눌림: 시가보다 x% 내려오면 사서 종가까지 / 시가로 돌아오면 팖
            for x in (1.0, 2.0, 3.0):
                lvl = o0 * (1 - x / 100); k0 = next((k for k in range(n) if Lo[k] <= lvl), None)
                put(M, key + " 시가 −%g%%에 닿으면 사서 종가" % x, i, 0.0 if k0 is None else lg(c, lvl) - 0.03)
                if k0 is not None:
                    back = next((k for k in range(k0 + 1, n) if Hh[k] >= o0), None)
                    put(M, key + " 시가 −%g%%에 사서 시가로 돌아오면 팖" % x, i, lg(o0 if back is not None else c, lvl) - 0.03)
                else: put(M, key + " 시가 −%g%%에 사서 시가로 돌아오면 팖" % x, i, 0.0)
            # 돌파: 시가보다 x% 오르면 따라 사서 종가까지
            for x in (1.0, 2.0, 3.0):
                lvl = o0 * (1 + x / 100); k0 = next((k for k in range(n) if Hh[k] >= lvl), None)
                put(M, key + " 시가 +%g%%를 넘으면 사서 종가" % x, i, 0.0 if k0 is None else lg(c, lvl + TICK) - 0.03)
        for nm in ("nq", "sox", "spx"):
            a, b_ = bef(nm, d), bef(nm, d, 1); put(F, nm + "_ret", i, lg(a[3], b_[3])); put(F, nm + "_day", i, lg(a[3], a[0]))
        a, b_ = bef("vix", d), bef("vix", d, 1); put(F, "vix", i, a[3]); put(F, "vix_chg", i, lg(a[3], b_[3]))
        j = bisect.bisect_left(FXK, d) - 1; put(F, "fx_chg", i, lg(FX[FXK[j]], FX[FXK[j - 1]]))
        put(F, "dow", i, datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])).weekday())
        put(F, "gap_diff", i, F["B_gap"][i] - F["A_gap"][i]); put(F, "B_gap_minus_nq", i, F["B_gap"][i] - 2 * F["nq_ret"][i])
    pup = PUP["B"]
    b = R.Book(data, code="233740", before=end, extra=pup)
    def ex(w, d): return {"name": w, "when": w, "do": d}
    SETS = {"B 틱띠기(신호 2·익절 3·10주)": {"base": {"up": 2, "g": 3, "lots": 10}, "exceptions": []},
            "B 틱띠기 + 평균가 아래면 중단": {"base": {"up": 2, "g": 3, "lots": 10}, "exceptions": [ex("vwap < 0", {"stop_day": True})]},
            "B 틱띠기 + 시가보다 1% 위면 익절 30칸 + 평균가 중단": {"base": {"up": 2, "g": 3, "lots": 10}, "exceptions": [ex("vwap < 0", {"stop_day": True}), ex("day_ret >= 1", {"g": 30})]},
            "B 틱띠기 + RSI 물타기 탈출(k6)": json.load(open("rules/k6.json", encoding="utf-8")),
            "B 틱띠기 익절 8칸": {"base": {"up": 1, "g": 8, "lots": 10}, "exceptions": []},
            "B 틱띠기 + 하루 +0.3%면 그만(k2)": json.load(open("rules/k2.json", encoding="utf-8"))}
    for name, spec in SETS.items():
        r = R.compile_rules(spec); col = []
        for d in days:
            tv = b.tv_all[d]; fs = R.minute_features(tv, R.daily_context(b.tv_all, d))
            if d in b.names:
                i = b.names.index(d); col.append(round(R.run_day(b.days[i], b.tv[i], b.feats[i], r, queue=Q)["pct"], 4))
            else:
                col.append(round(R.run_day(virtual_day(tv, 4.0), tv, fs, r, queue=Q)["pct"], 4))
        M[name] = col; w = [i for i, d in enumerate(days) if d >= start]
        print("%-44s 맞추는 기간 %+7.1f%% | 그 앞 %+7.1f%%" % (name, sum(col[i] for i in w), sum(col[i] for i in range(len(days)) if i not in w)), flush=True)
    for code, key in (("122630", "A"), ("233740", "B")):
        for label, kw in (("RSI 분할매매(30부터)", dict(tiers=((30, 1), (25, 2), (20, 3), (15, 4)), sell="mix")), ("RSI 분할매매(20부터)", dict(tiers=((20, 1), (15, 2), (10, 4)), sell="mix"))):
            rs = dict(S.run_all(code, end, **kw)); col = [round(rs[d]["pct"], 4) if d in rs else 0.0 for d in days]
            M[key + " " + label] = col; w = [i for i, d in enumerate(days) if d >= start]
            print("%-44s 맞추는 기간 %+7.1f%% | 그 앞 %+7.1f%%" % (key + " " + label, sum(col[i] for i in w), sum(col[i] for i in range(len(days)) if i not in w)))
    json.dump({"days": days, "F": F, "M": M}, open(out, "w"), ensure_ascii=False)
    print("날 %d (%s ~ %s), 특징 %d가지, 방식 %d가지 → %s" % (len(days), days[0], days[-1], len(F), len(M), out))


def _load(path, start):
    import numpy as np
    T = json.load(open(path, encoding="utf-8"))
    days = T["days"]
    W = np.array([d >= start for d in days])
    M = {m: np.array([v if v is not None else 0.0 for v in col], float) for m, col in T["M"].items()}
    F = {f: np.array([v if v is not None else 0.0 for v in col], float) for f, col in T["F"].items()}
    return np, days, W, M, F


def t_dec(mode):
    """그 방식이 사기로 정하는 시각(장 시작 뒤 분). 그 시각까지 나온 특징만 조건으로 쓴다."""
    k = re.search(r"따라가기 (\d+)분", mode)
    if k:
        return int(k.group(1))
    k = re.search(r" (\d\d):(\d\d)→", mode)
    return (int(k.group(1)) - 9) * 60 + int(k.group(2)) if k else 0


def t_avail(feat):
    k = re.search(r"^[AB]_(?:r|vw|rng)(\d+)$", feat)
    return int(k.group(1)) if k else 0


def _stat(mask, p, W):
    w, o = mask & W, mask & ~W
    return {"w": float(p[w].sum()), "nw": int(w.sum()), "ww": int((p[w] > 0).sum()), "wl": int((p[w] < 0).sum()), "worst": float(p[w].min()) if w.sum() else 0.0,
            "o": float(p[o].sum()), "no": int(o.sum()), "ow": int((p[o] > 0).sum())}


def fit(path=OUT, start="20261101", min_days=8, out=None):
    """방식 × 조건 0 ~ 2개를 모두 돌려 맞추는 기간(start부터)의 합이 큰 순으로 보여 준다. 그 앞 기간의 값도 같이."""
    np, days, W, M, F = _load(path, start)
    N = len(days)
    modes, feats = list(M), list(F)
    conds = []                                       # (이름, 쓸 수 있는 시각, 마스크)
    for f in feats:
        for q in sorted(set(np.round(np.quantile(F[f], [.1, .2, .3, .4, .5, .6, .7, .8, .9]), 3))):
            conds.append(("%s ≥ %g" % (f, q), t_avail(f), F[f] >= q))
            conds.append(("%s ≤ %g" % (f, q), t_avail(f), F[f] <= q))
    CM = np.array([c[2] for c in conds])
    CT = np.array([c[1] for c in conds])
    print("날 %d (맞추는 기간 %d, 그 앞 %d), 방식 %d, 조건 %d" % (N, W.sum(), (~W).sum(), len(modes), len(conds)))
    ceiling = np.array([M[m] for m in modes])[:, W].max(axis=0).sum()
    print("그날그날 가장 좋았던 방식을 미리 알았다면(불가능한 상한): 맞추는 기간 합 %+.0f%%" % ceiling)
    rows = []
    for m in modes:
        p, td = M[m], t_dec(m)
        rows.append((m, (), _stat(p != 0, p, W)))
        ok = np.where(CT <= td)[0]
        cm = CM[ok]
        sw = (cm[:, W] * p[W]).sum(axis=1)
        nw = (cm[:, W] & (p[W] != 0)).sum(axis=1)
        for k in np.argsort(-sw)[:40]:
            if nw[k] >= min_days:
                rows.append((m, (conds[ok[k]][0],), _stat(cm[k] & (p != 0), p, W)))
        for a in [k for k in np.argsort(-sw)[:80] if nw[k] >= min_days]:          # 조건 두 개
            both = cm & cm[a]
            sw2 = (both[:, W] * p[W]).sum(axis=1)
            nw2 = (both[:, W] & (p[W] != 0)).sum(axis=1)
            for k in np.argsort(-sw2)[:6]:
                if nw2[k] >= min_days and k != a and conds[ok[k]][0].split(" ")[0] != conds[ok[a]][0].split(" ")[0]:
                    rows.append((m, tuple(sorted((conds[ok[a]][0], conds[ok[k]][0]))), _stat(both[k] & (p != 0), p, W)))
    seen, uniq = set(), []
    for r in rows:
        if (r[0], r[1]) not in seen:
            seen.add((r[0], r[1]))
            uniq.append(r)
    rows = uniq

    def show_(title, sel, n=14):
        print("\n" + title)
        print("  맞추는 기간 합 (거래일, 이익/손실, 최악) | 그 앞 합 (거래일, 이익) | 방식 · 조건")
        for m, c, s in sel[:n]:
            print("  %+6.1f%% (%2d일, %2d/%2d, %+6.1f%%) | %+7.1f%% (%3d일, %3d) | %s%s" % (
                s["w"], s["nw"], s["ww"], s["wl"], s["worst"], s["o"], s["no"], s["ow"], m, (" · " + " · ".join(c)) if c else ""))
    by = lambda k: sorted([r for r in rows if len(r[1]) == k], key=lambda r: -r[2]["w"])
    show_("조건 없이(매일)", by(0))
    show_("조건 하나", by(1))
    show_("조건 둘", by(2))
    good = sorted([r for r in rows if r[2]["o"] > 0 and r[2]["no"] >= 30 and r[2]["nw"] >= min_days], key=lambda r: -r[2]["w"])
    show_("그 앞 기간에도 플러스인 것만(조건 0 ~ 2개), 맞추는 기간 합 순", good, 24)
    if out:
        json.dump({"rows": [{"mode": m, "conds": list(c), **s} for m, c, s in sorted(rows, key=lambda r: -r[2]["w"])[:400]],
                   "good": [{"mode": m, "conds": list(c), **s} for m, c, s in good[:200]], "ceiling": float(ceiling)}, open(out, "w"), ensure_ascii=False)
    return rows


def show(mode, conds, path=OUT, start="20261101"):
    """구조 하나(방식 + 조건들)를 날짜별로 찍는다."""
    np, days, W, M, F = _load(path, start)
    m = np.ones(len(days), bool)
    for c in conds:
        f, op, v = re.match(r"(\S+) (≥|≤|>=|<=) (\S+)", c).groups()
        m &= F[f] >= float(v) if op in ("≥", ">=") else F[f] <= float(v)
    p = np.where(m, M[mode], 0.0)
    ret = M[mode[0] + " 시가→종가"]
    print("%s%s" % (mode, " · " + " · ".join(conds) if conds else ""))
    cum = 0.0
    for i, d in enumerate(days):
        if W[i]:
            cum += p[i]
            print("  %s  그날 %+6.2f%% | %s | 쌓인 %+7.2f%%" % (d, ret[i], "%+6.2f%%" % p[i] if m[i] and p[i] != 0 else "  쉼   ", cum))
    s = _stat(m & (p != 0), p, W)
    print("  맞추는 기간 %+.1f%% (%d일 거래, 이익 %d · 손실 %d, 최악 %+.1f%%) | 그 앞 %+.1f%% (%d일 거래, 이익 %d일)" % (
        s["w"], s["nw"], s["ww"], s["wl"], s["worst"], s["o"], s["no"], s["ow"]))
    months = sorted(set(d[:6] for d in days))
    print("  달별: " + "  ".join("%s %+.0f%%" % (mo[2:], sum(p[i] for i, d in enumerate(days) if d.startswith(mo))) for mo in months))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "table":
        build()
    elif a and a[0] == "show":
        show(a[1], a[2:])
    else:
        fit()
