"""k3(떨어지는 칼 가려내기) 공용: 1분봉 한 분이 끝났을 때 알 수 있는 값만으로 만든 특징, 과거 날의 '정답지' 사건표.

모든 값은 그 분(m)까지의 오늘 1분봉, 같은 시각까지의 지수(코스피 001 · 코스닥 101) · 다른 레버리지 1분봉,
그날 시가 뒤의 pup(오를 가능성), 그날보다 앞선 날짜의 미국 · VIX · 환율 일봉, 앞날까지의 이 종목 1분봉만 쓴다.
환경 변수 SAPAL_MIN_LOCK=YYYYMMDD가 있으면 그 뒤의 줄은 읽지 않는다(파일을 끝까지 읽지 않고 버린다).
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "collect", "data")
FEE = 0.00015
_C = {}


def lock():
    return os.environ.get("SAPAL_MIN_LOCK") or "99999999"


def tick(p):
    return 5 if p >= 2000 else 1


def _read_min(path):
    L = lock()
    D = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if d > L:
                continue
            D.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    return D


def mins(code):
    k = ("min", code, lock())
    if k not in _C:
        D = _read_min(os.path.join(DATA, "kiwoom_min_%s.csv" % code))
        _C[k] = {d: b for d, b in D.items() if len(b) > 300}
    return _C[k]


def idx(code):
    """지수 1분봉 {날: {hhmm: (o, h, l, c, v)}}."""
    k = ("idx", code, lock())
    if k not in _C:
        D = _read_min(os.path.join(DATA, "kiwoom_idxmin_%s.csv" % code))
        _C[k] = {d: {b[0]: b[1:] for b in bs} for d, bs in D.items()}
    return _C[k]


def _daily(name):
    k = ("daily", name)
    if k not in _C:
        rows = []
        p = os.path.join(DATA, "long", name + ".csv")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    try:
                        rows.append((r["date"], float(r["c"])))
                    except (ValueError, KeyError):
                        pass
        rows.sort()
        _C[k] = rows
    return _C[k]


def _before(rows, d, n=2):
    """날짜가 d보다 앞선 마지막 n개 값."""
    lo, hi = 0, len(rows)
    while lo < hi:
        mid = (lo + hi) // 2
        if rows[mid][0] < d:
            lo = mid + 1
        else:
            hi = mid
    return [x[1] for x in rows[max(0, lo - n):lo]]


def pup(code, d):
    k = "122630" if code == "122630" else "233740"
    kk = ("pup", k)
    if kk not in _C:
        p = os.path.join(DATA, "pup_%s.json" % k)
        _C[kk] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _C[kk].get(d) or {}


def day_ext(code, d):
    """그날 장 시작 전(미국 · VIX · 환율은 d보다 앞선 날짜) + 시가 뒤(pup) 값과 앞날들의 이 종목 값."""
    k = ("ext", code, d, lock())
    if k in _C:
        return _C[k]
    e = {}
    for nm in ("NASDAQ", "SOX", "SPX", "USDKRW"):
        v = _before(_daily(nm), d, 2)
        e["us_" + nm] = (v[1] / v[0] - 1) * 100 if len(v) == 2 else 0.0
    v = _before(_daily("VIX"), d, 6)
    e["vix"] = v[-1] if v else 20.0
    e["vix_chg"] = (v[-1] / v[-2] - 1) * 100 if len(v) >= 2 else 0.0
    e["vix_5"] = (v[-1] / v[0] - 1) * 100 if len(v) >= 6 else 0.0
    P = pup(code, d)
    e["pup2"] = P.get("pup2", 0.5) if P.get("pup2") is not None else 0.5
    e["gap"] = P.get("gap", 0.0) or 0.0
    e["gapz"] = e["gap"] / P["vol5"] if P.get("vol5") else 0.0
    e["vol5d"] = P.get("vol5", 0.0) or 0.0
    D = mins(code)
    ds = [x for x in sorted(D) if x < d]
    cl = [D[x][-1][4] for x in ds[-6:]]
    e["prev_ret"] = (cl[-1] / cl[-2] - 1) * 100 if len(cl) >= 2 else 0.0
    e["ret5d"] = (cl[-1] / cl[0] - 1) * 100 if len(cl) >= 6 else 0.0
    if ds:
        b = D[ds[-1]]
        e["prev_intra"] = (b[-1][4] / b[0][1] - 1) * 100
    else:
        e["prev_intra"] = 0.0
    rg = [(max(x[2] for x in D[q]) - min(x[3] for x in D[q])) / D[q][0][1] * 100 for q in ds[-5:]]
    e["vol5own"] = sum(rg) / len(rg) if len(rg) == 5 else (e["vol5d"] or 5.0)   # 이 종목 1분봉으로 센 직전 5일 하루 폭 %
    _C[k] = e
    return e


OTHER = {"122630": "233740", "233740": "122630", "233160": "122630"}
REF = {"122630": "069500", "233740": "229200", "233160": "229200"}      # 같은 지수 1배(× 2로 비교)
TWIN = {"233740": "233160", "233160": "233740"}                          # 같은 지수 2배의 다른 운용사


class _Ser:
    """다른 종목 1분봉을 같은 시각까지 따라가기(없는 분은 앞 값)."""

    def __init__(self, code, d):
        self.by = {x[0]: x for x in (mins(code).get(d) or [])} if code else {}
        self.o0, self.c = None, []

    def add(self, hm):
        x = self.by.get(hm)
        if x is not None:
            if self.o0 is None:
                self.o0 = x[1]
            self.c.append(x[4])
        elif self.c:
            self.c.append(self.c[-1])

    def r(self, k):
        if not self.c:
            return None
        if k == "open":
            return (self.c[-1] / self.o0 - 1) * 100
        return (self.c[-1] / self.c[max(0, len(self.c) - 1 - k)] - 1) * 100


class Track:
    """한 분씩 넣으면 그 분까지의 값으로 특징을 낸다(오늘 것)."""

    def __init__(self, code, d):
        self.code, self.d = code, d
        self.b = []
        self.ix = {"k": idx("101").get(d, {}), "p": idx("001").get(d, {})}
        self.ix0 = {}
        self.ixh = {"k": None, "p": None}
        self.ixl = {"k": None, "p": None}
        self.ixc = {"k": [], "p": []}
        self.ixr = {"k": _Rsi(14), "p": _Rsi(14)}
        od = mins(OTHER[code]).get(d) or []
        self.ot = {x[0]: x for x in od}
        self.o0, self.oc, self.oh = None, [], None
        self.r = {n: _Rsi(n) for n in (5, 9, 14, 21)}
        self.vw = [0.0, 0.0]
        self.maxh = self.minl = None
        self.ext = day_ext(code, d)
        self.rf, self.tw = _Ser(REF[code], d), _Ser(TWIN.get(code), d)

    def add(self, bar):
        hm, o, h, l, c, v = bar
        self.b.append(bar)
        self.rf.add(hm)
        self.tw.add(hm)
        for R in self.r.values():
            R.add(c)
        tp = (h + l + c) / 3
        self.vw[0] += tp * v
        self.vw[1] += v
        self.maxh = h if self.maxh is None else max(self.maxh, h)
        self.minl = l if self.minl is None else min(self.minl, l)
        for k in ("k", "p"):
            x = self.ix[k].get(hm)
            if x is None:
                x = (self.ixc[k][-1],) * 4 + (0,) if self.ixc[k] else None
            if x is None:
                continue
            if k not in self.ix0:
                self.ix0[k] = x[0]
            self.ixh[k] = x[1] if self.ixh[k] is None else max(self.ixh[k], x[1])
            self.ixc[k].append(x[3])
            self.ixr[k].add(x[3])
        x = self.ot.get(hm)
        if x is not None:
            if self.o0 is None:
                self.o0 = x[1]
            self.oh = x[2] if self.oh is None else max(self.oh, x[2])
            self.oc.append(x[4])

    def feats(self):
        b = self.b
        m = len(b) - 1
        hm, o, h, l, c, v = b[-1]
        cs = [x[4] for x in b]
        o0 = b[0][1]

        def ret(k):
            return (c / (cs[m - k] if m >= k else o0) - 1) * 100

        f = {"m": m, "hm": int(hm), "tickp": tick(c) / c * 100, "r_open": (c / o0 - 1) * 100,
             "dd_hi": (c / self.maxh - 1) * 100, "pos": (c - self.minl) / (self.maxh - self.minl) if self.maxh > self.minl else 0.5,
             "vwap": (c / (self.vw[0] / self.vw[1]) - 1) * 100 if self.vw[1] else 0.0}
        for k in (1, 3, 5, 10, 30, 60):
            f["ret%d" % k] = ret(k)
        for n, R in self.r.items():
            f["rsi%d" % n] = R.val
        nd = 0
        j = m - 1
        while j >= 1 and cs[j] < cs[j - 1]:
            nd += 1
            j -= 1
        f["ndown"] = nd                                     # 이 분 앞에서 종가가 몇 분 내리 내렸나
        f["ndown10"] = sum(1 for j in range(max(1, m - 9), m + 1) if cs[j] < cs[j - 1])
        w = b[max(0, m - 29):m + 1]
        hi30 = max(x[2] for x in w)
        f["dd30"] = (c / hi30 - 1) * 100
        f["since_hi30"] = len(w) - 1 - max(i for i, x in enumerate(w) if x[2] == hi30)
        lo_leg = min(x[3] for x in w)
        f["leg"] = (lo_leg / hi30 - 1) * 100                # 30분 고점에서 저점까지
        def mx(a, z):
            s = b[max(0, a):max(0, z)]
            return max(x[2] for x in s) if s else None
        def mn(a, z):
            s = b[max(0, a):max(0, z)]
            return min(x[3] for x in s) if s else None
        H1, H2, H3 = mx(m - 59, m - 39), mx(m - 39, m - 19), mx(m - 19, m + 1)
        L1, L2, L3 = mn(m - 59, m - 39), mn(m - 39, m - 19), mn(m - 19, m + 1)
        f["lh"] = (1 if (H1 and H2 and H2 < H1) else 0) + (1 if (H2 and H3 and H3 < H2) else 0)
        f["ll"] = (1 if (L1 and L2 and L2 < L1) else 0) + (1 if (L2 and L3 and L3 < L2) else 0)
        rg = [(x[2] - x[3]) / x[4] * 100 for x in b[max(0, m - 10):m]]
        f["vola10"] = sum(rg) / len(rg) if rg else 0.0
        rg = [(x[2] - x[3]) / x[4] * 100 for x in b[max(0, m - 30):m]]
        f["vola30"] = sum(rg) / len(rg) if rg else 0.0
        vs = [x[5] for x in b]
        a5 = vs[max(0, m - 4):m + 1]
        a30 = vs[max(0, m - 34):max(0, m - 4)]
        f["vr5"] = (sum(a5) / len(a5)) / (sum(a30) / len(a30)) if a30 and sum(a30) > 0 else 1.0
        a20 = vs[max(0, m - 20):m]
        f["vspike"] = v / (sum(a20) / len(a20)) if a20 and sum(a20) > 0 else 1.0
        for k in (10, 30):
            dv = tv = 0.0
            for j in range(max(1, m - k + 1), m + 1):
                tv += vs[j]
                if cs[j] < cs[j - 1]:
                    dv += vs[j]
            f["dvs%d" % k] = dv / tv if tv else 0.5          # 내린 분의 거래량 몫
        # 지수
        for k in ("k", "p"):
            xc = self.ixc[k]
            if xc and k in self.ix0:
                x = xc[-1]
                f["i%s_open" % k] = (x / self.ix0[k] - 1) * 100
                f["i%s_dd" % k] = (x / self.ixh[k] - 1) * 100
                f["i%s_r10" % k] = (x / xc[max(0, len(xc) - 11)] - 1) * 100
                f["i%s_r30" % k] = (x / xc[max(0, len(xc) - 31)] - 1) * 100
                f["i%s_rsi" % k] = self.ixr[k].val
            else:
                f["i%s_open" % k] = f["i%s_dd" % k] = f["i%s_r10" % k] = f["i%s_r30" % k] = 0.0
                f["i%s_rsi" % k] = 50.0
        if self.oc:
            x = self.oc[-1]
            f["o_open"] = (x / self.o0 - 1) * 100
            f["o_dd"] = (x / self.oh - 1) * 100
            f["o_r10"] = (x / self.oc[max(0, len(self.oc) - 11)] - 1) * 100
            f["o_r30"] = (x / self.oc[max(0, len(self.oc) - 31)] - 1) * 100
        else:
            f["o_open"] = f["o_dd"] = f["o_r10"] = f["o_r30"] = 0.0
        for k in (1, 5, 10, 30, "open"):
            own = f["r_open"] if k == "open" else ret(k)
            x = self.rf.r(k)
            f["rf_%s" % k] = 2 * x if x is not None else 0.0                  # 같은 지수 1배 × 2
            f["rs_%s" % k] = own - f["rf_%s" % k]                             # 이 종목이 지수 2배보다 더 빠졌나(−)
            y = self.tw.r(k)
            f["ts_%s" % k] = own - y if y is not None else 0.0                # 쌍둥이보다 더 빠졌나(−)
        f.update(self.ext)
        return f


class _Rsi:
    def __init__(self, n):
        self.n, self.prev, self.ag, self.al, self.val = n, None, None, None, 50.0

    def add(self, c):
        if self.prev is not None:
            ch = c - self.prev
            g, q = max(ch, 0), max(-ch, 0)
            if self.ag is None:
                self.ag, self.al = g, q
            else:
                self.ag = (self.ag * (self.n - 1) + g) / self.n
                self.al = (self.al * (self.n - 1) + q) / self.n
            self.val = 100.0 if self.al == 0 else 100 - 100 / (1 + self.ag / self.al)
        self.prev = c


def signals(code, d, bars, up_ticks=3, up_pct=0.0, every=False):
    """m_base와 같은 반등 신호(저점에서 up칸 반등한 분, 신호 뒤 저점을 그 분 종가로)와 그 분의 특징.
    every=True면 모든 분의 특징(신호 여부 sig)을 낸다. 오늘 것에는 쓰지 않는다(지난 날의 정답지용)."""
    T = Track(code, d)
    t = tick(bars[0][1])
    low = None
    out = []
    for m, bar in enumerate(bars):
        T.add(bar)
        c, l = bar[4], bar[3]
        low = l if low is None else min(low, l)
        need = max(up_ticks * t, -(-c * up_pct / 100 // t) * t if up_pct > 0 else 0)
        sig = m >= 1 and c - low >= need
        if sig or every:
            f = T.feats()
            f["sig"] = 1 if sig else 0
            out.append(f)
        if sig:
            low = c
    return out


def outcome(bars, m, g_ticks=None, g_pct=None):
    """m분 종가 + 1칸에 사서 +g에 지정가(다음 분부터, 고가 ≥ 매도가 + 1칸이면 팔림), 못 팔면 장 끝 종가 − 1칸.
    → (묶음 하나 손익 %, 팔린 분 또는 None, 그 뒤 가장 낮은 저가 %)."""
    t = tick(bars[0][1])
    B = bars[m][4] + t
    if g_ticks is not None:
        L = B + g_ticks * t
    else:
        L = B + (-(-B * g_pct / 100 // t)) * t
    lo = 0.0
    for j in range(m + 1, len(bars)):
        lo = min(lo, (bars[j][3] / B - 1) * 100)
        if bars[j][2] >= L + t:
            return (L - B - (B + L) * FEE) / B * 100, j, lo
    S = bars[-1][4] - t
    return (S - B - (B + S) * FEE) / B * 100, None, lo
