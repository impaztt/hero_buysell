"""장중에 다시 판단(x1)의 공통 계산: 1분봉 관심 종목으로 12 · 13 · 14 · 15시 정각에 다시 보고 그날 종가 단일가까지 든다. 주문 없음.

z = (그 시각 값 ÷ 전날 종가 − 1) × 100 ÷ 직전 5거래일 평균 하루 폭(%).  y = 그 시각 → 종가 단일가 등락 ÷ 같은 폭.
체결 가정: 그 시각 바로 앞 1분봉의 종가 + max(한 칸, 0.05%)에 산다. 종가 단일가에 미끄럼 없이 판다. 수수료 왕복 0.03%.
          --cost2는 더하는 값과 수수료를 두 배로, --delay N은 N분 뒤 봉의 종가로 산다.
자료: collect/data/kiwoom_min_<종목>.csv(2025-12-01 ~), collect/data/etf/<종목>.csv(직전 5일 하루 폭 · 20일 거래대금, 그날 앞의 줄만).
      앞 역사(기울기를 배우는 데만): collect/data/team4/x1/h60/<종목>.csv(야후 60분봉 2024-12 ~ 2025-11). 없으면 1분봉에서 N일이 쌓인 뒤부터 한다.
잠근 기간: 환경 변수 SAPAL_MIN_LOCK(기본 20260930) 뒤의 날은 읽지 않는다. 다 고른 뒤 검증할 때만 SAPAL_MIN_LOCK=20261222처럼 넓힌다.
"""
import csv, json, os, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "collect", "data")
H60 = os.path.join(DATA, "team4", "x1", "h60")
LOCK = os.environ.get("SAPAL_MIN_LOCK", "20260930")
SLOTS = (12, 13, 14, 15)
INV = {"114800", "251340", "252670", "253250", "250780", "145670", "123310"}   # ETF 쪽에는 인버스를 넣지 않는다(사용자 규칙)
FEE = 0.015   # 한쪽 %


def tick(p):
    return np.where(np.asarray(p) >= 2000, 5.0, 1.0)


def _etf(code):
    p = os.path.join(DATA, "etf", code + ".csv")
    R = [r for r in csv.DictReader(open(p))] if os.path.exists(p) else []
    return [r for r in R if r["date"] <= LOCK]


def universe():
    """관심 종목 가운데 국내 주식형(네이버 구분 1 시장지수 · 2 업종 테마 · 3 파생), 인버스 제외, 1분봉이 있는 것"""
    L = {x["code"]: x for x in json.load(open(os.path.join(DATA, "etf", "list.json")))}
    W = json.load(open(os.path.join(ROOT, "web", "watchlist.json")))["codes"]
    out = []
    for x in W:
        c = x["code"]
        if c in INV or c not in L or int(L[c]["tab"]) not in (1, 2, 3) or "인버스" in L[c]["name"]:
            continue
        if os.path.exists(os.path.join(DATA, "kiwoom_min_%s.csv" % c)):
            out.append((c, L[c]["name"]))
    return out


def is_lev(name):
    return "레버리지" in name or "2X" in name


def _minute(code):
    """날 → (시각별 값, 1분 늦은 값, 종가 단일가). 시각은 장 시작이 1시간 늦은 날(수능일)이면 같이 민다."""
    B = {}
    with open(os.path.join(DATA, "kiwoom_min_%s.csv" % code)) as f:
        next(f)
        for ln in f:
            t = ln.split(",")
            d = t[0][:8]
            if d > LOCK:
                continue
            B.setdefault(d, []).append((int(t[0][8:10]) * 60 + int(t[0][10:12]), float(t[4]), float(t[5])))
    out = {}
    for d, b in B.items():
        b.sort()
        late = 60 if any(m >= 975 and v > 0 for m, _, v in b) and b[0][0] >= 590 else 0     # 16:15 뒤에도 거래 = 16:30에 끝나는 날
        end = 920 + late                                                                    # 15:20 종가 단일가 접수 시작
        close = next((c for m, c, v in b if end <= m < end + 14 and v > 0), None)
        cont = [(m, c) for m, c, v in b if m < end]
        if not cont:
            continue
        ms = [m for m, _ in cont]
        def at(m, ms=ms, cont=cont):    # m분 시작 앞의 마지막 1분봉 종가(그날의 봉을 묶어 둔다)
            k = np.searchsorted(ms, m) - 1
            return cont[k][1] if k >= 0 else np.nan
        out[d] = (at, close if close is not None else cont[-1][1], late)
    return out


def _h60(code, R):
    """야후 60분봉(실제 값)을 네이버 일봉(분배금 고친 값)에 그날 시가로 맞춘다. 날 → (전날 종가, [시각별 값], 종가)"""
    p = os.path.join(H60, code + ".csv")
    if not os.path.exists(p):
        return {}
    B = {}
    for r in csv.DictReader(open(p)):
        B.setdefault(r["tm"][:8], {})[int(r["tm"][8:10])] = (float(r["o"]), float(r["c"]))
    out = {}
    for i in range(1, len(R)):
        d = R[i]["date"]
        if d in B and 9 in B[d] and "20241226" <= d <= "20251128":
            k = float(R[i]["o"]) / B[d][9][0]
            v = []
            for H in SLOTS:
                h = next((h for h in range(H - 1, 8, -1) if h in B[d]), None)
                v.append(B[d][h][1] * k if h else np.nan)
            out[d] = (float(R[i - 1]["c"]), v, float(R[i]["c"]))
    return out


