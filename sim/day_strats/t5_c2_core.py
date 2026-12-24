"""팀 5 · c2(노는 돈의 자산 나누기) 공통 계산기. 신호가 아니라 배분이다. 주문 없음.

지금 추천의 낮 층(퇴직연금 229200 70% × vw / 일반 233740 100% × vw)은 그대로 두고, 그 층이 쓰지 않는 돈을 다음처럼 둔다.
  keep     늘 CD금리 ETF에 두는 몫(하는 날에도 팔지 않음). 퇴직연금 0.3
  risk     {종목: 계좌에 견준 비율} 미국 S&P500(360750) · 금 현물(411060) 원화 ETF. 고정 비중, 분기마다 첫 거래일 장 끝에 다시 맞춤
  rest_cd  True면 그래도 남는 현금을 모두 CD금리 ETF에
비켜 주기: 하는 날 9시 1분에 (낮 층이 살 비율 − 비어 있는 자리)만큼만 판다. 위험자산 한도(cap: 퇴직연금 0.7, 일반 1.0) 때문에 모자란 만큼은 risk에서 비율대로, 현금이 모자란 만큼은 rest_cd에서.
  판 것은 그날 장 끝이 아니라 다음 거래일 시가 단일가에 되산다(하룻밤 기대 수익 약 0.03%보다 장 끝 매수 + 낮 층을 일찍 파는 비용 약 0.14%가 크다).
일반 계좌의 밤 층 B가 걸린 장 끝에는 현금이 모자란 만큼 risk를 장 끝에 팔고 다음 날 시가에 되산다.
비용(한쪽): 9시 1분에 파는 값 0.05%, 장 끝 0.0675%, 시가 단일가 0, CD ETF 9시 1분 0.01%, 수수료 0.015%. k=2면 모두 두 배(낮 층 · 밤 층도 두 배 비용으로 다시 계산).
세금(일반): risk를 팔아 이익이 날 때마다 이익의 15.4%, 손실과 상계하지 않음. 끝에 안 판 이익에는 매기지 않는다(보통 0.1% 안).
"""
import json
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
from sim import t5lib as T  # noqa: E402

if T.ROLE != "verify":
    os.environ["DAY_EVAL_LOCK"] = "20250630"
SPX, GOLD, CDETF = "360750", "411060", "357870"
SO, SC, SCD, FE = 0.05, 0.0675, 0.01, 0.015
_L = {}


def legs(acc, k=1.0):
    """지금 추천의 낮 층 · 밤 층 거래 → ({날: (비율, 손익 %)} 낮, 밤, 날 목록). sim.day_eval로 그 자리에서 계산(a · g는 rethink.json)."""
    key = (acc, k)
    if key not in _L:
        from sim.day_eval import load_data, load_strat, run
        if "D" not in _L:
            _L["D"] = load_data()
        f, p = ("t4_final_pen.py", {"nb_k": 99, "clv": 0, "keep": 0}) if acc == "pen" else ("t4_final.py", {"clv": 0})
        m = load_strat(os.path.join(HERE, f))
        rows, lg, _ = run(m.make(dict(m.PARAMS, **p)), _L["D"], acc, "20220101", "99999999", k)
        g = lambda t: {x["d0"]: (x["w"], x["ret"]) for x in lg if x["tag"] == t}
        _L[key] = (g("cal2"), g("nb"), [r[0] for r in rows])
    return _L[key]


def moves(code, days):
    """{날: (전날 종가 → 시가, 시가 → 종가)}. 거래가 없는 날은 0."""
    D, last, o = {r[0]: r for r in T.etfday(code)}, None, {}
    for d in sorted(set(D) | set(days)):
        if d in D:
            o[d] = ((D[d][1] / last - 1) if last else 0.0, D[d][4] / D[d][1] - 1)
            last = D[d][4]
        else:
            o[d] = (0.0, 0.0)
    return o


