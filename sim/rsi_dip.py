#!/usr/bin/env python3
"""1분봉 RSI가 과매도(25 미만)일 때 분 단위로 나눠 사고, 반등하면 나눠 판다(§4-21). 사용자의 구상을 그대로 만든 '원안'과 고도화한 것들.

  사는 법  : mode "while" — RSI가 th 아래인 동안 1분마다 한 단위씩 산다(units 단위까지. gap을 주면 직전에 산 값보다 그만큼 % 더 내려왔을 때만).
             mode "cross" — 내리는 동안에는 안 사고, RSI가 th를 다시 위로 넘는 순간(반등 확인)에 per 단위를 산다.
  파는 법  : 사다리 [(RSI 값, 그때 들고 있는 것 중 파는 비율)]. RSI가 그 값을 위로 넘을 때 판다. 예 ((25, 1/3), (50, 1/2), (75, 1)) = 3분의 1씩 세 번.
             regime을 주면 추세에 따라 사다리를 바꾼다: 내리는 추세(ladder_dn)에서는 일찍 많이 팔고, 오르는 추세(ladder_up)에서는 늦게 판다.
               "vwap" 그날 평균가 위/아래, "open" 시가 위/아래, "m60" 60분 전보다 위/아래, "day" 날 고르기(밖에서 준 값)
  지키는 법: stop — 평균 산 값(stop_ref "first"면 그 묶음에서 처음 산 값)에서 하루 폭(vol5)의 그 배수만큼 빠지면 전부 판다. tmax — 처음 사고 그만큼(분) 지나도 한 번도 못 팔았으면 전부 판다.
             halt — 손절한 날은 더 사지 않는다. 장 끝 last분 전부터는 사지 않고, 남은 것은 장 끝에 전부 판다.
  고르는 법: enter — 어떤 흐름에서 난 과매도만 살지. "any" 전부, "open" 시가 위에서, "trend" 눌리기 전 한 시간이 오르고 있었을 때, "day" 오르는 쪽으로 고른 날만.
             deep — 그날 평균가보다 그만큼(%) 아래일 때만. drop — 최근 15분 고점에서 그만큼(%) 내렸을 때만. slow — 느린 RSI(70분)도 그 값 아래일 때만.
             tp — 첫 번째 팔기를 RSI가 아니라 '평균 산 값보다 그만큼(%) 위'일 때로 바꾼다(비용보다 큰 반등만 판다).
  돈       : 가진 돈을 units로 나눠 한 번에 한 단위씩 쓴다. 손익은 가진 돈 전체 대비 %. 살 때 한 칸 비싸게, 팔 때 한 칸 싸게, 수수료 왕복 0.03%.

사용(저장소 맨 위 폴더에서. 먼저 python -m sim.study_window table 로 collect/data/daytab.json을 만든다)
  python -m sim.rsi_dip                  코스닥150레버리지: 과매도 뒤의 흐름(먼저 잰 것)과, 원안 · 고도화한 것들의 성적(1분봉 256일)
  python -m sim.rsi_dip --code 122630    KODEX 레버리지
"""
import argparse
import math
import statistics

from . import ride as RD

TICK, FEE, NB = 5, 0.00015, 380
THIRDS = ((25, 1 / 3), (50, 1 / 2), (75, 1.0))
BASE = {"th": 25, "mode": "while", "units": 10, "per": 1, "gap": 0.0, "ladder": THIRDS, "regime": "none", "ladder_dn": ((25, 0.5), (50, 1.0)), "ladder_up": ((50, 1 / 3), (75, 1.0)),
        "stop": 0.0, "tmax": 0, "halt": True, "last": 30, "vmin": 0.0, "enter": "any", "deep": 0.0, "drop": 0.0, "tp": 0.0, "slow": 0.0, "stop_ref": "avg"}
G1 = {"regime": "m60", "stop": 0.5, "stop_ref": "first"}
VARIANTS = [
    ("원안: RSI 25 아래면 1분마다 사고, 25 · 50 · 75를 넘을 때 3분의 1씩 판다", {}),
    ("고도화 1 (추세별로 팔기 + 지키기): 내리는 추세면 25 · 50에서 다 팔고 오르는 추세면 50 · 75까지 든다. 처음 산 값에서 하루 폭의 절반 빠지면 손절하고 그날은 그만", dict(G1)),
    ("고도화 2 (깊은 과매도만): 1에 더해, 느린 RSI(70분)도 35 아래일 때만 사고, 직전에 산 값보다 0.3% 더 내려왔을 때만 더 산다", dict(G1, slow=35.0, gap=0.3)),
    ("고도화 3 (오르는 흐름 안의 눌림만): 1에 더해, 가격이 그날 시가 위에 있을 때 난 과매도만 산다", dict(G1, enter="open")),
    ("고도화 4 (반등 확인 뒤에 사기): 내리는 동안은 안 사고 RSI가 25를 다시 넘는 순간에 산다", dict(G1, mode="cross", per=5)),
]


