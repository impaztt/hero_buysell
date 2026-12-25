"""팀 9 · day — 날마다 '아침 9시에 아는 값'과 그날 결과의 표를 만든다(주문 없음, 읽기만).

  python3 -m sim.t9.day_feat            → collect/data/team9/day/features.csv (2019-01 ~ 2025-06-30, 탐색자가 보는 기간만)

산 날 = 지금 규칙(오를 가능성 pup2 ≥ a 또는 간격 ≥ g × vol5, a · g는 rethink.json의 그해 값. 2021년 앞은 2021년 값)
그날 값 = 9시 1분쯤(시가 × (1 + (0.027 × vol5 + 호가 반 칸)%)) 사서 종가 단일가, 수수료 양쪽 0.015%. 시험대(sim/day_eval.py)와 같은 식.
모든 재료는 그날 9시에 알 수 있는 값이다: 전날까지의 일봉 · 수급(확정값), 그날 새벽에 끝난 미국 장, 그날 시가(판단 값 pup2 · gap).
nb_today · night(그날 장 끝의 밤 B 판정과 밤 손익)만 예외이고, 돈 크기 계산에서 '그날 저녁'의 값으로만 쓴다.
"""
import bisect
import csv
import datetime as dt
import json
import math
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import uscal  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
OUT = os.path.join(DATA, "team9", "day")
LOCK = "20250630"          # 탐색자는 이 뒤를 보지 않는다
START = "20190102"
FEE, SLIP_K = 0.015, 0.027
NAN = float("nan")


def tick(p):
    return 5 if p >= 2000 else 1


def half(p):
    return 0.5 * tick(p) / p * 100


