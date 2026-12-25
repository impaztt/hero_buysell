"""팀 9 · entry(사는 법) 공통 계산. 주문 없음. 있던 파일은 고치지 않고 sim/exit_study.py의 buy_days · min_paths · hour_paths만 불러 쓴다.

산 날 · 넣는 돈(w) · 파는 법(종가 단일가)은 지금 규칙 그대로 두고 '언제 · 어떤 값에 사는가'만 바꾼다.
등록부: collect/data/team9/entry/registry.md (자료를 보기 전에 적음)

체결 가정(불리하게):
  시장가          그 분 종가 + 한 칸
  지정가 L        호가 단위로 내림. 건 뒤 어느 1분봉의 저가 ≤ L − 한 칸이면 L에 체결. 걸 때 이미 값 + 한 칸 ≤ L이면 그때 시장가
  돌파 매수(stop) 고가 ≥ 기준 + 한 칸인 봉에서 max(기준 + 한 칸, 그 봉 시가) + 한 칸
  수수료          한쪽 0.015% (exit_study.ret)
견줄 기준 둘:
  A  모델 값 px = 시가 × (1 + (0.027 × vol5 + 반 칸)%)  ← buy_days의 px (지금 백테스트)
  B  실제 9시 1분 시장가 = 첫 1분봉 종가 + 한 칸
찾는 기간(이 뒤는 읽어도 쓰지 않는다): 1분봉 ~ 2026-06-30, 1시간봉 ~ 2025-12-31, 일봉 ~ 2025-06-30.
"""
import csv
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "entry")
LIMIT = {"min": "20260630", "hour": "20251231", "day": "20250630"}
PANEL = ("233740", "233160", "229200", "122630", "069500", "091160", "494310", "396500")
END = 10 ** 6          # '장 끝(15:19)까지'를 뜻하는 분


def _x():
    from sim import exit_study as X      # import할 때 자료를 읽지 않게 여기서 부른다
    return X


def lock(mode):
    """day_eval은 DAY_EVAL_LOCK을 import할 때 읽는다. 이 모드의 찾는 기간 끝으로 건다(이미 더 이른 값이면 그대로)."""
    cur = os.environ.get("DAY_EVAL_LOCK")
    lim = LIMIT[mode]
    os.environ["DAY_EVAL_LOCK"] = min(cur, lim) if cur and mode == "day" else lim
    return os.environ["DAY_EVAL_LOCK"]


def legs_of(days):
    """날 → 'P'(오를 가능성만) · 'G'(크게 오른 시작만) · 'PG'(둘 다). 그해의 기준(rethink.json)으로."""
    pup = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    out = {}
    for d in days:
        P, pl = pup.get(d), plan.get(d[:4])
        if not P or not pl or P.get("pup2") is None:
            out[d] = "?"
            continue
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        p, g = P["pup2"] >= pl["a"], gz >= pl["g"]
        out[d] = "PG" if p and g else "P" if p else "G" if g else "?"
    return out


def floor_tk(p, tk):
    return math.floor(p / tk + 1e-9) * tk


class Day:
    """산 날 하루(1분봉). bars: [(끝 분(여는 시각 뒤 몇 분), 시, 고, 저, 종, 량)], 첫 봉의 끝 분은 1."""

    def __init__(self, g, first, bars):
        f = g["o"] / first[1] if first[1] else 1.0            # 분배금으로 일봉(고친 값)과 어긋나면 그날 시가에 맞춘다
        self.f = f
        self.g, self.d = g, g["d"]
        self.o, self.c, self.px, self.w, self.tk = g["o"], g["c"], g["px"], g["w"], g["tk"]
        self.u = g["v5"] / 100.0
        lo, hi = g["l"], g["h"]
        cl = lambda x: min(hi, max(lo, x * f))
        t0 = int(first[0][:2]) * 60 + int(first[0][2:])
        self.first = (1, cl(first[1]), cl(first[2]), cl(first[3]), cl(first[4]), first[5])
        self.bars = []
        for b in bars:
            e = int(b[0][:2]) * 60 + int(b[0][2:]) - t0
            self.bars.append((e, cl(b[1]), cl(b[2]), cl(b[3]), cl(b[4]), b[5]))
        self.p1 = self.first[4]                               # 9시 1분의 값(첫 1분봉 종가)
        self.base = g["w"] * g["base"]                        # 기준 A, 계좌 대비 %
        X = _x()
        self.baseB = g["w"] * X.ret(self.p1 + self.tk, self.c)

    def ret(self, price):
        return _x().ret(price, self.c)

    def last(self, m):
        """여는 시각 + m분의 값(그때까지 끝난 마지막 봉의 종가)."""
        p = self.p1
        for b in self.bars:
            if b[0] > m:
                break
            p = b[4]
        return p

    def mkt(self, m):
        return self.last(m) + self.tk

    def limit(self, L, until, frm=1):
        """frm분에 건 지정가가 until분까지 채워지는가 → (값, 분) 또는 None."""
        L = floor_tk(L, self.tk)
        now = self.last(frm)
        if now + self.tk <= L:
            return now + self.tk, frm
        for b in self.bars:
            if b[0] <= frm:
                continue
            if b[0] > until:
                break
            if b[3] <= L - self.tk:
                return L, b[0]
        return None

    def stop_buy(self, H, frm, until):
        """frm분 뒤부터 고가가 H + 한 칸에 닿으면 산다 → (값, 분) 또는 None."""
        for b in self.bars:
            if b[0] <= frm:
                continue
            if b[0] > until:
                break
            if b[2] >= H + self.tk:
                return max(H + self.tk, b[1]) + self.tk, b[0]
        return None

    def high_first(self, n):
        h = self.first[2]
        for b in self.bars:
            if b[0] > n:
                break
            h = max(h, b[2])
        return h


