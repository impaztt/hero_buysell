"""팀 5 정리(2026-12-22) — 살아남은 것만 합친 구성. 주문 없음. 사고파는 판단(언제 사는가)은 지금 추천과 같고, 노는 돈을 쓰는 법만 바꿨다.

  일반 gen       낮  233740을 출렁임 비율(vw)만큼 9시 1분쯤 사서 종가 단일가에 판다(지금 그대로)
                 밤 B 코스닥 급락(−0.8 × 직전 5일 폭) · 앞날 VIX ≥ 20 → 장 끝에 233740 0.75 × vw(지금 0.5) → 다음 날 시가 단일가
  퇴직연금 pen   낮  229200 0.7 × vw(지금 그대로)
                 밤 B 같은 신호 → 229200 0.5 × vw(지금 0)
                 CD  쓰지 않는 돈을 모두 CD금리 ETF에(지금은 30%만). 계좌 수수료 · 대기 현금 이자를 확인한 뒤에만 켠다(rest=False면 끔)
밤 B의 몫을 키운 것은 신호가 아니라 크기다. 밤에는 손절할 수 없다(233740이 −13%면 일반 약 −10%, 퇴직연금 약 −3%).
넣지 않은 것: 밤 U · 2차전지 오후 · 장 끝 20분 · 연말 창 등(팀 5에서 '새 날로 지켜봄'), 공포 뒤 들기, 미국 주식 · 금 배분.

성적(2022-01-03 ~ 2026-12-21, 비용 뺌): 일반 +338.5 → +415.4%(폭 −8.9 → −8.5), 퇴직연금 +55.1 → +81.3%(CD 30%만) → +89.9%(모두 CD). 2008 ~ 2021년 대용에서는 1년 +1%p 안팎만 늘고 일반의 폭은 −11.4 → −13.5%로 깊어진다
돈의 순서(같은 돈을 두 번 쓰지 않는다)
  시가 단일가  밤에 산 것을 판다. 어제 종가에 판 돈으로 CD를 되산다(밤에 산 것을 판 돈은 같은 단일가에 못 쓴다 → 9시 1분에)
  9시 1분     낮 층. 모자란 만큼 CD를 판다(불리함 0.01% + 수수료)
  장 끝       낮 층을 판다. 밤 B면 산다: 낮 층이 없던 날은 CD를 팔아 돈을 만들고, 낮 층이 있던 날은 그 가운데 밤 몫을 팔지 않고 든다(계산은 팔고 다시 사는 비용을 물린다)
2027년 기준: rethink.json이 고른 오를 가능성 0.55 대신 0.58(FIX). 0.55 ~ 0.58인 날은 실제로 사는 코스닥150에서 잃는 날이었다(팀 5 감사). 2026년까지의 성적에는 영향이 없다.

  T5_ROLE=verify python3 sim/day_strats/t5_final.py          표 전부(2022 ~ 2026 · 2025-07 ~ · 2016 ~ 2021 실제 ETF · 2008 ~ 2026 대용) + 지금 추천과의 맞대기
  daily("gen") · daily("pen", rest=False) · daily("gen", nf=0.5, x=2.0) → {날: 계좌 %}. x = 비용 배수
  시험대로: python3 -m sim.day_eval sim/day_strats/t5_final.py --to 20261221 --split 20250701        일반(같은 값이 나와야 한다)
            … --account pen --params '{"code":"229200","nb_code":"229200","frac":0.7,"nb_frac":0.5,"keep":0.3}'   퇴직연금(CD 30%만)
"""
import json
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), HERE]
from sim import t5lib as T  # noqa: E402
import t4_final as F4  # noqa: E402
import t5_e3_size as E3  # noqa: E402

CONF = {"gen": dict(code="233740", day=1.0, nf=0.75, cap=1.0, keep=0.0, rest=False),
        "pen": dict(code="229200", day=0.7, nf=0.5, cap=0.7, keep=0.3, rest=True)}
NOW = {"gen": dict(nf=0.5), "pen": dict(nf=0.0, rest=False)}            # 지금 추천
FIX = {"2027": {"a": 0.58}}
FEE, SCD, TAX = 0.015, 0.01, 0.154
PARAMS = dict(F4.PARAMS, clv=0.0, nb_frac=0.75)                         # 시험대용(일반)
GRID = {}


