"""팀 9 셋째 바퀴 · penops 반박 — ops3_nightonly(10시 전에 못 사는 사람은 낮 층을 버리고 밤 B 50% + CD 30%만). 주문 없음 · 읽기만.

  python3 -m sim.t9.r3_penops_refute_ops3      → 글은 표준 출력, 날마다 값은 collect/data/team9/r3/ops3_refute_*.csv

돈의 순서(규칙 글 그대로 내가 다시 짬): 첫날 시가에 CD 30% → 시가 단일가에 밤 몫을 팖 → 낮 층(9시 1분 모델 값 또는 T시의 실제 값 + 한 칸)을 사서 종가 단일가에 팖
  → 종가 단일가에 밤 B를 삼(현금 안에서). 판 돈을 며칠 뒤에 다시 쓸 수 있는가(lag)를 바꿔 볼 수 있다: 0 = 그 자리에서, 1 = 다음 날, 2 = 이틀 뒤.
잰 것: ① 검증자와 맞대기 + 손으로 따라갈 하루 ② 비용 두 배 ③ 사는 시각 흔들기(10 · 11 · 12 · 13 · 14시) ④ 판 돈 재사용 가정 ⑤ 우연 비교(아무 날 · 민 깃발)
⑥ 다른 종목 ⑦ 옛 기간 어림(2022-01 ~ 2023-12, 10시 값이 없어 늦는 값을 넣은 것)
"""
import os
import random
import sys

from sim.t9 import r3_penops_refute_lib as L

FIND, LOCK = ("20231221", "20250630"), ("20250701", "20261224")
HB = (("0900", "1000"), ("1000", "1100"), ("1100", "1200"), ("1200", "1300"), ("1300", "1400"))
_CD = {}


def cd_moves():
    if not _CD:
        E = L.Dly("357870")
        last = None
        for d in E.days:
            o, h, l, c, _ = E.B[d]
            if last:
                _CD[d] = (o / last - 1, c / o - 1)
            last = c
    return _CD


def units(code, a, b, x=1.0, late_est=None):
    E, K, H = L.Dly(code), L.Kq(), L.hour(code)
    U = {}
    for d in E.days:
        if not a <= d <= b or d not in E.v5:
            continue
        o, h, l, c, _ = E.B[d]
        pm = o * (1 + x * (L.SLIP * E.v5[d] + L.halfpct(o)) / 100)
        dr = {"model": L.rt(pm, c, x)}
        px = {"model": pm}
        if d in H and "0900" in H[d] and H[d]["0900"][0] > 0:
            k = o / H[d]["0900"][0]
            for hb, lab in HB:
                if hb in H[d]:
                    p = min(max(H[d][hb][3] * k, l), h) + x * L.tk(o)
                    dr[lab], px[lab] = L.rt(p, c, x), p
        if late_est is not None:
            dr["est"] = L.rt(min(max(o * (1 + late_est / 100), l), h) + x * L.tk(o), c, x)
        m = K.morning(d)
        nb, nr = False, None
        if m and d in K.K and E.nxt(d):
            nb = bool(K.z(d, K.K[d][3]) < -0.8 and m[2] >= 20)
            nr = L.night_rt(E, d, x)
        U[d] = {"go": bool(L.go(d)), "vw": E.vw(d), "dr": dr, "px": px, "nb": nb, "nr": nr, "o": o, "c": c}
    return U


