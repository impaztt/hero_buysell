"""팀 9 셋째 바퀴 · flow 묶음 검증자의 독립 재계산. 주문 없음 · 키움을 부르지 않음 · 읽기만.

얼린 스크립트(sim/t9/r2_sizeflow_flow.py)와 그 갈래의 lib, 시험대, 반박 역할의 lib을 부르지 않는다.
규칙 글(collect/data/team9/r3/flow_brief.md)만 보고 원자료에서 다시 짰다.

  기준(base): 그날 pup2 ≥ a 또는 간격 ÷ vol5 ≥ g(a · g는 rethink.json의 그해 값)이면
              시가 × (1 + (0.027 × vol5 + 호가 반 칸)%)에 사서 종가에 판다. 수수료 한쪽 0.015%.
              넣는 돈 = frac × min(1, 앞 두 해의 vol5 가운데 값 ÷ 그날 vol5).
  후보(cand): 같은 날 같은 값에 사되 그날 아침 fz < −0.5이면 넣는 돈 × 0.5.
              fz = (코스닥 현물 외국인 z + 선물 외국인 z) ÷ 2,
              z = 그날보다 앞의 마지막 거래일 값 ÷ 그 날까지 최근 60거래일 값의 모집단 표준편차.
              어느 한쪽이 없으면 줄이지 않는다.

읽을 때 --to 뒤의 줄은 읽지 않는다(읽은 뒤에 거르는 것이 아니다).

  python3 -m sim.t9.r3_flow_flow --from 20210101 --to 20250630 --csv 파일         # 찾는 기간
  python3 -m sim.t9.r3_flow_flow --from 20250701 --to 20261224 --csv 파일 --report # 잠근 기간(한 번)
  --account pen(229200 × 0.7) · --code 122630 --frac 1.0 · --cost2 · --thr −0.5 · --mult 0.5 · --win 60 · --mix avg|spot|fut
"""
import argparse
import csv
import json
import math
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "collect", "data")
JUDGE_CODE = "233740"          # 판정(간격 · vol5 · pup2)은 늘 이 종목으로 한다


def read_bars(code, upto):
    """[(날, 시, 고, 저, 종)] — long/에 있으면 그것(2018 ~), 없으면 etf/. upto 뒤의 줄은 읽지 않는다."""
    rows = {}
    for sub in ("etf", "long"):                      # long이 뒤에 읽혀 덮는다(겹치는 날의 값은 같음을 따로 확인함)
        p = os.path.join(DATA, sub, code + ".csv")
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["date"] > upto:
                    continue
                try:
                    o, h, l, c = float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])
                except (ValueError, KeyError):
                    continue
                if o > 0 and c > 0:
                    rows[r["date"]] = (o, h, l, c)
    return [(d,) + rows[d] for d in sorted(rows)]


def read_flow(name, upto):
    """[(날, 외국인 순매수)] — upto 뒤의 줄은 읽지 않는다."""
    p = os.path.join(DATA, "newinfo", "flow", name + ".csv")
    out = []
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] > upto:
                continue
            try:
                out.append((r["date"], float(r["foreign"])))
            except (ValueError, KeyError):
                continue
    out.sort()
    return out


def vol5_map(bars):
    """{날: 직전 5거래일 (고 − 저) ÷ 시가 %의 평균}. 그날의 값은 쓰지 않는다. 앞이 3일보다 적으면 없음."""
    out, rng = {}, []
    for (d, o, h, l, c) in bars:
        if len(rng) >= 3:
            out[d] = sum(rng[-5:]) / len(rng[-5:])
        rng.append((h - l) / o * 100.0)
    return out


def ref_vol(v5, dates, year):
    """앞 두 해(year − 2, year − 1)의 vol5 가운데 값."""
    lo, hi = str(int(year) - 2), year
    vals = [v5[d] for d in dates if d in v5 and lo <= d[:4] < hi]
    return st.median(vals) if len(vals) >= 60 else None


def z_series(flow, win):
    """{그 줄의 날: 그 날 값 ÷ 그 날까지(그 날 포함) 최근 win 거래일 값의 모집단 표준편차}. 줄이 win보다 적으면 없음."""
    out = {}
    xs = [v for _, v in flow]
    for i, (d, v) in enumerate(flow):
        if i + 1 < win:
            continue
        w = xs[i + 1 - win:i + 1]
        sd = st.pstdev(w)
        if sd > 0:
            out[d] = v / sd
    return out


