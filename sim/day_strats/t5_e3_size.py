"""팀 5 · e3 — 넣는 돈의 크기(2026-12-22). 신호는 그대로 두고 낮 층 · 밤 층 B에 넣는 돈만 바꾼다. 주문 없음.

판정은 지금 추천과 같다(rethink.json의 그해 a · g, 밤 B = 코스닥 지수 등락 < −0.8 × 직전 5일 폭 · 그날 앞의 VIX ≥ 20).
  낮 비율 = min(cap, k × vw)   vw = min(1, 앞 2년 하루 폭 가운데 값 ÷ 직전 5일 하루 폭)
  밤 비율 = min(cap, nf × vw)  장 끝에 사서 다음 날 시가 단일가에 판다
  lim     계좌 하루 손실 한도 %(낮 층, 밤에 잃은 몫 포함. 그날 저가가 닿으면 그 값 − 반 칸 − 0.05%에 판 것으로). None이면 없음
후보
  gen75  일반: 낮 1.0 · 밤 0.75(지금 0.5). lim 10은 산 날에 닿은 적이 없는 보험(2024-08-05 같은 날만 막는다)
  pen50  퇴직연금(229200): 낮 0.7 · 밤 0.5(지금 0) + CD금리 ETF 30%(그 이자는 t5lib.base('pen')에서 되짚은 값)
낮과 밤이 겹치는 날(2022 ~ 26년 90밤 가운데 13밤)은 실제로는 팔지 않고 그대로 들면 되므로 돈이 모자라지 않는다(계산은 팔고 다시 사는 비용을 다 물린다).

  T5_ROLE=verify python3 sim/day_strats/t5_e3_size.py            표(수익 대 줄어든 폭)와 지금 추천과의 맞대기
  daily("gen75") · daily("pen50") · daily("gen", k=1.25, nf=0.75, lim=None, x=2.0) → {날: 계좌 %}. x = 비용 배수
"""
import bisect
import csv
import json
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim import t5lib as T  # noqa: E402

FEE = 0.015
CAND = {"gen75": dict(acct="gen", k=1.0, nf=0.75, lim=10.0), "pen50": dict(acct="pen", k=0.7, nf=0.5, lim=None)}
half = lambda p: 0.5 * T.tick(p) / p * 100


def _long(n):
    with open(os.path.join(T.DATA, "long", n + ".csv"), encoding="utf-8") as f:
        return {r["date"]: tuple(float(r[k]) for k in "ohlc") for r in csv.DictReader(f)}