def account(U, T="1000", day=0.7, nf=0.5, cap=0.7, keepf=0.3, x=1.0, lag=0, flag=None, trace=None):
    """{날: 계좌 손익 %}(복리) · 세는 것"""
    CD = cd_moves()
    fee = x * L.FEE / 100
    cash, keep, night, pend = 1.0, 0.0, None, []
    E0, out = 1.0, {}
    cnt = {"낮": 0, "밤": 0, "모델로 둔 날": [], "돈이 모자란 날": 0}
    for i, d in enumerate(sorted(U)):
        u = U[d]
        m1, m2 = CD.get(d, (0.0, 0.0))
        keep *= 1 + m1
        if i == 0 and keepf:
            keep, cash = keepf * (1 - fee), cash - keepf
        cash += sum(a for j, a in pend if j <= i)
        pend = [(j, a) for j, a in pend if j > i]
        if night:
            amt = night[0] * (1 + night[1] / 100)
            if lag == 0:
                cash += amt
            else:
                pend.append((i + lag, amt))
            night = None
        held = sum(a for _, a in pend)
        E = cash + keep + held
        g = flag[d] if flag is not None else u["go"]
        v = proceeds = 0.0
        if g and day:
            w = min(cap, day * u["vw"])
            if T not in u["dr"]:
                cnt["모델로 둔 날"].append(d)
            r = u["dr"].get(T, u["dr"]["model"])
            v = min(w * E, cash)
            cnt["돈이 모자란 날"] += v < w * E - 1e-12
            cash -= v
            proceeds = v * (1 + r / 100)
            cnt["낮"] += 1
        keep *= 1 + m2
        E = cash + keep + held + proceeds
        can = cash + (proceeds if lag == 0 else 0.0)
        z = 0.0
        if u["nb"] and nf and u["nr"] is not None:
            wn = min(cap, nf * u["vw"])
            z = min(wn * E, can)
            cnt["돈이 모자란 날"] += z < wn * E - 1e-12
            cnt["밤"] += 1
        if v:
            if lag == 0:
                cash += proceeds
            else:
                pend.append((i + lag, proceeds))
        if z:
            cash, night = cash - z, (z, u["nr"])
        Ee = cash + keep + sum(a for _, a in pend) + (night[0] if night else 0.0)
        out[d] = (Ee / E0 - 1) * 100
        if trace and d in trace:
            print("    %s 판정 %s · vw %.4f · 낮 층 넣은 돈 %.5f(산 값 %.2f → 종가 %.0f, %+.3f%%) · 밤 B %s 넣은 돈 %.5f(밤 %s) · CD %.5f · 계좌 %.6f → %.6f(%+.4f%%)" % (
                d, "산다" if g else "쉰다", u["vw"], v, u["px"].get(T, u["px"]["model"]), u["c"], u["dr"].get(T, u["dr"]["model"]) if v else 0.0,
                "산다" if u["nb"] else "-", z, ("%+.2f%%" % u["nr"]) if z else "-", keep, E0, Ee, out[d]))
        E0 = Ee
    return out, cnt


def summ(name, B, C):
    ds = sorted(B)
    b, c = [B[d] for d in ds], [C[d] for d in ds]
    (sb, mb), (sc, mc) = L.comp(b), L.comp(c)
    df = [y - x for x, y in zip(b, c)]
    return "  %-34s %3d일 · 기준 %+6.2f%%(폭 %5.2f · 최악일 %+5.2f) → 후보 %+6.2f%%(폭 %5.2f · %+5.2f) · 복리 합 차이 %+6.2f%%p · 날마다 차이 t %+5.2f · 5%%p 넘게 작다 %s · 합이 기준의 90%% 이상 %s" % (
        name, len(ds), sb, mb, min(b), sc, mc, min(c), sc - sb, L.tstat(df), "예" if sc < sb - 5 else "아니오",
        ("예" if sc >= 0.9 * sb else "아니오(%.0f%%)" % (100 * sc / sb)) if sb > 0 else "기준 ≤ 0")