class World:
    def __init__(self, upto, code="233740", win=60):
        self.upto = upto
        self.jb = read_bars(JUDGE_CODE, upto)
        self.tb = self.jb if code == JUDGE_CODE else read_bars(code, upto)
        self.jd = [r[0] for r in self.jb]
        self.jB = {r[0]: r[1:] for r in self.jb}
        self.jprev = {self.jd[i]: self.jd[i - 1] for i in range(1, len(self.jd))}
        self.jv5 = vol5_map(self.jb)
        self.td = [r[0] for r in self.tb]
        self.tB = {r[0]: r[1:] for r in self.tb}
        self.tv5 = vol5_map(self.tb)
        self._ref = {}
        self.pup = {d: v for d, v in json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8")).items() if d <= upto}
        self.plan = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
        self.fk = read_flow("KOSDAQ", upto)
        self.ff = read_flow("FUT", upto)
        self.set_win(win)

    def set_win(self, win):
        self.win = win
        self.zk = z_series(self.fk, win)
        self.zf = z_series(self.ff, win)
        self.kd = [d for d, _ in self.fk]
        self.fd = [d for d, _ in self.ff]
        self.kprev = self._prev_map(self.kd)
        self.fprev = self._prev_map(self.fd)

    def _prev_map(self, ds):
        """어느 날 d에 대해 'd보다 앞의 마지막 줄의 날'을 찾는 데 쓸 정렬된 목록."""
        return ds

    @staticmethod
    def _last_before(ds, d):
        lo, hi = 0, len(ds)
        while lo < hi:
            m = (lo + hi) // 2
            if ds[m] < d:
                lo = m + 1
            else:
                hi = m
        return ds[lo - 1] if lo > 0 else None

    def ref(self, year):
        if year not in self._ref:
            self._ref[year] = ref_vol(self.tv5, self.td, year)
        return self._ref[year]

    def fz(self, d, mix="avg"):
        """그날 아침의 fz(전날까지의 줄만). 어느 한쪽이 없으면 None."""
        pk, pf = self._last_before(self.kd, d), self._last_before(self.fd, d)
        zk = self.zk.get(pk) if pk else None
        zf = self.zf.get(pf) if pf else None
        if mix == "spot":
            return zk
        if mix == "fut":
            return zf
        if zk is None or zf is None:
            return None
        return (zk + zf) / 2.0

    def judge(self, d, raw=False, old_ok=False):
        """→ (산다?, 다리, pup2, gz) 또는 None(판단 값 없음). raw면 간격 · vol5를 일봉에서 직접 낸다(기본은 판단 파일의 값)."""
        P = self.pup.get(d)
        if not P or P.get("pup2") is None:
            return None
        pl = self.plan.get(d[:4])
        if pl is None and old_ok and d[:4] < "2021":
            pl = self.plan["2021"]
        if pl is None:
            return None
        if raw:
            pd_ = self.jprev.get(d)
            v5 = self.jv5.get(d)
            if not pd_ or not v5:
                return None
            gap = (self.jB[d][0] / self.jB[pd_][3] - 1) * 100.0
            gz = gap / v5
        else:
            gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        p, g = P["pup2"] >= pl["a"], gz >= pl["g"]
        return (p or g), ("PG" if p and g else "P" if p else "G" if g else ""), P["pup2"], gz


def tick(p):
    return 5.0 if p >= 2000 else 1.0


def run(W, a, b, frac=1.0, thr=-0.5, mult=0.5, mix="avg", cost2=False, raw=False, old_ok=False, noise=0.0, rnd=None):
    """→ [{d, base, cand, buy, cut, w, ret, fz, leg}] — base · cand는 계좌 대비 %."""
    fee = 0.015 * (2 if cost2 else 1)
    kc = 2.0 if cost2 else 1.0
    out = []
    for d in W.td:
        if not (a <= d <= b):
            continue
        row = {"d": d, "base": 0.0, "cand": 0.0, "buy": False, "cut": False, "w": 0.0, "ret": 0.0, "fz": None, "leg": ""}
        j = W.judge(d, raw=raw, old_ok=old_ok)
        if j and j[0]:
            o, h, l, c = W.tB[d]
            v5 = W.tv5.get(d)
            if v5 is None:
                out.append(row)
                continue
            slip = kc * (0.027 * v5 + 0.5 * tick(o) / o * 100.0)
            px = o * (1 + slip / 100.0)
            r = (c * (1 - fee / 100.0) / (px * (1 + fee / 100.0)) - 1) * 100.0
            rf = W.ref(d[:4])
            vw = 1.0 if not rf else min(1.0, rf / v5)
            w = frac * vw
            fz = W.fz(d, mix)
            if fz is not None and noise and rnd is not None:
                fz = fz + rnd.gauss(0.0, noise)
            cut = fz is not None and fz < thr
            row.update(base=w * r, cand=w * r * (mult if cut else 1.0), buy=True, cut=cut, w=w, ret=r, fz=fz, leg=j[1])
        out.append(row)
    return out


def mdd(xs):
    peak = cum = worst = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


def tstat(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    sd = st.stdev(xs)
    return (sum(xs) / n) / (sd / math.sqrt(n)) if sd > 0 else 0.0


def summary(rows):
    b = [r["base"] for r in rows]
    c = [r["cand"] for r in rows]
    df = [y - x for x, y in zip(b, c)]
    return {"n": len(rows), "buy": sum(r["buy"] for r in rows), "cut": sum(r["cut"] for r in rows), "base": sum(b), "cand": sum(c), "diff": sum(df), "t": tstat(df),
            "mdd_b": mdd(b), "mdd_c": mdd(c), "worst_b": min(b) if b else 0.0, "worst_c": min(c) if c else 0.0,
            "sd_b": st.pstdev(b) if len(b) > 1 else 0.0, "sd_c": st.pstdev(c) if len(c) > 1 else 0.0}


def fmt(s):
    return ("%d일(산 날 %d · 줄인 날 %d) 기준 %+.2f → 후보 %+.2f (차이 %+.2f%%p, t %+.2f) · 폭 %.2f → %.2f · 가장 나쁜 날 %.2f → %.2f · 하루 표준편차 %.3f → %.3f"
            % (s["n"], s["buy"], s["cut"], s["base"], s["cand"], s["diff"], s["t"], s["mdd_b"], s["mdd_c"], s["worst_b"], s["worst_c"], s["sd_b"], s["sd_c"]))


def report(rows, seed=7, draws=2000):
    """얼린 쪽이 적은 '깨진 것'의 조건을 재는 데 쓸 값."""
    s = summary(rows)
    print("  " + fmt(s))
    buys = [r for r in rows if r["buy"]]
    A = [r for r in buys if r["cut"]]
    R = [r for r in buys if not r["cut"]]
    mean = lambda xs: sum(xs) / len(xs) if xs else float("nan")
    print("  칸 A(줄인 산 날) %d일: 넣은 돈 대비 평균 %+.3f%% · 계좌 대비 base 합 %+.2f 평균 %+.3f%% | 그 밖의 산 날 %d일: 넣은 돈 대비 평균 %+.3f%% · 계좌 대비 합 %+.2f 평균 %+.3f%%"
          % (len(A), mean([r["ret"] for r in A]), sum(r["base"] for r in A), mean([r["base"] for r in A]),
             len(R), mean([r["ret"] for r in R]), sum(r["base"] for r in R), mean([r["base"] for r in R])))
    if len(A) >= 2 and len(R) >= 2:
        # 두 무리 평균 차의 웰치 t(넣은 돈 대비)
        xa, xr = [r["ret"] for r in A], [r["ret"] for r in R]
        se = math.sqrt(st.variance(xa) / len(xa) + st.variance(xr) / len(xr))
        print("  칸 A − 그 밖(넣은 돈 대비 평균 차) %+.3f%%p, 웰치 t %+.2f · 칸 A 이긴 날 %d/%d · 그 밖 이긴 날 %d/%d"
              % (mean(xa) - mean(xr), (mean(xa) - mean(xr)) / se if se > 0 else 0.0, sum(x > 0 for x in xa), len(xa), sum(x > 0 for x in xr), len(xr)))
    # 같은 표준편차 선: 모든 산 날을 한결같이 k배(k = 후보의 하루 표준편차 ÷ 기준의 하루 표준편차)
    k = s["sd_c"] / s["sd_b"] if s["sd_b"] > 0 else 1.0
    dfk = [r["cand"] - k * r["base"] for r in rows]
    print("  같은 표준편차 선(모든 산 날 × %.3f): 합 %+.2f · 후보와의 차이 %+.2f%%p (t %+.2f)" % (k, k * s["base"], sum(dfk), tstat(dfk)))
    # 같은 폭 선
    if s["mdd_b"] < 0:
        k2 = s["mdd_c"] / s["mdd_b"]
        print("  같은 폭 선(모든 산 날 × %.3f): 합 %+.2f · 후보와의 차이 %+.2f%%p" % (k2, k2 * s["base"], s["cand"] - k2 * s["base"]))
    # 아무 날을 같은 수만큼 절반으로
    if A and buys:
        rnd = random.Random(seed)
        mult = None
        for r in A:
            if abs(r["base"]) > 1e-12:
                mult = r["cand"] / r["base"]
                break
        mult = 0.5 if mult is None else mult
        tot = s["base"]
        ge = 0
        mdds = []
        idx = [i for i, r in enumerate(rows) if r["buy"]]
        for _ in range(draws):
            pick = set(rnd.sample(idx, len(A)))
            x = tot - (1 - mult) * sum(rows[i]["base"] for i in pick)
            if x >= s["cand"] - 1e-12:
                ge += 1
            mdds.append(mdd([r["base"] * (mult if i in pick else 1.0) for i, r in enumerate(rows)]))
        mdds.sort()
        print("  아무 %d일을 × %.2f로 했을 때(%d번): 합이 후보 이상인 비율 %.1f%% · 폭이 후보(%.2f)만큼 얕거나 더 얕은 비율 %.1f%% · 아무 날 폭의 가운데 %.2f"
              % (len(A), mult, draws, 100.0 * ge / draws, s["mdd_c"], 100.0 * sum(m >= s["mdd_c"] - 1e-12 for m in mdds) / draws, mdds[len(mdds) // 2]))
    return s


def write_csv(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["d", "base", "cand"])
        for r in rows:
            w.writerow([r["d"], "%.6f" % r["base"], "%.6f" % r["cand"]])


def compare(rows, path, tol=0.05):
    """얼린 쪽의 날마다 값(d,base,cand)과 맞댄다 → (가장 큰 차이, 어긋난 날 목록)."""
    mine = {r["d"]: r for r in rows}
    other = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            other[r["d"].replace("-", "")[:8]] = (float(r["base"]), float(r["cand"]))
    only_me = sorted(set(mine) - set(other))
    only_ot = sorted(set(other) - set(mine))
    mx, bad = 0.0, []
    for d in sorted(set(mine) & set(other)):
        db, dc = mine[d]["base"] - other[d][0], mine[d]["cand"] - other[d][1]
        m = max(abs(db), abs(dc))
        mx = max(mx, m)
        if m > tol:
            bad.append((d, mine[d]["base"], other[d][0], mine[d]["cand"], other[d][1]))
    print("  맞대기 %s: 겹친 날 %d · 내 쪽에만 %d · 얼린 쪽에만 %d · 가장 큰 차이 %.7f%%p · %.2f%%p 넘게 다른 날 %d"
          % (os.path.relpath(path, ROOT), len(set(mine) & set(other)), len(only_me), len(only_ot), mx, tol, len(bad)))
    for x in bad[:20]:
        print("    %s base 내 %+.4f / 얼린 %+.4f · cand 내 %+.4f / 얼린 %+.4f" % x)
    if only_me[:5] or only_ot[:5]:
        print("    내 쪽에만:", only_me[:5], "얼린 쪽에만:", only_ot[:5])
    return mx, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", default="20210101")
    ap.add_argument("--to", dest="b", default="20250630")
    ap.add_argument("--account", default="gen", choices=["gen", "pen"])
    ap.add_argument("--code")
    ap.add_argument("--frac", type=float)
    ap.add_argument("--thr", type=float, default=-0.5)
    ap.add_argument("--mult", type=float, default=0.5)
    ap.add_argument("--win", type=int, default=60)
    ap.add_argument("--mix", default="avg", choices=["avg", "spot", "fut"])
    ap.add_argument("--cost2", action="store_true")
    ap.add_argument("--raw", action="store_true", help="간격 · vol5를 판단 파일이 아니라 일봉에서 직접")
    ap.add_argument("--old-ok", action="store_true", help="2021년 앞은 2021년 기준으로")
    ap.add_argument("--csv")
    ap.add_argument("--against", help="얼린 쪽의 날마다 값과 맞대기")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--list", action="store_true", help="산 날을 한 줄씩")
    a = ap.parse_args()
    code = a.code or ("233740" if a.account == "gen" else "229200")
    frac = a.frac if a.frac is not None else (1.0 if a.account == "gen" else 0.7)
    W = World(a.b, code, a.win)
    rows = run(W, a.a, a.b, frac, a.thr, a.mult, a.mix, a.cost2, a.raw, a.old_ok)
    print("%s × %.2f · %s ~ %s · 경계 %.2f · 배수 %.2f · 창 %d · %s%s%s" % (code, frac, a.a, a.b, a.thr, a.mult, a.win, a.mix, " · 비용 두 배" if a.cost2 else "", " · 일봉에서 직접" if a.raw else ""))
    if a.report:
        report(rows)
    else:
        print("  " + fmt(summary(rows)))
    if a.list:
        for r in rows:
            if r["buy"]:
                print("    %s %-2s w %.3f ret %+7.3f base %+7.3f cand %+7.3f fz %s%s" % (r["d"], r["leg"], r["w"], r["ret"], r["base"], r["cand"], "없음" if r["fz"] is None else "%+.3f" % r["fz"], " *" if r["cut"] else ""))
    if a.csv:
        write_csv(a.csv, rows)
        print("  →", os.path.relpath(os.path.abspath(a.csv), ROOT))
    if a.against:
        compare(rows, a.against)
    return 0


if __name__ == "__main__":
    sys.exit(main())