def load_min(code, frac=1.0, account="gen", a="20251201"):
    """→ [Day]. 찾는 기간(~ 2026-06-30)의 산 날 가운데 1분봉이 있는 날."""
    X = _x()
    G = X.buy_days(code, frac, account, a=a, b=LIMIT["min"])
    MP = X.min_paths(code)
    return [Day(g, MP[g["d"]][0], MP[g["d"]][1]) for g in G if g["d"] in MP and g["d"] <= LIMIT["min"]]


# ---------------------------------------------------------------- 규칙(1분봉). 돌려주는 것: [(넣는 몫, 산 값)] — 몫의 합이 1보다 작으면 나머지는 사지 않은 것
def r_base_b(D, p):
    return [(1.0, D.p1 + D.tk)]


def r_lim(D, p):
    """H1 · H2: 지정가 L = 기준 × (1 − k × vol5%). 안 채워지면 T에 시장가(fb='mkt') / 포기(fb='skip')."""
    ref = D.o if p["ref"] == "o" else D.p1
    hit = D.limit(ref * (1 - p["k"] * D.u), p["T"])
    if hit:
        return [(1.0, hit[0])]
    return [(1.0, D.mkt(p["T"]))] if p["fb"] == "mkt" else []


def r_confirm(D, p):
    """H4: T의 값이 기준 위(side='up') / 아래(side='dn')일 때만 T에 시장가. mode='half'면 9시 1분에 절반 + 위일 때 나머지."""
    ref = D.o if p["ref"] == "o" else D.p1
    x = D.last(p["T"])
    ok = x >= ref if p["side"] == "up" else x < ref
    if p.get("mode") == "half":
        return [(0.5, D.p1 + D.tk)] + ([(0.5, x + D.tk)] if ok else [])
    return [(1.0, x + D.tk)] if ok else []


def r_ladder(D, p):
    """H5: 9시 1분에 절반 시장가, 절반은 지정가 px × (1 − k × vol5%). 안 채워지면 T에 시장가 / 포기(끝까지 걸어 둠)."""
    out = [(0.5, D.p1 + D.tk)]
    until = END if p["fb"] == "skip" else p["T"]
    hit = D.limit(D.px * (1 - p["k"] * D.u), until)
    if hit:
        out.append((0.5, hit[0]))
    elif p["fb"] == "mkt":
        out.append((0.5, D.mkt(p["T"])))
    return out


def r_vwap(D, p):
    """H6: 9시 2분부터 1분봉 종가가 그날 평균가 × (1 − x × vol5%) 아래인 분에만 1/4씩(2분 간격) 시장가, 남은 것은 T에 시장가."""
    b0 = D.first
    pv, vv = (b0[2] + b0[3] + b0[4]) / 3 * b0[5], b0[5]
    out, left, nxt = [], 4, 0
    for b in D.bars:
        if b[0] > p["T"]:
            break
        pv += (b[2] + b[3] + b[4]) / 3 * b[5]
        vv += b[5]
        vw = pv / vv if vv else b[4]
        if left and b[0] >= nxt and b[4] < vw * (1 - p["x"] * D.u):
            out.append((0.25, b[4] + D.tk))
            left -= 1
            nxt = b[0] + 2
    if left:
        out.append((0.25 * left, D.mkt(p["T"])))
    return out