class Panel:
    """codes × slots × days: E(그 시각 값), D(늦게 산 값), CL, PC, V5, AM(20일 평균 거래대금 억), Z, Y. n0 = 1분봉이 시작되는 자리"""
    def __init__(self, delay=1):
        self.uni = universe()
        self.codes = [c for c, _ in self.uni]
        self.name = dict(self.uni)
        mins, hist, etf = {}, {}, {}
        for c in self.codes:
            etf[c] = _etf(c)
            mins[c] = _minute(c)
            hist[c] = _h60(c, etf[c])
        md = sorted(set().union(*[set(m) for m in mins.values()]))
        hd = sorted(set().union(*[set(h) for h in hist.values()]))
        self.days = hd + md
        self.n0 = len(hd)
        nc, nt, ns = len(self.codes), len(self.days), len(SLOTS)
        self.E = np.full((nc, ns, nt), np.nan); self.D = self.E.copy()
        self.CL = np.full((nc, nt), np.nan); self.PC = self.CL.copy(); self.V5 = self.CL.copy(); self.AM = self.CL.copy()
        for a, c in enumerate(self.codes):
            R = etf[c]
            dt = [r["date"] for r in R]
            rg = np.array([(float(r["h"]) - float(r["l"])) / float(r["o"]) * 100 if float(r["o"]) else np.nan for r in R])
            am = np.array([float(r["c"]) * float(r["v"]) / 1e8 for r in R])
            for t, d in enumerate(self.days):
                q = np.searchsorted(dt, d)          # 그날 앞의 줄만 쓴다
                if q >= 5:
                    self.V5[a, t] = rg[q - 5:q].mean()
                    self.AM[a, t] = am[max(0, q - 20):q].mean()
            for t, d in enumerate(hd):
                x = hist[c].get(d)
                if x:
                    self.PC[a, t], self.E[a, :, t], self.CL[a, t] = x[0], x[1], x[2]
            prev = None
            for t in range(self.n0, nt):
                x = mins[c].get(self.days[t])
                if not x:
                    continue
                at, cl, late = x
                self.CL[a, t] = cl
                if prev is not None:
                    self.PC[a, t] = prev
                elif t == self.n0:
                    q = np.searchsorted(dt, self.days[t])
                    if q >= 1 and q < len(R):       # 첫날의 전날 종가는 일봉에서(그날 시가 비율로 맞춤)
                        self.PC[a, t] = float(R[q - 1]["c"])
                for b, H in enumerate(SLOTS):
                    self.E[a, b, t] = at(H * 60 + late)
                    self.D[a, b, t] = at(H * 60 + late + delay)
                prev = cl
        with np.errstate(all="ignore"):
            self.Z = (self.E / self.PC[:, None] - 1) * 100 / self.V5[:, None]
            self.Y = (self.CL[:, None] / self.E - 1) * 100 / self.V5[:, None]
        self.lev = np.array([is_lev(self.name[c]) for c in self.codes])

    def ret(self, cost=1.0, delay=False):
        """그 시각에 사서 종가 단일가에 판 수익률 %(비용 뺀 뒤)"""
        e = np.where(np.isnan(self.D), self.E, self.D) if delay else self.E
        with np.errstate(all="ignore"):
            px = e + cost * np.maximum(tick(e), e * 0.0005)
            return (self.CL[:, None] / px - 1) * 100 - 2 * FEE * cost


def tst(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) < 3 or x.std() == 0:
        return (float(x.mean()) if len(x) else float("nan"), float("nan"), len(x))
    return x.mean(), x.mean() / (x.std(ddof=1) / np.sqrt(len(x))), len(x)


def dd(r):
    e = np.cumprod(1 + np.asarray(r) / 100); return float((e / np.maximum.accumulate(np.r_[1, e])[1:] - 1).min() * 100) if len(r) else 0.0