def dip_day(g, fe, close, vol5, up_day=None, slow_rsi=None, **kw):
    """하루를 돌린다. g: ride.grid(), fe: ride.features()의 그날 값, close: 종가(동시호가), up_day: regime "day"일 때 그날이 오르는 쪽으로 고른 날인지.
    → {"pct", "buys", "sells", "wins", "losses", "stops", "used", "legs": [(분, "buy"|"sell", 값, 단위 수, 까닭)]}"""
    c = dict(BASE, **kw)
    O, H, Lo, C, V, vw = g
    rsi, _, vr = fe
    U = c["units"]
    sh = cost = realized = 0.0                    # 들고 있는 주식 수, 그 원가(수수료 포함), 실현 손익(단위 = 한 단위의 돈)
    used = 0.0                                    # 지금 들고 있는 단위 수
    legs, sold, pend = [], set(), []
    first_k, last_buy, halted, stops, peak_v, wins, losses, buys, sells, used_max = None, None, False, 0, 0.0, 0, 0, 0, 0, 0.0
    first_p = None                                # 이번 묶음에서 처음 산 값

    def do_sell(k, price, frac, why):
        nonlocal sh, cost, realized, used, wins, losses, sells, first_k
        s = sh * frac
        proceeds, cut = s * price * (1 - FEE), cost * frac
        realized += proceeds - cut
        wins += proceeds > cut
        losses += proceeds < cut
        sells += 1
        legs.append((k, "sell", price, round(used * frac, 3), why))
        sh, cost, used = sh - s, cost - cut, used * (1 - frac)
        if used < 1e-9:
            sh = cost = used = 0.0
            first_k = None

    for k in range(1, NB):
        for what, arg, why in pend:               # 앞 봉에서 정한 주문을 이 봉 시가에
            if what == "buy" and used + arg <= U + 1e-9:
                p = O[k] + TICK
                sh += arg / p
                cost += arg * (1 + FEE)
                used += arg
                used_max = max(used_max, used)
                buys += 1
                legs.append((k, "buy", p, arg, why))
                last_buy = p
                if first_k is None:
                    first_k, first_p = k, p
                sold = set()
            elif what == "sell" and used > 0:
                do_sell(k, O[k] - TICK, arg, why)
        pend = []
        if used > 0 and c["stop"]:
            ref = first_p if c["stop_ref"] == "first" and first_p else cost / (1 + FEE) / sh
            line = ref * (1 - c["stop"] * vol5 / 100)
            if Lo[k] <= line:
                do_sell(k, min(line, O[k]) - TICK, 1.0, "손절")
                stops += 1
                halted = halted or c["halt"]
                continue
        if k >= NB - 1:
            break
        low = rsi[k] < c["th"]
        peak_v = max(peak_v, vr[k]) if low else (peak_v if rsi[k] < 50 else 0.0)
        if used > 0:                              # 파는 쪽
            if c["regime"] == "none":
                lad = c["ladder"]
            else:
                up = {"vwap": C[k] >= vw[k], "open": C[k] >= O[0], "m60": C[k] >= C[max(0, k - 60)], "day": bool(up_day)}[c["regime"]]
                lad = c["ladder_up"] if up else c["ladder_dn"]
            for n_, (level, frac) in enumerate(lad):
                if level in sold:
                    continue
                if n_ == 0 and c["tp"]:           # 첫 번째 팔기를 값으로: 평균 산 값보다 tp% 위
                    if C[k] >= cost / (1 + FEE) / sh * (1 + c["tp"] / 100):
                        sold.add(level)
                        pend.append(("sell", frac, "+%g%%" % c["tp"]))
                elif rsi[k - 1] < level <= rsi[k]:
                    sold.add(level)
                    pend.append(("sell", frac, "RSI %d" % level))
            if c["tmax"] and first_k is not None and k - first_k >= c["tmax"] and not sold and not pend:
                pend.append(("sell", 1.0, "시간"))
        ok = {"any": True, "open": C[k] >= O[0], "trend": C[max(0, k - 10)] >= C[max(0, k - 70)], "day": bool(up_day)}[c["enter"]]
        if ok and c["deep"]:
            ok = C[k] <= vw[k] * (1 - c["deep"] / 100)
        if ok and c["drop"]:
            ok = C[k] <= max(H[max(0, k - 15):k + 1]) * (1 - c["drop"] / 100)
        if ok and c["slow"] and slow_rsi is not None:
            ok = slow_rsi[k] < c["slow"]
        if ok and not halted and k < NB - c["last"] and used < U - 1e-9 and not any(p[0] == "sell" for p in pend):
            if c["mode"] == "while":
                if low and (not c["gap"] or last_buy is None or used == 0 or C[k] <= last_buy * (1 - c["gap"] / 100)):
                    pend.append(("buy", min(c["per"], U - used), "RSI %d 아래" % c["th"]))
            elif rsi[k - 1] < c["th"] <= rsi[k] and peak_v >= c["vmin"]:
                pend.append(("buy", min(c["per"], U - used), "RSI %d 위로" % c["th"]))
    if used > 0:
        do_sell(NB, close, 1.0, "장 끝")
    return {"pct": realized / U * 100, "buys": buys, "sells": sells, "wins": wins, "losses": losses, "stops": stops, "used": used_max, "legs": legs}