def make(p):
    s = F4.make(dict(PARAMS, **p))
    base = s.base_go

    def base_go(V):
        r = base(V)
        f = FIX.get(V.day[:4])
        if not r or not f or s.p.get("ag") != "rethink":
            return r
        P, g = V.pup() or {}, (V.plan() or {}).get("g", 99.0)
        return P.get("pup2", 0) >= f["a"] or (P["gap"] / P["vol5"] if P.get("vol5") else 0) >= g
    s.base_go = base_go
    return s


# ---------------------------------------------------------------- 재료
_U, _CD, _J = {}, {}, {}


def judge():
    """{날: 낮에 사는가}. 2019년부터 pup2와 그해 기준(rethink.json + FIX), 그 앞은 지수로 만든 판단 값(longrun_w5)과 0.58(간격은 안 씀)"""
    if not _J:
        with open(os.path.join(T.DATA, "longrun_w5.json"), encoding="utf-8") as f:
            L = json.load(f)["days"]
        with open(os.path.join(T.DATA, "pup_233740.json"), encoding="utf-8") as f:
            P = json.load(f)
        with open(os.path.join(T.DATA, "rethink.json"), encoding="utf-8") as f:
            plan = json.load(f)["params"]["B"]
        for d, t in L.items():
            if d < "20190101":
                _J[d] = t["p"] >= 0.58
        for d, p in P.items():
            if p.get("pup2") is not None:
                q = dict(plan.get(d[:4], plan["2021"]), **FIX.get(d[:4], {}))
                _J[d] = p["pup2"] >= q["a"] or (p["gap"] / p["vol5"] if p.get("vol5") else 0.0) >= q["g"]
    return _J


def units(code, x):
    if (code, x) not in _U:
        J = judge()
        U = E3.units(code, "20160101", "99999999", x)
        for d, u in U.items():
            u["go"] = J.get(d, False)
        _U[(code, x)] = U
    return _U[(code, x)]


def cd_moves():
    """{날: (전날 종가 → 시가, 시가 → 종가)}. TIGER CD금리투자KIS(357870), 상장 전(2020-07)은 TIGER 단기통안채(157450)로 어림.
    이자를 재는 데만 쓴다(기록이 가장 길어서). 357870은 운용사 목록에서 퇴직연금 70% 한도(위험자산) 종목이다. 실제 퇴직연금 계좌의
    30%를 이것으로 채우면 229200을 40%까지만 살 수 있다. 계좌에서는 100% 가능 종목(예: KODEX CD금리액티브(합성) 459580)을 쓴다.
    같은 기간(2023-06 ~ 2026-12) 이자는 같다(1년 +3.20% 대 +3.21%). 팀 8 assume, 2026-12-23"""
    if not _CD:
        for code, a, b in (("157450", "20151201", "20200707"), ("357870", "20200708", "99999999")):
            last = None
            for r in T.etfday(code):
                if last and a <= r[0] <= b:
                    _CD[r[0]] = (r[1] / last - 1, r[4] / r[1] - 1)
                last = r[4]
    return _CD