def score(P, W, args, title):
    """W[종목, 시각, 날] = 가진 돈 대비 넣는 비율. 계좌 하루 수익률과 거래 성적을 낸다."""
    R1, R2, RD = P.ret(1), P.ret(2), P.ret(1, True)
    D = np.array(P.days); use = np.arange(P.n0, len(D)) if not args.hist else np.arange(len(D))
    acc = {k: np.nansum(np.nansum(W * np.nan_to_num(R), axis=0), axis=0) for k, R in (("보통", R1), ("비용 두 배", R2), ("1분 늦게", RD))}
    on = W.sum(axis=(0, 1)) > 0
    print("==", title, "| 종목", len(P.codes), "| 잠근 날", LOCK)
    per = [("2025-01 ~ 05(60분봉)", "20241226", "20250531"), ("2025-06 ~ 11(60분봉)", "20250601", "20251130"), ("찾기 2025-12 ~ 2026-06", "20251201", "20260630"), ("확인 2026-07 ~ 09", "20260701", "20260930"), ("잠근 2026-10 ~", "20261001", "99999999")]
    for lab, a, b in per:
        m = np.zeros(len(D), bool); m[use] = True; m &= (D >= a) & (D <= b)
        if not m.any():
            continue
        r = acc["보통"][m]; s = np.sort(r)[::-1]
        tr = R1[:, :, m][W[:, :, m] > 0]
        print("%s: %d일 중 %d일 · %d번 | 계좌 합 %+.2f%% (두 배 %+.2f, 1분 늦게 %+.2f) | 한 번 평균 %+.3f%% t %.1f 이김 %.0f%% | 산 날 t %.1f | 가장 나쁜 날 %.2f 줄어든 폭 %.1f | 좋은 3일 빼면 %+.2f 10일 빼면 %+.2f"
              % (lab, m.sum(), (on & m).sum(), len(tr), r.sum(), acc["비용 두 배"][m].sum(), acc["1분 늦게"][m].sum(), *tst(tr)[:2], 100 * np.mean(tr > 0) if len(tr) else 0, tst(r[on[m]])[1], r.min(), dd(r), s[3:].sum(), s[10:].sum()))
    mo = {}
    for t in use:
        mo.setdefault(D[t][:6], [0, 0]); mo[D[t][:6]][0] += acc["보통"][t]; mo[D[t][:6]][1] += int(on[t])
    print("달마다:", " ".join("%s %+.1f(%d)" % (k[2:], v[0], v[1]) for k, v in sorted(mo.items())))
    for b, H in enumerate(SLOTS):
        x = R1[:, b][:, use][W[:, b][:, use] > 0]
        print("  %d시 %+.3f%% t %.1f %d번" % (H, *tst(x)), end="")
    print()
    if args.base:
        with_base(P, acc, W, args, per)
    if args.json:
        J = {"title": title, "lock": LOCK, "days": [[D[t], round(float(acc["보통"][t]), 5), round(float(W[:, :, t].sum()), 4), round(float(acc["비용 두 배"][t]), 5), round(float(acc["1분 늦게"][t]), 5)] for t in use],
             "trades": [[D[t], SLOTS[b], P.codes[a], round(float(W[a, b, t]), 4), round(float(R1[a, b, t]), 4)] for t in use for b in range(len(SLOTS)) for a in range(len(P.codes)) if W[a, b, t] > 0]}
        json.dump(J, open(args.json, "w"), ensure_ascii=False)
    return acc


def with_base(P, acc, W, args, per):
    """기준선(sim.day_eval --json 결과)에 더하기. 낮에 산 돈(cal2)과 그날 장 끝에 살 밤 층(nb) 몫을 먼저 떼고 남은 돈 안에서만(최대 cap) 산다."""
    j = json.load(open(args.base)); r = {x[0]: x[1] for x in j["rows"]}; used = {}; lim = 0.7 if j.get("account") == "pen" else 1.0
    for l in j["legs"]:
        if l["tag"] == "cal2" or l["tag"].startswith("nb"):
            used[l["d0"]] = used.get(l["d0"], 0) + l["w"]
    D = np.array(P.days); full = max(W.sum(axis=(0, 1)).max(), 1e-9)
    k = np.array([max(0.0, min(args.cap, lim - used.get(d, 0.0))) / full for d in D]); b = np.array([r.get(d, 0.0) for d in D])
    ann = lambda y: (np.prod(1 + y / 100) - 1) * 100
    for lab, a, z in per + [("모두 2025-06 ~", "20250601", "99999999")]:
        m = (D >= a) & (D <= z) & np.array([d in r for d in D])
        if not m.any():
            continue
        o = ["%s 복리 %+.1f%% 줄어든 폭 %.1f 가장 나쁜 날 %.1f 샤프 %.2f" % (n, ann(y), dd(y), y.min(), y.mean() / max(y.std(), 1e-9) * 250 ** 0.5)
             for n, y in (("기준선", b[m]), ("+이것", (b + acc["보통"] * k)[m]), ("+이것 비용 두 배", (b + acc["비용 두 배"] * k)[m]))]
        print("  [%s · 몫 최대 %.2f] %s" % (lab, args.cap, " | ".join(o)))


def cli(doc):
    import argparse
    ap = argparse.ArgumentParser(description=doc)
    ap.add_argument("--params", default="{}"); ap.add_argument("--json"); ap.add_argument("--delay", type=int, default=1)
    ap.add_argument("--hist", action="store_true", help="2025년 60분봉 기간도 채점에 넣는다"); ap.add_argument("--base", help="기준선 json(sim.day_eval --json)에 더해 본다"); ap.add_argument("--cap", type=float, default=0.5, help="--base에서 이 갈래에 쓰는 돈의 최대 비율")
    ap.add_argument("--list", action="store_true", help="거래를 모두 찍는다")
    return ap.parse_args()