def units(code, a="20220101", b="99999999", x=1.0):
    """날마다의 재료: 낮에 사는가 · 밤 B인가 · vw · 낮 한 단위 % · 밤 한 단위 %"""
    B = {r[0]: r[1:5] for r in T.etfday(code)}
    cal = sorted(B)
    P = json.load(open(os.path.join(T.DATA, "pup_233740.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(T.DATA, "rethink.json"), encoding="utf-8"))["params"]["B"]
    K, VX = _long("KOSDAQ"), _long("VIX")
    kd, vk = sorted(K), sorted(VX)
    v5, rng = {}, []
    for d in cal:
        if len(rng) >= 5:
            v5[d] = st.mean(rng[-5:])
        o, h, l, _ = B[d]
        rng.append((h - l) / o * 100)
    ref, out = {}, {}
    for i, d in enumerate(cal):
        if not a <= d <= b or d not in v5:
            continue
        y = d[:4]
        if y not in ref:
            v = [v5[q] for q in v5 if str(int(y) - 2) <= q[:4] < y]
            ref[y] = st.median(v) if len(v) >= 60 else None
        vw = min(1.0, ref[y] / v5[d]) if ref[y] else 1.0
        o, h, l, c = B[d]
        p, q = P.get(d) or {}, plan.get(y, plan["2021"])
        go = p.get("pup2") is not None and (p["pup2"] >= q["a"] or (p["gap"] / p["vol5"] if p.get("vol5") else 0.0) >= q["g"])
        px = o * (1 + x * (0.027 * v5[d] + half(o)) / 100)
        t = {"go": go, "vw": vw, "px": px, "l": l, "day": (c * (1 - x * FEE / 100) / (px * (1 + x * FEE / 100)) - 1) * 100, "nb": False, "x": x}
        j = bisect.bisect_left(kd, d)
        if i + 1 < len(cal) and 6 <= j < len(kd) and kd[j] == d:
            w = st.mean((K[z][1] - K[z][2]) / K[z][0] * 100 for z in kd[j - 5:j])
            vx = VX[vk[bisect.bisect_left(vk, d) - 1]][3]
            t["nb"] = (K[d][3] / K[kd[j - 1]][3] - 1) * 100 < -0.8 * w and vx >= 20
            t["night"] = (B[cal[i + 1]][0] * (1 - x * FEE / 100) / (c * (1 + x * (half(c) + 0.05) / 100) * (1 + x * FEE / 100)) - 1) * 100
        out[d] = t
    return out


def account(U, k=1.0, nf=0.5, lim=None, cap=1.0):
    """한 단위 손익 → 계좌의 날마다 %. 밤 손익은 판 날(다음 날)에 셈한다."""
    out, E, carry = {}, 1.0, 0.0
    for d in sorted(U):
        u, e0 = U[d], E
        E += carry
        carry = 0.0
        if u["go"]:
            w, r = min(cap, k * u["vw"]), u["day"]
            if lim is not None:
                room = lim / 100 + (E / e0 - 1)
                if room <= 0:
                    w = 0.0
                else:
                    sp = u["px"] * (1 - room / w)
                    if u["l"] <= sp:
                        r = (sp * (1 - (half(sp) + 0.05) / 100) * (1 - FEE / 100) / (u["px"] * (1 + FEE / 100)) - 1) * 100
            E += E * w * r / 100
        if u["nb"]:
            carry = E * min(cap, nf * u["vw"]) * u["night"] / 100
        out[d] = (E / e0 - 1) * 100
    return out


_U = {}


def daily(name="gen75", a="20220101", b="99999999", x=1.0, **over):
    """{날: 계좌 손익 %}. name: gen75 · pen50(후보), gen · pen(지금 추천 크기). over: k · nf · lim을 바꿔 이웃 값을 본다"""
    c = dict(CAND.get(name) or (dict(acct="gen", k=1.0, nf=0.5, lim=None) if name == "gen" else dict(acct="pen", k=0.7, nf=0.0, lim=None)), **over)
    acct = c.pop("acct")
    code, cap = ("233740", 1.0) if acct == "gen" else ("229200", 0.7)
    key = (code, a, b, x)
    if key not in _U:
        _U[key] = units(code, a, b, x)
    R = account(_U[key], cap=cap, **c)
    if acct == "pen":                                     # CD 30%의 이자 = 지금 추천(pen) − 낮 층만
        k0 = (code, a, b, 1.0)
        if k0 not in _U:
            _U[k0] = units(code, a, b, 1.0)
        z, bp = account(_U[k0], k=0.7, nf=0.0, cap=0.7), T.base("pen")
        R = {d: r + (bp[d] - z[d] if d in bp else 0.0) for d, r in R.items()}
    return R


def stats(R):
    v = [R[d] for d in sorted(R)]
    E = pk = 1.0
    m = 0.0
    for r in v:
        E *= 1 + r / 100
        pk = max(pk, E)
        m = min(m, E / pk - 1)
    return {"tot": (E - 1) * 100, "cagr": (E ** (245 / len(v)) - 1) * 100, "mdd": m * 100, "sharpe": st.mean(v) / st.pstdev(v) * math.sqrt(245), "vol": st.pstdev(v), "worst": min(v)}


def same_vol(R, B):
    """R 전체를 같은 비율로 줄이거나 키워 날마다의 흔들림을 B와 같게 했을 때의 1년 수익 %"""
    s = stats(B)["vol"] / stats(R)["vol"]
    return stats({d: r * s for d, r in R.items()})["cagr"]


def main():
    end = "20261221" if T.ROLE == "verify" else "20250630"
    for acct, rows in (("gen", [(1, 0), (1, .25), (1, .5), (1, .75), (1, 1), (1.25, .5), (1.25, .75), (1.5, .5), (1.5, .75), (1.5, 1), (1.7, .5), (1.7, 1), (9, .5)]),
                       ("pen", [(.7, 0), (.7, .35), (.7, .5), (.7, .7), (1.05, 0), (1.05, .5), (9, .5)])):
        for a, b in (("20220101", end), ("20250701", end)):
            if a > b:
                continue
            base = daily(acct, a, b)
            bb = {d: r for d, r in T.base(acct).items() if a <= d <= b}
            print("\n%s %s ~ %s  지금 추천 %+.1f%%(맞대기: base %+.1f%%)" % (acct, a, b, stats(base)["tot"], stats(bb)["tot"]))
            for k, nf in rows:
                R = daily(acct, a, b, k=k, nf=nf)
                s, c2 = stats(R), stats(daily(acct, a, b, x=2.0, k=k, nf=nf))
                print("  낮 %-5s 밤 %-4s 합 %+7.1f%% 1년 %+5.1f 폭 %5.1f 샤프 %.2f 최악일 %5.1f 비용두배 1년 %+5.1f | 지금과 같은 흔들림이면 %+5.1f" % (
                    "늘100" if k == 9 else k, nf, s["tot"], s["cagr"], s["mdd"], s["sharpe"], s["worst"], c2["cagr"], same_vol(R, base)))
    for n in CAND:
        s = stats(daily(n, "20220101", end))
        print("\n후보 %s 2022 ~ %s: 합 %+.1f%% 1년 %+.1f 폭 %.1f 샤프 %.2f 최악일 %.1f" % (n, end, s["tot"], s["cagr"], s["mdd"], s["sharpe"], s["worst"]))


if __name__ == "__main__":
    main()