# ---------------------------------------------------------------- 계좌
def daily(kind="gen", a="20220101", b="99999999", x=1.0, info=None, extra=None, tax=None, scd=SCD, fcd=FEE, idle=0.0, **over):
    """{날: 계좌 손익 %}. over: day · nf · keep · rest · code. extra(d, 낮 비율, 밤 비율) → 그날 장중에 빈 돈으로 더 번 계좌 %(참고용).
    tax: CD 이자에 떼는 세금(일반 15.4%, 퇴직연금 0). idle: 대기 현금에 이미 붙는 이자(1년 %). fcd: CD를 사고팔 때 한쪽 수수료 %"""
    c = dict(CONF[kind], **over)
    U, M = units(c["code"], x), cd_moves()
    tax = (TAX if kind == "gen" else 0.0) if tax is None else tax
    fee, sl = x * fcd / 100, x * (scd + fcd) / 100
    cash, keep, pool, basis, night = 1.0, 0.0, 0.0, 0.0, None      # 현금 · 늘 드는 CD · 남는 돈 CD(산 값) · 밤에 든 것
    E0, out, n, I = 1.0, {}, 0, {"낮": 0, "밤": 0, "든 날": 0, "일한 돈": 0.0, "CD 비용": 0.0}

    def sell_cd(need):
        nonlocal cash, pool, basis
        z = min(pool, need / (1 - sl))
        if z <= 1e-12:
            return
        got = z * (1 - sl)
        t = max(0.0, got - basis * z / pool) * tax
        basis *= 1 - z / pool
        pool -= z
        cash += got - t
        I["CD 비용"] += (z - got + t) / E0

    def buy_cd(z, cost):
        nonlocal cash, pool, basis
        if z > 0.02 * E0:                                           # 계좌의 2%가 안 되면 그냥 둔다
            cash -= z
            pool += z * (1 - cost)
            basis += z
            I["CD 비용"] += z * cost / E0

    for d in sorted(U):
        if not a <= d <= b:
            continue
        u, (m1, m2) = U[d], M.get(d, (0.0, 0.0))
        cash *= 1 + idle / 100 / 245
        keep, pool = keep * (1 + m1), pool * (1 + m1)
        if n == 0 and c["keep"]:
            keep, cash = c["keep"] * (1 - fee), cash - c["keep"]
        if c["rest"]:
            buy_cd(cash, fee)                                       # 시가 단일가: 어제 종가에 생긴 현금
        if night:
            cash += night[0] * (1 + night[1] / 100)                 # 밤에 산 것을 시가 단일가에 판 돈
            night = None
        w = 0.0
        E = cash + keep + pool
        if u["go"]:                                                 # 9시 1분: 낮 층
            w = min(c["cap"], c["day"] * u["vw"])
            if w * E > cash and pool:
                sell_cd(w * E - cash)
            v = min(w * E, cash)
            cash += v * u["day"] / 100
            I["낮"] += 1
        else:
            v = 0.0
        if c["rest"]:
            buy_cd(max(0.0, cash - v * (1 + u["day"] / 100)), sl)   # 낮 층에 안 쓰는 현금(밤에 든 것을 판 돈)은 9시 1분에 CD로
        keep, pool = keep * (1 + m2), pool * (1 + m2)
        E = cash + keep + pool
        wn = min(c["cap"], c["nf"] * u["vw"]) if u["nb"] and c["nf"] else 0.0
        if extra:
            cash += E * extra(d, w, wn) / 100
        if wn:                                                      # 장 끝: 밤 B
            if wn * E > cash and pool:
                sell_cd(wn * E - cash)
            z = min(wn * E, cash)
            cash, night = cash - z, (z, u["night"])
            I["밤"] += 1
        E = cash + keep + pool + (night[0] if night else 0.0)
        out[d] = (E / E0 - 1) * 100
        E0, n = E, n + 1
        I["든 날"] += bool(w or wn)
        I["일한 돈"] += (keep + pool + (night[0] if night else 0.0)) / E
    if info is not None:
        y = n / 245
        info.update({"낮": I["낮"], "밤": I["밤"], "든 날": I["든 날"], "1년 든 날": I["든 날"] / y, "장 끝에 일하는 돈": I["일한 돈"] / n * 100, "CD 1년 비용": I["CD 비용"] / y * 100})
    return out


# ---------------------------------------------------------------- 대용(19년)
def long_table(x=1.0):
    """2008 ~ 2026년: 판단은 끝까지 지수로 만든 값(longrun_w5, 기준도 해마다 앞의 해로만 고른 것). 낮 = 2015년까지 코스닥 지수 2배 · 1배, 2016년부터 실제 ETF.
    밤 = 실제 ETF(일반 069500의 2배 → 122630 → 233740, 퇴직연금 069500 → 229200). CD 이자 없음"""
    sys.path.insert(0, os.path.join(T.DATA, "team5", "e3"))
    import e3lib as L
    with open(os.path.join(T.DATA, "longrun_w5.json"), encoding="utf-8") as f:
        D = json.load(f)["days"]
    G, R2, R1, K = L.longset(x=x), units("233740", x), units("229200", x), {r[0]: r for r in T.etfday("069500")}
    ks = sorted(K)
    nx = dict(zip(ks, ks[1:]))
    g, p = {}, {}
    for d, r in G.items():
        go = r["go"]
        if d in R2 and d in R1 and d >= "20160101":
            g[d], p[d] = dict(R2[d], go=go), dict(R1[d], go=go)
            continue
        g[d] = {"go": go, "vw": r["vw"], "day": r["ret"], "nb": r["nb"], "night": r["nret"]}
        t, c = D[d], K[d][4] if d in K else None
        v1 = t["day1"] - (x - 1) * (0.027 * t["v5"] / 2 + 0.02 + 2 * FEE)
        ng = (K[nx[d]][1] * (1 - x * FEE / 100) / (c * (1 + x * (0.02 + 0.05) / 100) * (1 + x * FEE / 100)) - 1) * 100 if c and d in nx else None
        p[d] = {"go": go, "vw": r["vw"], "day": v1, "nb": r["nb"] and ng is not None, "night": ng}
    return g, p