def main():
    rnd = random.Random(20261225)
    print("# ops3_nightonly 반박 — 229200 낮 0.7 × vw + 밤 B 0.5 × vw + CD 30%(복리). 기준 = 낮 층을 10:00의 실제 값 + 한 칸에 삼, 후보 = 낮 층 없음\n")
    U = units("229200", *LOCK)
    B, cb = account(U, "1000")
    C, cc = account(U, "1000", day=0.0)
    rows = [(d, B[d], C[d]) for d in sorted(B)]
    L.write3(os.path.join(L.OUT, "ops3_refute_lock.csv"), rows)
    print("## 1. 맞대기")
    print("  잠근 기간 %d일 · 산 날 %d(10:00 값이 없어 모델 값으로 둔 날 %s) · 밤 B %d · 현금이 모자라 덜 산 날 기준 %d / 후보 %d" % (
        len(B), cb["낮"], ",".join(cb["모델로 둔 날"]) or "없음", cb["밤"], cb["돈이 모자란 날"], cc["돈이 모자란 날"]))
    for p in ("ops3_nightonly_lock.csv", "ops3_nightonly_lock_frozen.csv"):
        print("  " + L.match(rows, os.path.join(L.OUT, p)))
    print("  손으로 따라가기(기준):")
    account(U, "1000", trace={"20260402", "20260403", "20261127"})
    print(summ("얼린 값(10시, 판 돈 바로 씀)", B, C))
    M9, _ = account(U, "model")
    print(summ("참고: 기준을 9시 1분 모델 값으로", M9, C))

    print("\n## 2. 선 3 — 비용 두 배(수수료 · 한 칸 · 종가 단일가의 불리함 모두 두 배)")
    U2 = units("229200", *LOCK, x=2.0)
    B2, _ = account(U2, "1000", x=2.0)
    C2, _ = account(U2, "1000", day=0.0, x=2.0)
    print(summ("비용 두 배", B2, C2))
    L.write3(os.path.join(L.OUT, "ops3_refute_lock_cost2.csv"), [(d, B2[d], C2[d]) for d in sorted(B2)])

    print("\n## 3. 선 5 — 낮 층을 사는 시각을 흔들기(후보는 같다). 잠근 기간 / 찾는 기간(2023-12-21 ~ 2025-06-30) / 2026년만")
    UF = units("229200", *FIND)
    CF, _ = account(UF, "1000", day=0.0)
    U26 = {d: u for d, u in U.items() if d >= "20260101"}
    C26, _ = account(U26, "1000", day=0.0)
    for T in ("model", "1000", "1100", "1200", "1300", "1400"):
        lab = "9시 1분 모델" if T == "model" else "T %s" % T
        print(summ(lab + " 잠근", account(U, T)[0], C))
        print(summ(lab + " 찾는", account(UF, T)[0], CF))
        print(summ(lab + " 2026년", account(U26, T)[0], C26))

    print("\n## 4. 숨은 가정 — 판 돈을 언제 다시 쓸 수 있는가(기준 · 후보 모두 같은 가정)")
    for lag in (0, 1, 2):
        Bl, c1 = account(U, "1000", lag=lag)
        Cl, c2 = account(U, "1000", day=0.0, lag=lag)
        print(summ("잠근, 판 돈을 %d일 뒤에" % lag, Bl, Cl) + " · 덜 산 날 기준 %d / 후보 %d" % (c1["돈이 모자란 날"], c2["돈이 모자란 날"]))
        Bl, c1 = account(UF, "1000", lag=lag)
        Cl, c2 = account(UF, "1000", day=0.0, lag=lag)
        print(summ("찾는, 판 돈을 %d일 뒤에" % lag, Bl, Cl) + " · 덜 산 날 기준 %d / 후보 %d" % (c1["돈이 모자란 날"], c2["돈이 모자란 날"]))

    print("\n## 5. 우연 비교 — 10시에 산 낮 층이 '고른 날'이라서 남는가")
    for name, UU, CC in (("잠근 기간", U, C), ("찾는 기간", UF, CF), ("2026년", U26, C26)):
        ds = sorted(UU)
        ngo = sum(UU[d]["go"] for d in ds)
        act = L.comp([account(UU, "1000")[0][d] for d in ds])[0]
        cand = L.comp([CC[d] for d in ds])[0]
        sims = []
        for _ in range(2000):
            pick = set(rnd.sample(ds, ngo))
            o, _c = account(UU, "1000", flag={d: d in pick for d in ds})
            sims.append(L.comp([o[d] for d in ds])[0])
        s = sorted(sims)
        print("  %s: 산 날 %d · 기준 %+.2f%% · 후보 %+.2f%% | 아무 %d일에 10시에 사면(2,000번, 10:00 값이 없는 날은 모델 값): 가운데 %+.2f · 5%% %+.2f · 95%% %+.2f → 기준의 자리 위에서 %.1f%% · 아무 날 기준이 후보보다 5%%p 넘게 큰 비율 %.0f%% · 후보보다 작은 비율 %.0f%%" % (
            name, ngo, act, cand, ngo, s[1000], s[100], s[1900], 100 - L.pct_rank(sims, act), 100 * sum(z > cand + 5 for z in sims) / 2000, 100 * sum(z < cand for z in sims) / 2000))
        for sh in (1, 2):
            fl = {d: (UU[ds[i - sh]]["go"] if i >= sh else False) for i, d in enumerate(ds)}
            o, _c = account(UU, "1000", flag=fl)
            print("      깃발을 %d일 밀면 기준 %+.2f%%(폭 %.2f)" % (sh, *L.comp([o[d] for d in ds])))

    print("\n## 6. 선 6 — 다른 종목(같은 꼴)")
    for code, kw in (("232080", {}), ("233740", {"day": 1.0, "cap": 1.0, "keepf": 0.0}), ("069500", {})):
        try:
            Ux = units(code, *LOCK)
            Ufx = units(code, *FIND)
        except OSError:
            print("  %s 자료 없음" % code)
            continue
        kw0 = dict(kw)
        print(summ("%s 잠근" % code, account(Ux, "1000", **kw)[0], account(Ux, "1000", **dict(kw0, day=0.0))[0]))
        print(summ("%s 찾는" % code, account(Ufx, "1000", **kw)[0], account(Ufx, "1000", **dict(kw0, day=0.0))[0]))
        if code == "232080":
            L.write3(os.path.join(L.OUT, "ops3_refute_lock_232080.csv"), [(d, account(Ux, "1000")[0][d], account(Ux, "1000", day=0.0)[0][d]) for d in sorted(Ux)])

    print("\n## 7. 옛 기간 어림(10:00 값이 없는 2022-01-03 ~ 2023-12-20) — 10시 값 = 시가 × (1 + 늦는 값 %) + 한 칸. 늦는 값은 찾는 기간의 산 날에서 잰 평균")
    late = [(UF[d]["px"]["1000"] / UF[d]["o"] - 1) * 100 for d in UF if UF[d]["go"] and "1000" in UF[d]["px"]]
    lateL = [(U[d]["px"]["1000"] / U[d]["o"] - 1) * 100 for d in U if U[d]["go"] and "1000" in U[d]["px"]]
    restF = [(UF[d]["px"]["1000"] / UF[d]["o"] - 1) * 100 for d in UF if not UF[d]["go"] and "1000" in UF[d]["px"]]
    print("  시가 → 10시(+ 한 칸)의 평균: 찾는 기간 산 날 %d일 %+.3f%%(t %+.2f) · 쉬는 날 %d일 %+.3f%% · 잠근 기간 산 날 %d일 %+.3f%%(t %+.2f)" % (
        len(late), L.mean(late), L.tstat(late), len(restF), L.mean(restF), len(lateL), L.mean(lateL), L.tstat(lateL)))
    for est in (0.30, round(L.mean(late), 2), round(L.mean(lateL), 2)):
        UO = units("229200", "20220103", "20231220", late_est=est)
        BO, co = account(UO, "est")
        CO, _ = account(UO, "est", day=0.0)
        print(summ("2022-01 ~ 2023-12, 늦는 값 %.2f%%" % est, BO, CO) + " · 산 날 %d · 밤 B %d" % (co["낮"], co["밤"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