def base_rates(days, G, FE, DLY, scope, th=25):
    """RSI가 th 아래로 처음 내려간 분(그 구간의 시작)에 샀다면 그 뒤 얼마였나. 그 구간이 얼마나 길고 얼마나 더 내렸나."""
    out = {"n": 0, "fwd": {5: [], 15: [], 30: [], 60: [], "장 끝": []}, "len": [], "mae": [], "back": []}
    for d in scope:
        O, H, Lo, C, V, vw = G[d]
        rsi = FE[d][0]
        k = 1
        while k < NB - 31:
            if rsi[k] < th <= rsi[k - 1]:
                p = O[k + 1] + TICK
                j = k
                while j < NB - 1 and rsi[j] < th:
                    j += 1
                out["n"] += 1
                out["len"].append(j - k)
                out["mae"].append((min(Lo[k + 1:]) / p - 1) * 100)
                out["back"].append(any(H[m] >= p * 1.003 for m in range(k + 2, NB)))
                for h in (5, 15, 30, 60):
                    if k + 1 + h < NB:
                        out["fwd"][h].append((C[k + h] / p - 1) * 100)
                out["fwd"]["장 끝"].append((DLY[d][3] / p - 1) * 100)
                k = j
            k += 1
    return out


def _t(x):
    return statistics.mean(x) / (statistics.stdev(x) / len(x) ** 0.5) if len(x) > 2 and statistics.stdev(x) > 0 else 0.0


def main():
    ap = argparse.ArgumentParser(description="1분봉 RSI 과매도에서 나눠 사고 반등에 나눠 판다")
    ap.add_argument("--code", default="233740")
    ap.add_argument("--start", default="20261101")
    a = ap.parse_args()
    tab, days, tv, G, FE = RD.load(a.code)
    DLY = RD.naver_daily(a.code)
    F, key = tab["F"], "B" if a.code == "233740" else "A"
    ix = {d: i for i, d in enumerate(tab["days"])}
    vol5 = {d: F[key + "_vol5"][ix[d]] for d in days}
    go = {d: F["B_pup2"][ix[d]] >= 0.434 and F["gap_diff"][ix[d]] >= -0.132 for d in days}
    slow = {d: v[0] for d, v in RD.features(days, G, n=70).items()}
    W = {d: d >= a.start for d in days}
    scopes = [("모든 날", days), ("하는 날(§4-16의 두 조건)", [d for d in days if go[d]]), ("쉬는 날", [d for d in days if not go[d]])]
    print("%s, 1분봉 %d일 (%s ~ %s)" % (a.code, len(days), days[0], days[-1]))
    print("\n먼저 잰 것: RSI가 25 아래로 처음 내려간 분에 샀다면(한 칸 비싸게 삼, 팔 때 비용은 빼기 전)")
    for name, sc in scopes:
        b = base_rates(days, G, FE, DLY, sc)
        print("  %-22s %4d번(하루 %.1f번) | 그 구간 길이 중앙값 %d분 | 뒤로 더 내린 폭 중앙값 %+.2f%% | +0.3%%까지 돌아온 비율 %.0f%% | " % (
            name, b["n"], b["n"] / len(sc), statistics.median(b["len"]), statistics.median(b["mae"]), sum(b["back"]) / len(b["back"]) * 100)
            + " · ".join("%s %+.2f%%(t=%+.1f)" % ("%d분 뒤" % h if h != "장 끝" else h, statistics.mean(v), _t(v)) for h, v in b["fwd"].items()))
    print("\n성적(가진 돈 대비 %%. 맞춘 기간 = %s부터 / 그 앞)" % a.start)
    for vname, kw in VARIANTS:
        print("\n" + vname)
        for name, sc in scopes:
            r = {d: dip_day(G[d], FE[d], DLY[d][3], vol5[d], up_day=go[d], slow_rsi=slow[d], **kw) for d in sc}
            w = [r[d]["pct"] for d in sc if W[d]]
            o = [r[d]["pct"] for d in sc if not W[d]]
            act = [d for d in sc if r[d]["buys"]]
            nb, ns = sum(r[d]["buys"] for d in sc), sum(r[d]["sells"] for d in sc)
            print("  %-22s 맞춘 기간 %+7.1f%% (최악 %+5.1f) | 그 앞 %+7.1f%% (최악 %+5.1f) | 한 날 %3d일, 이익 난 날 %2.0f%% | 매수 %4d · 매도 %4d (이익 %d · 손실 %d) · 손절 %d번" % (
                name, sum(w), min(w), sum(o), min(o), len(act), sum(r[d]["pct"] > 0 for d in act) / max(1, len(act)) * 100, nb, ns,
                sum(r[d]["wins"] for d in sc), sum(r[d]["losses"] for d in sc), sum(r[d]["stops"] for d in sc)))


if __name__ == "__main__":
    main()
