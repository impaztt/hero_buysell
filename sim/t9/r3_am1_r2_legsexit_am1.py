"""팀 9 셋째 바퀴 · am1 묶음 검증자의 독립 재계산: r2_legsexit_am1(사는 날 9:05에 사서 10:00에 파는 한 번짜리).

주문 없음 · 키움을 부르지 않음 · 읽기만. 얼린 스크립트(sim/t9/r2_legsexit_am1.py)와 그 갈래의 lib(sim/t9/r2_legsexit_lib.py)을
import하지 않는다. 시험대(sim.day_eval · sim.exit_study)와 반박 역할의 lib도 여기서는 부르지 않고(맞대기는 --check-buydays에서만),
규칙 글(collect/data/team9/r3/am1_brief.md)만 보고 원자료에서 다시 짰다.

규칙 글(얼린 값 09:05 · 10:00):
  사는 날 · 넣는 돈 w = 지금 규칙 그대로(pup2 ≥ a 또는 간격 ÷ vol5 ≥ g, a · g는 rethink.json의 그해 값. w = min(1, 앞 2년 vol5 가운데 값 ÷ 오늘 vol5)).
  사는 값 = 09:05 또는 그 앞에 끝난 마지막 1분봉의 종가 + 한 칸.  파는 값 = 10:00 또는 그 앞에 끝난 마지막 1분봉의 종가 − 한 칸.
  (1분봉의 시각은 시작 분이다: 0904 봉 = 9:04:00 ~ 9:04:59 → '09:05까지 끝난 봉'은 시작 < 0905.)
  수수료 한쪽 0.015%. 손익 = w × 넣은 돈 대비 %(계좌 대비 %).
  09:05까지 끝난 봉이 없는 날(늦게 여는 날)은 지금 규칙 그대로. 1분봉 파일에 없는 날은 빼고 센다.
  base = 지금 규칙: px = 일봉 시가 × (1 + (0.027 × vol5 + 호가 반 칸)%)에 사서 일봉 종가(종가 단일가)에 판다.

잠금: 파일을 읽을 때 날짜로 자른다(읽은 뒤에 거르지 않는다).
  --period find  2025-12-01 ~ 2026-06-30(찾는 기간)      --period lock  2026-07-01 ~ 2026-12-24(잠근 기간)

  python3 -m sim.t9.r3_am1_r2_legsexit_am1 --period find --compare collect/data/team9/r2_legsexit/I_am1_233740.csv
  python3 -m sim.t9.r3_am1_r2_legsexit_am1 --period lock --out collect/data/team9/r3/r2_legsexit_am1_lock.csv --full
"""
import argparse
import csv
import json
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(os.path.dirname(HERE)), "collect", "data")
PERIODS = {"find": ("20251201", "20260630"), "lock": ("20260701", "20261224")}
FEE, SLIP_K, MIN_AMT = 0.015, 0.027, 10.0
BUY_T, SELL_T = "0905", "1000"          # 얼린 값


def tick(p):
    return 5 if p >= 2000 else 1


def ret(buy, sell, fee=FEE):
    """buy에 사서 sell에 판 손익 %(수수료 양쪽)."""
    return (sell * (1 - fee / 100) / (buy * (1 + fee / 100)) - 1) * 100


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def tstat(xs):
    if len(xs) < 3:
        return 0.0
    sd = st.stdev(xs)
    return mean(xs) / (sd / math.sqrt(len(xs))) if sd > 0 else 0.0


def mdd(xs):
    peak = cum = worst = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