def simple(U, k, nf, cap):
    """CD 없이 한 단위 손익표만으로"""
    out, E, carry = {}, 1.0, 0.0
    for d in sorted(U):
        u, e0 = U[d], E
        E += carry
        carry = 0.0
        if u["go"]:
            E *= 1 + min(cap, k * u["vw"]) * u["day"] / 100
        if u["nb"] and nf:
            carry = E * min(cap, nf * u["vw"]) * u["night"] / 100
        out[d] = (E / e0 - 1) * 100
    return out


# ---------------------------------------------------------------- 채점
def stats(R, a="0", b="9"):
    v = [r for d, r in sorted(R.items()) if a <= d <= b]
    E = pk = 1.0
    m = 0.0
    for r in v:
        E *= 1 + r / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    no10 = (E / math.prod(1 + r / 100 for r in sorted(v)[-10:]) - 1) * 100
    sd = st.pstdev(v)
    return {"합": (E - 1) * 100, "1년": (E ** (245 / len(v)) - 1) * 100, "폭": m * 100, "샤프": st.mean(v) / sd * math.sqrt(245) if sd else 0.0, "최악일": min(v), "no10": no10, "n": len(v)}


def line(nm, R, R2, a, b):
    s, t = stats(R, a, b), stats(R2, a, b)
    print("  %-30s 합 %+7.1f%% 1년 %+5.1f 폭 %5.1f 샤프 %.2f 최악일 %5.1f | 비용 두 배 합 %+7.1f%% 1년 %+5.1f 폭 %5.1f | 좋은 10일 빼면 %+6.1f%%" % (
        nm, s["합"], s["1년"], s["폭"], s["샤프"], s["최악일"], t["합"], t["1년"], t["폭"], s["no10"]))
    return s


ROWS = {"gen": (("지금 추천(밤 B 0.5)", NOW["gen"]), ("합친 구성(밤 B 0.75)", {})),
        "pen": (("지금 추천(밤 없음 · CD 30%)", NOW["pen"]), ("+ 밤 B 0.5", {"rest": False}), ("+ 노는 돈 CD만", {"nf": 0.0}), ("합친 구성(밤 B + CD)", {}))}


def main():
    end = "20261221" if T.ROLE == "verify" else "20250630"
    for kind in ("gen", "pen"):
        for a, b in (("20220101", end), ("20220101", "20250630"), ("20250701", end), ("20160101", "20181231"), ("20190101", "20211231")):
            if a > b:
                continue
            print("\n%s %s ~ %s" % (kind, a, b))
            for nm, o in ROWS[kind]:
                i = {}
                R = daily(kind, a, b, info=i, **o)
                line(nm, R, daily(kind, a, b, x=2.0, **o), a, b)
                print("       " + " · ".join("%s %.*f" % (k, 0 if v == int(v) else 1, v) for k, v in i.items()))
        ys = [str(y) for y in range(2019, int(end[:4]) + 1)]
        print("  해마다 " + " | ".join("%s %s" % (nm, " ".join("%s %+.1f" % (y[2:], stats(daily(kind, y + "0101", min(end, y + "1231"), **o))["합"]) for y in ys)) for nm, o in (ROWS[kind][0], ROWS[kind][-1])))
        B = T.base(kind)
        R = daily(kind, "20220101", end, **NOW[kind])
        print("  맞대기: base.json과 하루 차이 가장 큰 값 %.4f%%p, 합 %+.2f / %+.2f" % (max(abs(R[d] - B[d]) for d in B if d in R), stats(R)["합"], stats(B, "0", end)["합"]))
    if T.ROLE != "verify":
        return
    G, P = zip(long_table(), long_table(2.0))
    for nm, U, k, cap, ns in (("gen", G, 1.0, 1.0, (0.0, 0.5, 0.75)), ("pen", P, 0.7, 0.7, (0.0, 0.5))):
        for a, b in (("20080101", "20151231"), ("20080101", "20211231"), ("20080101", end)):
            print("\n대용 %s %s ~ %s (CD 이자 없음)" % (nm, a, b))
            for nf in ns:
                line("밤 B %s" % nf, simple(U[0], k, nf, cap), simple(U[1], k, nf, cap), a, b)


if __name__ == "__main__":
    main()