def r_break(D, p):
    """H7: 첫 N분의 고가를 넘을 때 산다. D까지 안 넘으면 포기 / D에 시장가."""
    hit = D.stop_buy(D.high_first(p["N"]), p["N"], p["D"])
    if hit:
        return [(1.0, hit[0])]
    return [(1.0, D.mkt(p["D"]))] if p["fb"] == "mkt" else []


def rules_min():
    """[(가설, id, 이름, 함수, 값)]"""
    R = []
    tn = {5: "0905", 10: "0910", 15: "0915", 30: "0930", 60: "1000", END: "end"}
    for ref in ("o", "p1"):
        for k in (0.0, 0.05, 0.1, 0.2, 0.3):
            for T in (5, 10, 30, 60):
                R.append(("H1", "h1_lim_%s_k%03d_%s_mkt" % (ref, round(k * 100), tn[T]), "지정가 %s×(1−%.2f폭), %s까지 안 되면 시장가" % ("시가" if ref == "o" else "9:01값", k, tn[T]),
                          r_lim, {"ref": ref, "k": k, "T": T, "fb": "mkt"}))
    for k in (0.0, 0.1, 0.2, 0.3, 0.5):
        for T in (10, 30, 60, END):
            R.append(("H2", "h2_lim_o_k%03d_%s_skip" % (round(k * 100), tn[T]), "지정가 시가×(1−%.2f폭), %s까지 안 되면 포기" % (k, tn[T]), r_lim, {"ref": "o", "k": k, "T": T, "fb": "skip"}))
    for T in (5, 10, 15, 30):
        for ref in ("o", "p1"):
            nm = "시가" if ref == "o" else "9:01값"
            R.append(("H4", "h4_up_%s_%s" % (ref, tn[T]), "%s에 %s 위일 때만 산다" % (tn[T], nm), r_confirm, {"ref": ref, "T": T, "side": "up"}))
            R.append(("H4", "h4_dn_%s_%s" % (ref, tn[T]), "%s에 %s 아래일 때만 산다" % (tn[T], nm), r_confirm, {"ref": ref, "T": T, "side": "dn"}))
            R.append(("H4", "h4_half_%s_%s" % (ref, tn[T]), "9:01 절반 + %s에 %s 위면 절반" % (tn[T], nm), r_confirm, {"ref": ref, "T": T, "side": "up", "mode": "half"}))
    for k in (0.1, 0.2, 0.3, 0.5):
        for T, fb in ((30, "mkt"), (60, "mkt"), (END, "skip")):
            R.append(("H5", "h5_lad_k%03d_%s_%s" % (round(k * 100), tn[T], fb), "9:01 절반 + 지정가 px×(1−%.2f폭) 절반, %s" % (k, "%s에 시장가" % tn[T] if fb == "mkt" else "안 되면 포기"),
                      r_ladder, {"k": k, "T": T, "fb": fb}))
    for x in (0.0, 0.02, 0.05):
        for T in (30, 60):
            R.append(("H6", "h6_vwap_x%03d_%s" % (round(x * 100), tn[T]), "평균가×(1−%.2f폭) 아래에서만 1/4씩, 남으면 %s에 시장가" % (x, tn[T]), r_vwap, {"x": x, "T": T}))
    for N in (1, 5, 15):
        for Dl in (60, END):
            for fb in ("skip", "mkt"):
                R.append(("H7", "h7_brk_n%02d_%s_%s" % (N, tn[Dl], fb), "첫 %d분 고가 돌파에 산다, %s까지 없으면 %s" % (N, tn[Dl], "포기" if fb == "skip" else "시장가"),
                          r_break, {"N": N, "D": Dl, "fb": fb}))
    return R


def apply(D, fn, p):
    """→ (계좌 대비 %, 산 몫의 합, 평균 산 값 ÷ 시가 − 1 (%))"""
    parts = fn(D, p)
    tot = sum(s for s, _ in parts)
    val = D.w * sum(s * D.ret(px) for s, px in parts)
    avg = (sum(s * px for s, px in parts) / tot / D.o - 1) * 100 if tot > 0 else None
    return val, tot, avg


# ---------------------------------------------------------------- 셈
def tstat(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m / math.sqrt(v / n) if v > 0 else 0.0


def write_days(name, rows):
    """rows: [(d, base, cand)] → collect/data/team9/entry/<name>.csv"""
    p = os.path.join(OUT, name + ".csv")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for d, b, c in rows:
            w.writerow([d, "%.5f" % b, "%.5f" % c])
    return p