# ---------------------------------------------------------------- 원자료 읽기(날짜로 자른다)
def read_daily(code, hi):
    rows = []
    with open(os.path.join(DATA, "etf", code + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] > hi:
                continue
            o, c = float(r["o"] or 0), float(r["c"] or 0)
            if o > 0 and c > 0:
                rows.append((r["date"], o, float(r["h"]), float(r["l"]), c, float(r["v"] or 0)))
    rows.sort()
    return rows


def read_min(code, lo, hi):
    """{날: [(시작 HHMM, 시, 고, 저, 종, 량)]} — 실제 값(일봉에 맞추지 않음)."""
    out = {}
    with open(os.path.join(DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["tm"][:8]
            if d < lo or d > hi:
                continue
            out.setdefault(d, []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
    return {d: sorted(b) for d, b in out.items()}


# ---------------------------------------------------------------- 사는 날 · 넣는 돈 · 산 값(지금 규칙)
def buy_days(code, lo, hi, frac=1.0, slip_mult=1.0):
    """[{d, o, c, v5, w, px}] — 지금 규칙이 산 날. slip_mult 2면 늦게 사는 비용 · 호가 반 칸을 두 배."""
    D = read_daily(code, hi)
    pup = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    rng, val, v5s = [], [], {}
    out = []
    for (d, o, h, l, c, v) in D:
        v5 = mean(rng[-5:]) if len(rng) >= 3 else None
        amt = mean(val[-20:]) if len(val) >= 5 else None
        if v5 is not None:
            v5s[d] = v5
        rng.append((h - l) / o * 100)
        val.append(c * v / 1e8)
        if not (lo <= d <= hi):
            continue
        P, pl = pup.get(d), plan.get(d[:4])
        if not P or P.get("pup2") is None or pl is None:
            continue
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if not (P["pup2"] >= pl["a"] or gz >= pl["g"]):
            continue
        if amt is None or amt < MIN_AMT:
            continue
        y = d[:4]
        prev = [x for dd, x in v5s.items() if str(int(y) - 2) <= dd[:4] < y]
        if len(prev) < 300:
            raise SystemExit("%s: 앞 2년 vol5가 %d일뿐이다(이 재계산은 일봉이 긴 종목만 다룬다)" % (code, len(prev)))
        vv = v5 or 3.0
        w = frac * min(1.0, st.median(prev) / vv)
        px = o * (1 + slip_mult * (SLIP_K * vv + 0.5 * tick(o) / o * 100) / 100)
        out.append({"d": d, "o": o, "c": c, "v5": vv, "w": w, "px": px, "leg": ("P" if P["pup2"] >= pl["a"] else "") + ("G" if gz >= pl["g"] else "")})
    return out


def at(bars, hhmm):
    """hhmm 또는 그 앞에 끝난 마지막 봉의 종가(시작 < hhmm). 없으면 None."""
    last = None
    for b in bars:
        if b[0] < hhmm:
            last = b
        else:
            break
    return last[4] if last else None


# ---------------------------------------------------------------- 후보
def run(code, lo, hi, buy_t=BUY_T, sell_t=SELL_T, frac=1.0, cost=1):
    """→ 날마다 [{d, base, cand, same(9시 1분 px에 사서 sell_t에 팖), w, …}] — 모두 계좌 대비 %. cost 2면 수수료 · 늦게 사는 비용 · 호가 모두 두 배."""
    G = buy_days(code, lo, hi, frac, slip_mult=cost)
    M = read_min(code, lo, hi)
    fee = FEE * cost
    rows = []
    for g in G:
        bars = M.get(g["d"])
        if not bars:                                    # 1분봉 파일에 없는 날은 빼고 센다
            continue
        k = g["o"] / bars[0][1]                         # 일봉(고친 값) ÷ 1분봉(실제 값). 233740 · 122630은 1
        base = g["w"] * ret(g["px"], g["c"], fee)
        pb, ps = at(bars, buy_t), at(bars, sell_t)
        p01 = at(bars, "0901")
        if pb is None or ps is None:                    # 늦게 여는 날: 지금 규칙 그대로
            rows.append({"d": g["d"], "base": base, "cand": base, "same": base, "w": g["w"], "late": True, "k": k, "leg": g["leg"],
                         "nbars": len(bars), "first": bars[0][0]})
            continue
        buy, sell = pb + cost * tick(pb), ps - cost * tick(ps)
        cand = g["w"] * ret(buy, sell, fee)
        same = g["w"] * ret(g["px"] / k, sell, fee)     # 같은 돈 기준선: 9시 1분 px(실제 값 단위)에 사서 같은 값에 팖
        close_act = g["c"] / k
        rows.append({"d": g["d"], "base": base, "cand": cand, "same": same, "w": g["w"], "late": False, "k": k, "leg": g["leg"],
                     "pb": pb, "ps": ps, "first": bars[0][0], "o_act": bars[0][1],
                     "nbars": len(bars), "npre": sum(b[0] < buy_t for b in bars), "nmid": sum(buy_t <= b[0] < sell_t for b in bars),
                     "seg_o_0901": (p01 / bars[0][1] - 1) * 100 if p01 else None,
                     "seg_0901_buy": (pb / p01 - 1) * 100 if p01 else None,
                     "seg_buy_sell": (ps / pb - 1) * 100, "seg_sell_close": (close_act / ps - 1) * 100,
                     "px_act": g["px"] / k})
    return rows


def hour_same(code, lo, hi, frac=1.0):
    """1시간봉(실제 값, 9시 봉의 종가 = 10:00의 값)으로 '9시 1분 px에 사서 10:00 − 한 칸에 팖' 대 지금 규칙. 9:05 매수는 1시간봉으로 못 잰다."""
    G = buy_days(code, lo, hi, frac)
    H = {}
    with open(os.path.join(DATA, "newinfo", "hour", code + ".csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if lo <= r["date"] <= hi and r["time"] < "1500":
                H.setdefault(r["date"], []).append((r["time"], float(r["open"]), float(r["close"])))
    rows = []
    for g in G:
        B = sorted(H.get(g["d"], []))
        if not B or B[0][0] != "0900":                  # 9시 봉이 없는 날(늦게 여는 날 · 자료 없음)은 뺀다
            continue
        k = g["o"] / B[0][1]
        p10 = B[0][2]
        rows.append({"d": g["d"], "base": g["w"] * ret(g["px"], g["c"]), "same": g["w"] * ret(g["px"] / k, p10 - tick(p10))})
    return rows


def summ(xs):
    h = len(xs) // 2
    return {"n": len(xs), "sum": sum(xs), "mean": mean(xs), "t": tstat(xs), "mdd": mdd(xs), "worst": min(xs) if xs else 0.0,
            "sd": st.stdev(xs) if len(xs) > 1 else 0.0, "half": (sum(xs[:h]), sum(xs[h:])), "win": sum(x > 0 for x in xs)}


def boot(R, n=10000, seed=0):
    """날을 다시 뽑아(1만 번) 덜 잃는 쪽 선이 얼마나 자주 채워지는지: 합 ≥ 90% · 한 번 평균 > 0 · 폭이 줆 · 가장 나쁜 날이 줆."""
    import random
    rnd = random.Random(seed)
    m = len(R)
    c90 = cpos = cm = cw = call = 0
    for _ in range(n):
        S = sorted(rnd.randrange(m) for _ in range(m))          # 날의 차례는 그대로 둔다(폭을 재려고)
        b, c = [R[i]["base"] for i in S], [R[i]["cand"] for i in S]
        sb, sc = sum(b), sum(c)
        k90 = sc >= 0.9 * sb if sb > 0 else sc >= sb
        kpos = sc > 0
        km, kw = mdd(c) > mdd(b), min(c) > min(b)
        c90 += k90; cpos += kpos; cm += km; cw += kw
        call += k90 and kpos and (km or kw)
    return {"p90": c90 / n, "ppos": cpos / n, "pmdd": cm / n, "pworst": cw / n, "pall": call / n}


def line(name, s):
    return "  %-34s %3d일 합 %+7.2f%% · 한 번 평균 %+.3f%%(t %+.2f) · 이익 %d일 · 폭 %+.2f · 가장 나쁜 날 %+.2f · 하루 흔들림 %.2f · 앞/뒤 %+.2f / %+.2f · 합÷폭 %s" % (
        name, s["n"], s["sum"], s["mean"], s["t"], s["win"], s["mdd"], s["worst"], s["sd"], s["half"][0], s["half"][1],
        ("%.1f" % (s["sum"] / -s["mdd"])) if s["mdd"] < 0 else "–")


def report(code, lo, hi, full=False, split=None):
    R = run(code, lo, hi)
    if not R:
        print("  (사는 날 없음)")
        return R
    print("[%s] %s ~ %s · 사는 날 %d일(1분봉 있는 날만) · 늦게 여는 날 %d일 · 일봉÷1분봉 비 %.4f ~ %.4f" % (
        code, R[0]["d"], R[-1]["d"], len(R), sum(r["late"] for r in R), min(r["k"] for r in R), max(r["k"] for r in R)))
    parts = [("전체", R)]
    if split:
        parts += [("~" + split, [r for r in R if r["d"] <= split]), (split + "~", [r for r in R if r["d"] > split])]
    for nm, RR in parts:
        if not RR:
            continue
        b, c, s = summ([r["base"] for r in RR]), summ([r["cand"] for r in RR]), summ([r["same"] for r in RR])
        print(" <%s>" % nm)
        print(line("지금 규칙(9시 1분 px → 종가)", b))
        print(line("후보(9:05 + 한 칸 → 10:00 − 한 칸)", c))
        print(line("같은 돈 기준선(9시 1분 px → 10:00)", s))
        d = [r["cand"] - r["base"] for r in RR]
        print("  차이(후보 − 지금) %+.2f%%p(날 단위 t %+.2f) · 합의 비율 %s · 사는 시각의 몫(9:05 대 9시 1분) %+.2f%%p · 파는 시각의 몫(10:00 대 종가) %+.2f%%p" % (
            sum(d), tstat(d), ("%.0f%%" % (100 * c["sum"] / b["sum"])) if b["sum"] > 0 else "기준 합이 0 이하(비율 뜻 없음)",
            c["sum"] - s["sum"], s["sum"] - b["sum"]))
        bt = boot(RR)
        print("  날을 다시 뽑으면(1만 번): 합 ≥ 지금 규칙의 90%% %.0f%% · 후보 합 > 0 %.0f%% · 폭이 줆 %.0f%% · 가장 나쁜 날이 줆 %.0f%% · 덜 잃는 쪽 선을 모두 채움 %.0f%%" % (
            100 * bt["p90"], 100 * bt["ppos"], 100 * bt["pmdd"], 100 * bt["pworst"], 100 * bt["pall"]))
    if full:
        N = [r for r in R if not r["late"]]
        for key, nm in (("seg_o_0901", "시가 → 9:01"), ("seg_0901_buy", "9:01 → 9:05"), ("seg_buy_sell", "9:05 → 10:00"), ("seg_sell_close", "10:00 → 종가")):
            xs = [r[key] for r in N if r[key] is not None]
            print("  값의 움직임(넣는 돈 · 비용 없이) %-14s %d일 평균 %+.3f%%(t %+.2f) · 오른 날 %d" % (nm, len(xs), mean(xs), tstat(xs), sum(x > 0 for x in xs)))
        print("  날마다: d · 다리 · w · 첫 봉 · 9:05 값 · 10:00 값 · base · cand · same")
        for r in R:
            if r["late"]:
                print("   %s %-2s w %.2f 늦게 여는 날(첫 봉 %s, 봉 %d개) → 지금 규칙 그대로 base %+.3f" % (r["d"], r["leg"], r["w"], r["first"], r["nbars"], r["base"]))
            else:
                flag = ""
                if r["nbars"] < 300:
                    flag += " [봉 %d개 < 300: 시험대의 min_paths는 이 날을 뺀다]" % r["nbars"]
                if r["npre"] <= 1 and r["first"] != "0900":
                    flag += " [9:05까지 끝난 봉이 첫 봉뿐: 얼린 스크립트는 지금 규칙 그대로로 둔다]"
                print("   %s %-2s w %.2f %s %7.0f %7.0f  base %+7.3f  cand %+7.3f  same %+7.3f%s" % (
                    r["d"], r["leg"], r["w"], r["first"], r["pb"], r["ps"], r["base"], r["cand"], r["same"], flag))
    return R


def grid(code, lo, hi, cost=1, frac=1.0):
    """값 흔들기: 사는 시각 × 파는 시각. 전부 낸다(고르지 않는다)."""
    out = []
    for bt, st_ in (("0905", "1000"), ("0904", "1000"), ("0906", "1000"), ("0905", "0959"), ("0905", "1001"),
                    ("0903", "1000"), ("0910", "1000"), ("0905", "0955"), ("0905", "1005"), ("0905", "0950"), ("0905", "1010"),
                    ("0905", "1030"), ("0915", "1000"), ("0915", "1030"), ("0930", "1000"), ("0930", "1030")):
        R = run(code, lo, hi, bt, st_, frac, cost)
        b, c = summ([r["base"] for r in R]), summ([r["cand"] for r in R])
        out.append((bt, st_, b, c))
    return out


def show_grid(title, G):
    print(title)
    for bt, st_, b, c in G:
        ok = c["sum"] >= 0.9 * b["sum"] if b["sum"] > 0 else c["sum"] >= b["sum"]
        print("  %s:%s → %s:%s  후보 %+7.2f%%(한 번 평균 t %+.2f, 폭 %+.2f, 가장 나쁜 날 %+.2f) 대 지금 %+7.2f%%(폭 %+.2f, %+.2f) · 차이 %+.2f%%p · 90%% 선 %s · 한 번 평균 > 0 %s" % (
            bt[:2], bt[2:], st_[:2], st_[2:], c["sum"], c["t"], c["mdd"], c["worst"], b["sum"], b["mdd"], b["worst"], c["sum"] - b["sum"],
            "채움" if ok else "못 채움", "예" if c["mean"] > 0 else "아니오"))


def compare(R, path):
    F = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            F[r["d"]] = (float(r["base"]), float(r["cand"]))
    mine = {r["d"]: (r["base"], r["cand"]) for r in R}
    both = sorted(set(F) & set(mine))
    print("맞대기 %s: 얼린 쪽 %d일 · 내 쪽 %d일 · 겹침 %d일 · 얼린 쪽에만 %s · 내 쪽에만 %s" % (
        path, len(F), len(mine), len(both), sorted(set(F) - set(mine)), sorted(set(mine) - set(F))))
    if not both:
        return None
    db = max(both, key=lambda d: abs(F[d][0] - mine[d][0]))
    dc = max(both, key=lambda d: abs(F[d][1] - mine[d][1]))
    print("  가장 큰 차이: base %.5f%%p(%s) · cand %.5f%%p(%s) · 합 얼린 쪽 base %+.2f cand %+.2f / 내 쪽 base %+.2f cand %+.2f" % (
        abs(F[db][0] - mine[db][0]), db, abs(F[dc][1] - mine[dc][1]), dc,
        sum(F[d][0] for d in both), sum(F[d][1] for d in both), sum(mine[d][0] for d in both), sum(mine[d][1] for d in both)))
    bad = [d for d in both if abs(F[d][0] - mine[d][0]) > 0.05 or abs(F[d][1] - mine[d][1]) > 0.05]
    for d in bad:
        print("   0.05%%p 넘게 다른 날 %s: 얼린 쪽 base %+.4f cand %+.4f / 내 쪽 base %+.4f cand %+.4f" % (d, F[d][0], F[d][1], mine[d][0], mine[d][1]))
    return max(abs(F[db][0] - mine[db][0]), abs(F[dc][1] - mine[dc][1]))


def check_buydays(code, lo, hi):
    """내 사는 날 · w · px를 반박 역할의 lib(sim/t9/r2_critic_lib.py)과 맞댄다(읽기만)."""
    from sim.t9 import r2_critic_lib as CL
    mine = {g["d"]: g for g in buy_days(code, lo, hi)}
    E = CL.Etf(code, lock=hi)
    theirs = {g["d"]: g for g in CL.buy_days(E, a=lo, b=hi)}
    both = sorted(set(mine) & set(theirs))
    print("사는 날 맞대기 %s %s~%s: 내 쪽 %d일 · 반박 lib %d일 · 겹침 %d일 · w 가장 큰 차이 %.2e · px 가장 큰 차이 %.2e" % (
        code, lo, hi, len(mine), len(theirs), len(both),
        max([abs(mine[d]["w"] - theirs[d]["w"]) for d in both] or [0]), max([abs(mine[d]["px"] - theirs[d]["px"]) for d in both] or [0])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", choices=sorted(PERIODS))
    ap.add_argument("--hour", nargs=2, metavar=("FROM", "TO"), help="1시간봉으로 '9시 1분 → 10:00' 대 종가(옛 기간 확인)")
    ap.add_argument("--code", default="233740")
    ap.add_argument("--frac", type=float, default=1.0)
    ap.add_argument("--out", help="d,base,cand(계좌 대비 %)를 쓸 파일")
    ap.add_argument("--compare", help="얼린 쪽의 날마다 값 파일")
    ap.add_argument("--full", action="store_true", help="날마다 · 값의 움직임 · 값 흔들기 · 비용 두 배 · 다른 종목")
    ap.add_argument("--split")
    ap.add_argument("--check-buydays", action="store_true")
    a = ap.parse_args()
    if a.hour:
        for code in (a.code, "233160", "229200", "122630"):
            R = hour_same(code, a.hour[0], a.hour[1])
            if not R:
                print("[%s] 1시간봉 사는 날 없음" % code)
                continue
            print("[%s] 1시간봉 %s ~ %s" % (code, R[0]["d"], R[-1]["d"]))
            print(line("지금 규칙(9시 1분 px → 종가)", summ([r["base"] for r in R])))
            print(line("9시 1분 px → 10:00 − 한 칸", summ([r["same"] for r in R])))
            d = [r["same"] - r["base"] for r in R]
            print("  파는 시각의 몫(10:00 대 종가) %+.2f%%p(날 단위 t %+.2f)" % (sum(d), tstat(d)))
        return 0
    if not a.period:
        ap.error("--period 또는 --hour")
    lo, hi = PERIODS[a.period]
    if a.check_buydays:
        for code in (a.code, "233160", "229200", "122630"):
            check_buydays(code, lo, hi)
        return 0
    R = report(a.code, lo, hi, a.full, a.split)
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for r in R:
                w.writerow([r["d"], "%.6f" % r["base"], "%.6f" % r["cand"]])
        print("쓴 파일:", a.out)
    if a.compare:
        compare(R, a.compare)
    if a.full:
        show_grid("\n값 흔들기(%s, 비용 그대로) — 첫 줄이 얼린 값" % a.code, grid(a.code, lo, hi))
        show_grid("\n비용 두 배(수수료 · 늦게 사는 비용 · 호가 모두, %s)" % a.code, grid(a.code, lo, hi, cost=2)[:1])
        for code in ("233160", "229200", "122630"):
            print()
            report(code, lo, hi, False, a.split)
            show_grid("  비용 두 배(%s)" % code, grid(code, lo, hi, cost=2)[:1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