def daily(acc="pen", keep=0.3, risk=None, rest_cd=True, k=1.0, a="20220101", b="99999999", info=None):
    """→ {날: 계좌 손익 %}"""
    risk = dict(risk or {})
    day, night, days = legs(acc, k)
    days = [d for d in days if a <= d <= b]
    cap, tax = (0.7, 0.0) if acc == "pen" else (1.0, 0.154)
    M = {c: moves(c, days) for c in set(risk) | {CDETF}}
    v, bs, cash, kp, rc = {c: 0.0 for c in risk}, {c: 0.0 for c in risk}, 1.0, 0.0, 0.0      # 산 것의 값, 산 값, 현금, 늘 드는 CD, 남는 돈 CD
    E0, out, nb, pend, pq = 1.0, {}, None, False, None
    inf = {"cost": 0.0, "tax": 0.0, "moved": 0.0, "busy": 0.0}

    def sell(c, amt, cost):
        nonlocal cash
        amt = min(amt, v[c])
        if amt <= 1e-12:
            return
        f, got = amt / v[c], amt * (1 - k * cost / 100)
        t = max(0.0, got - bs[c] * f) * tax
        bs[c] *= 1 - f
        v[c] -= amt
        cash += got - t
        inf["tax"] += t / E0
        inf["cost"] += amt * k * cost / 100 / E0

    def buy(c, amt, cost):
        nonlocal cash
        amt = min(amt, cash)
        if amt <= 1e-12:
            return
        v[c] += amt * (1 - k * cost / 100)
        bs[c] += amt
        cash -= amt
        inf["cost"] += amt * k * cost / 100 / E0

    for n, d in enumerate(days):
        for c in v:
            v[c] *= 1 + M[c][d][0]
        g = (1 + M[CDETF][d][0]) * (1 + M[CDETF][d][1])
        kp, rc = kp * g, rc * g
        if nb:
            cash += nb[0] * (1 + nb[1] / 100)
            nb = None
        E = cash + sum(v.values()) + kp + rc
        # 시가 단일가: 첫날 채우기 · 어제 비켜 준 것 되사기
        if n == 0 and keep:
            kp = keep * E * (1 - k * FE / 100)
            cash -= keep * E
        if n == 0 or pend:
            for c, w in risk.items():
                buy(c, w * E - v[c], FE)
            pend = False
        if rest_cd and cash > 0.02 * E:
            rc += cash * (1 - k * FE / 100)
            inf["cost"] += cash * k * FE / 100 / E
            cash = 0.0
        # 9시 1분: 낮 층
        w, r = day.get(d, (0.0, 0.0))
        if w > 0:
            need = w * E - max(0.0, min(cash + rc, cap * E - sum(v.values())))
            if need > 0.02 * E and v:
                s = sum(v.values())
                for c in v:
                    sell(c, need * v[c] / s, SO + FE)
                inf["moved"] += need / E
                pend = True
            x = w * E
            if rc > 0 and x > cash:
                z = min(rc, (x - cash) / (1 - k * (SCD + FE) / 100))
                rc -= z
                cash += z * (1 - k * (SCD + FE) / 100)
                inf["cost"] += z * k * (SCD + FE) / 100 / E
            x = min(x, cash, max(0.0, cap * E - sum(v.values())))
            cash += x * r / 100
        for c in v:
            v[c] *= 1 + M[c][d][1]
        E = cash + sum(v.values()) + kp + rc
        # 장 끝: 분기마다 다시 맞추기
        q = d[:4] + str((int(d[4:6]) - 1) // 3)
        if pq and q != pq and not pend:
            for c, w in risk.items():
                sell(c, v[c] - w * E, SC + FE)
            for c, w in risk.items():
                z = w * E - v[c]
                if z > cash and rc > 0:
                    y = min(rc, z - cash)
                    rc -= y
                    cash += y * (1 - k * (SCD + FE) / 100)
                buy(c, z, SC + FE)
            z = keep * E - kp
            if keep and abs(z) > 0.002 * E:
                if z > 0:
                    y = min(rc, z)
                    rc, kp, z = rc - y, kp + y, z - y          # 같은 CD ETF라 이름만 옮긴다
                    y = min(cash, z)
                    cash, kp = cash - y, kp + y * (1 - k * FE / 100)
                else:
                    kp += z
                    rc -= z
        pq = q
        # 장 끝: 밤 층(일반)
        if d in night:
            w, r = night[d]
            x = w * E
            s = sum(v.values())
            if x > cash + rc and s > 0:
                for c in v:
                    sell(c, (x - cash - rc) * v[c] / s, SC + FE)
                pend = True
            if x > cash and rc > 0:
                y = min(rc, x - cash)
                rc -= y
                cash += y * (1 - k * (SCD + FE) / 100)
            x = min(x, cash)
            cash -= x
            nb = (x, r)
        E = cash + sum(v.values()) + kp + rc + (nb[0] if nb else 0.0)
        out[d] = (E / E0 - 1) * 100
        E0 = E
        inf["busy"] += max((sum(v.values()) + kp + rc) / E, 0) / len(days)
    if info is not None:
        y = len(days) / 245
        info.update({"cost": inf["cost"] / y * 100, "tax": inf["tax"] / y * 100, "moved": inf["moved"] / y, "busy": inf["busy"]})
    return out


def stat(R, a="0", b="9"):
    r = [x for d, x in sorted(R.items()) if a <= d <= b]
    if len(r) < 10:
        return None
    e = p = 1.0
    m = 0.0
    for x in r:
        e *= 1 + x / 100
        p = max(p, e)
        m = min(m, e / p - 1)
    return {"합": (e - 1) * 100, "1년": (e ** (245 / len(r)) - 1) * 100, "폭": m * 100, "출렁": st.pstdev(r) * math.sqrt(245), "최악일": min(r)}


def report(fn, acc, keep0):
    """기준선(지금 추천)과 나란히: 해마다 · 앞(2022-01 ~ 2025-06) · 뒤(2025-07 ~) · 비용 두 배 · 좋은 날 빼기."""
    for k in (1.0, 2.0):
        inf = {}
        A, B = daily(acc, keep0, None, False, k), fn(k=k, info=inf)
        ds = sorted(B)
        print("\n비용 ×%d  %s ~ %s · 1년 비용 %.2f%% · 세금 %.2f%% · 비켜 준 몫 %.1f번어치 · 장 끝에 일하는 돈 평균 %.0f%%" % (k, ds[0], ds[-1], inf["cost"], inf["tax"], inf["moved"], inf["busy"] * 100))
        for nm, a, b in [(y, y + "0101", y + "1231") for y in sorted({d[:4] for d in ds})] + [("앞", "20220101", "20250630"), ("뒤", "20250701", "99999999"), ("전체", "0", "9")]:
            x, y = stat(A, a, b), stat(B, a, b)
            if x and y:
                e = [B[d] - A[d] for d in ds if a <= d <= b]
                print("  %-5s 지금 %+6.1f%%(1년 %+5.1f 폭 %5.1f) → %+6.1f%%(1년 %+5.1f 폭 %5.1f 최악일 %.1f) · 차이 합 %+5.1f%%p t %+.1f 좋은 3일 빼면 %+.1f 10일 %+.1f" % (
                    nm, x["합"], x["1년"], x["폭"], y["합"], y["1년"], y["폭"], y["최악일"], sum(e), st.mean(e) / (st.pstdev(e) or 1e-9) * math.sqrt(len(e)), sum(sorted(e)[:-3]), sum(sorted(e)[:-10])))
    B0 = T.base("pen" if acc == "pen" else "gen")
    print("\n기준선 확인: 이 계산기의 지금 추천과 base.json의 하루 차이 가장 큰 값 %.4f%%p" % max(abs(v - B0[d]) for d, v in daily(acc, keep0, None, False).items() if d in B0))