def rows(*p):
    with open(os.path.join(DATA, *p), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def long(name, lock=LOCK):
    return {r["date"]: tuple(float(r[k]) for k in "ohlc") for r in rows("long", name + ".csv") if r["date"] <= lock and float(r["o"] or 0) > 0}


def asof(keys, d):
    """d보다 앞선 마지막 자리(없으면 −1)."""
    return bisect.bisect_left(keys, d) - 1


class Etf:
    def __init__(self, code):
        B = long(code)
        self.d = sorted(B)
        self.B = B
        self.pos = {d: i for i, d in enumerate(self.d)}
        rng, self.v5 = [], {}
        for d in self.d:
            if len(rng) >= 3:
                self.v5[d] = st.mean(rng[-5:])
            o, h, l, c = B[d]
            rng.append((h - l) / o * 100)
        self._ref = {}

    def ref(self, y):
        if y not in self._ref:
            v = [self.v5[q] for q in self.d if q in self.v5 and str(int(y) - 2) <= q[:4] < y]
            self._ref[y] = st.median(v) if len(v) >= 60 else None
        return self._ref[y]

    def vw(self, d):
        r, v = self.ref(d[:4]), self.v5.get(d)
        return 1.0 if not r or not v else min(1.0, r / v)

    def day(self, d, x=1.0):
        """(산 값, 9시 1분쯤 → 종가 %, 시가 → 종가 %)"""
        o, h, l, c = self.B[d]
        v5 = self.v5.get(d, 3.0)
        px = o * (1 + x * (SLIP_K * v5 + half(o)) / 100)
        return px, (c * (1 - x * FEE / 100) / (px * (1 + x * FEE / 100)) - 1) * 100, (c / o - 1) * 100


def zprev(dic, idx, d, n=60):
    """d 앞의 마지막 값 ÷ 그 앞 n개의 표준편차(그 값 포함). 장 뒤 확정값이라 전날까지만."""
    ks = dic["_k"]
    j = asof(ks, d)
    if j < n:
        return NAN
    w = [dic[k][idx] for k in ks[j - n + 1:j + 1]]
    w = [x for x in w if x == x]
    sd = st.pstdev(w) if len(w) > 10 else 0
    return dic[ks[j]][idx] / sd if sd else NAN


def build():
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    L, Q = Etf("233740"), Etf("229200")
    K = long("KOSDAQ")
    kd = sorted(K)
    US = {n: long(n) for n in ("NDX", "SPX", "SOX")}
    usd = {n: sorted(US[n]) for n in US}
    with open(os.path.join(DATA, "long", "VIX.csv"), encoding="utf-8") as f:
        VX = {r["date"]: float(r["c"]) for r in csv.DictReader(f) if r["date"] <= LOCK and r["c"]}
    VX = uscal.align(VX, usd["SPX"])
    vk = sorted(VX)
    FX = {r["date"]: float(r["c"]) for r in rows("long", "USDKRW.csv") if r["date"] <= LOCK}
    fk = sorted(FX)
    F = lambda x: float(x) if x not in ("", None) else NAN
    FL = {r["date"]: (F(r["person"]), F(r["foreign"]), F(r["inst"])) for r in rows("newinfo", "flow", "KOSDAQ.csv") if r["date"] <= LOCK}
    FU = {r["date"]: (F(r["person"]), F(r["foreign"]), F(r["inst"])) for r in rows("newinfo", "flow", "FUT.csv") if r["date"] <= LOCK}
    PG = {r["date"]: (F(r["arb"]), F(r["nonarb"]), F(r["all"])) for r in rows("newinfo", "program", "day_KOSDAQ.csv") if r["date"] <= LOCK}
    EF = {r["date"]: (F(r["foreign"]), F(r["inst"]), F(r["person"]), F(r["volume"])) for r in rows("newinfo", "etfflow", "233740.csv") if r["date"] <= LOCK}
    for X in (FL, FU, PG, EF):
        X["_k"] = sorted(X)
    ek = EF["_k"]

    def us_ret(name, d, k=1):
        ks = usd[name]
        j = asof(ks, d)
        return (US[name][ks[j]][3] / US[name][ks[j - k]][3] - 1) * 100 if j >= k else NAN

    out, hist, seq, last_go = [], [], 0, None
    beta_xy = {}                      # 해마다: 그 앞의 해들의 (간밤 나스닥100, 간격)으로 잡은 기울기
    for i, d in enumerate(L.d):
        if d < START or i < 25 or d not in L.v5:
            continue
        p = P.get(d) or {}
        if p.get("pup2") is None or not p.get("vol5"):
            continue
        y = d[:4]
        q = plan.get(y, plan["2021"])
        gz = p["gap"] / p["vol5"]
        legP, legG = p["pup2"] >= q["a"], gz >= q["g"]
        go = legP or legG
        leg = "PG" if legP and legG else "P" if legP else "G" if legG else "-"
        px, r, oc = L.day(d)
        vw = L.vw(d)
        o, h, l, c = L.B[d]
        pv = [L.B[L.d[i - k]] for k in range(1, 21)]            # 어제부터 거꾸로
        v5 = L.v5[d]
        cl = [b[3] for b in pv]
        t = {"d": d, "y": y, "go": int(go), "leg": leg, "a": q["a"], "g": q["g"], "pup2": p["pup2"], "pup_gb": p.get("pup_gb"), "pup_lr": p.get("pup_lr"),
             "gap": p["gap"], "gap_other": p.get("gap_other"), "gap_diff": p.get("gap_diff"), "pvol5": p["vol5"], "gz": gz, "v5": v5, "vw": vw,
             "vratio": v5 / L.ref(y) if L.ref(y) else NAN,
             "px": px, "ret": r, "oc": oc, "acct": vw * r if go else 0.0,
             "hi": (h / px - 1) * 100, "lo": (l / px - 1) * 100,
             "r1": (cl[0] / cl[1] - 1) * 100 / v5, "r3": (cl[0] / cl[3] - 1) * 100 / v5, "r5": (cl[0] / cl[5] - 1) * 100 / v5,
             "r10": (cl[0] / cl[10] - 1) * 100 / v5,
             "hi20": (cl[0] / max(b[1] for b in pv) - 1) * 100 / v5,
             "clv1": (pv[0][3] - pv[0][2]) / (pv[0][1] - pv[0][2]) if pv[0][1] > pv[0][2] else 0.5,
             "oc1": (pv[0][3] / pv[0][0] - 1) * 100 / v5,
             "wd": dt.date(int(d[:4]), int(d[4:6]), int(d[6:])).weekday(),
             "dom": int(d[6:]), "seq": seq,
             "last_go_ret": last_go[1] if last_go else NAN, "last_go_gap": (i - last_go[0]) if last_go else NAN}
        # 229200
        if d in Q.B and d in Q.v5:
            _, r2, _ = Q.day(d)
            t["ret_q"], t["vw_q"] = r2, Q.vw(d)
        else:
            t["ret_q"], t["vw_q"] = NAN, NAN
        # 간밤 미국
        for n, key in (("NDX", "ndx"), ("SPX", "spx"), ("SOX", "sox")):
            t[key + "1"] = us_ret(n, d)
        prev_kr = L.d[i - 1]
        ks = usd["NDX"]
        j1, j0 = asof(ks, d), asof(ks, prev_kr)
        t["ndx_since"] = (US["NDX"][ks[j1]][3] / US["NDX"][ks[j0]][3] - 1) * 100 if j1 > j0 >= 0 else 0.0
        t["ndx5"] = us_ret("NDX", d, 5)
        jv = asof(vk, d)
        t["vix"], t["vix_chg"] = VX[vk[jv]], VX[vk[jv]] - VX[vk[jv - 1]]
        t["vix_chg5"] = VX[vk[jv]] - VX[vk[jv - 5]]
        jf = asof(fk, d)
        t["krw1"] = (FX[fk[jf]] / FX[fk[jf - 1]] - 1) * 100
        t["krw5"] = (FX[fk[jf]] / FX[fk[jf - 5]] - 1) * 100
        # 어긋남: 간격 − 기울기 × 간밤 나스닥100(기울기는 그해 앞의 해들로)
        if y not in beta_xy:
            xs = [(z["ndx_since"], z["gap"]) for z in out if z["y"] < y]
            if len(xs) >= 100:
                mx, my = st.mean(a for a, _ in xs), st.mean(b for _, b in xs)
                sxx = sum((a - mx) ** 2 for a, _ in xs)
                b1 = sum((a - mx) * (b - my) for a, b in xs) / sxx if sxx else 0.0
                beta_xy[y] = (b1, my - b1 * mx)
            else:
                beta_xy[y] = None
        bx = beta_xy[y]
        t["mis"] = (p["gap"] - (bx[0] * t["ndx_since"] + bx[1])) / v5 if bx else NAN
        # 전날 수급(확정값은 장 뒤) — 전날까지만
        t["f_person"], t["f_foreign"], t["f_inst"] = (zprev(FL, k, d) for k in range(3))
        t["fut_foreign"] = zprev(FU, 1, d)
        t["prog_nonarb"] = zprev(PG, 1, d)
        je = asof(ek, d)
        if je >= 5 and ek[je] == prev_kr and EF[ek[je]][3] > 0:
            e = EF[ek[je]]
            t["etf_foreign"], t["etf_inst"], t["etf_person"] = e[0] / e[3] * 100, e[1] / e[3] * 100, e[2] / e[3] * 100
            w5 = [EF[k] for k in ek[je - 4:je + 1]]
            t["etf_person5"] = sum(z[2] for z in w5) / max(1.0, sum(z[3] for z in w5)) * 100
        else:
            t["etf_foreign"] = t["etf_inst"] = t["etf_person"] = t["etf_person5"] = NAN
        # 코스닥 지수의 자리
        jk = asof(kd, d)
        kc = [K[kd[z]][3] for z in range(jk - 59, jk + 1)]
        t["kq_ma20"] = (kc[-1] / st.mean(kc[-20:]) - 1) * 100
        t["kq_ma60"] = (kc[-1] / st.mean(kc) - 1) * 100
        # 밤 B: 어제 장 끝에 샀는가(오늘 아침 시가 단일가에 판다) · 오늘 장 끝에 사는가
        def nb(day):
            j = bisect.bisect_left(kd, day)
            if j < 6 or j >= len(kd) or kd[j] != day:
                return False
            w = st.mean((K[z][1] - K[z][2]) / K[z][0] * 100 for z in kd[j - 5:j])
            vx = VX[vk[asof(vk, day)]]
            return (K[day][3] / K[kd[j - 1]][3] - 1) * 100 < -0.8 * w and vx >= 20
        t["nb_prev"] = int(nb(prev_kr))
        t["nb_today"] = int(nb(d))
        if i + 1 < len(L.d):
            no = L.B[L.d[i + 1]][0]
            t["night"] = (no * (1 - FEE / 100) / (c * (1 + (half(c) + 0.05) / 100) * (1 + FEE / 100)) - 1) * 100
        else:
            t["night"] = NAN
        out.append(t)
        if go:
            seq += 1
            last_go = (i, r)
        else:
            seq = 0
    return out


def main():
    R = build()
    os.makedirs(OUT, exist_ok=True)
    cols = list(R[0].keys())
    with open(os.path.join(OUT, "features.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for t in R:
            w.writerow(["" if (isinstance(t[c], float) and t[c] != t[c]) or t[c] is None else (round(t[c], 5) if isinstance(t[c], float) else t[c]) for c in cols])
    go = [t for t in R if t["go"]]
    print("날 %d(%s ~ %s), 산 날 %d" % (len(R), R[0]["d"], R[-1]["d"], len(go)))
    for y in sorted({t["y"] for t in R}):
        g = [t for t in go if t["y"] == y]
        if g:
            print(" %s 산 날 %3d 평균 %+.2f%% 이김 %2.0f%% 계좌 합 %+.1f%%" % (y, len(g), st.mean(t["ret"] for t in g), 100 * sum(t["ret"] > 0 for t in g) / len(g), sum(t["acct"] for t in g)))


if __name__ == "__main__":
    main()
