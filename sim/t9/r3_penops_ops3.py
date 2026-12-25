"""팀 9 셋째 바퀴 · penops 검증 — ops3_nightonly(10시 전에 못 사는 사람은 낮 층을 버리고 밤 B 50% + CD 30%만)의 독립 재계산. 주문 없음.

규칙 글:
  기준 = 지금 추천(229200 낮 0.7 × vw + 밤 B 0.5 × vw + 늘 두는 CD 30%)에서 낮 층을 '10:00의 실제 값 + 한 칸'에 산 것
         (1시간봉의 9시 봉 종가를 일봉 시가에 맞추고 그날 저가 ~ 고가로 자름). 10:00 값이 없는 산 날은 9시 1분 모델 값으로 둔다(센다).
  후보 = 낮 층 없이 밤 B 0.5 × vw + CD 30%. 노는 70%는 현금 그대로.
  둘 다 복리, 같은 비용(수수료 한쪽 0.015%, 종가 단일가 매수 반 칸 + 0.05%). 1시간봉이 있는 2023-12-21부터.
돈의 순서(지금 추천의 설명 그대로, 같은 돈을 두 번 쓰지 않는다):
  첫날 시가에 CD 30%를 산다(수수료). CD는 날마다 전날 종가 → 시가 → 종가로 움직인다(TIGER CD금리투자KIS 357870의 일봉).
  시가 단일가: 밤에 산 것을 판다 → 9시 1분(기준은 10시): 낮 층 min(0.7, 0.7 × vw) × 그때 계좌(현금 안에서) → 종가: 낮 층을 판다.
  장 끝: 밤 B면 min(0.7, 0.5 × vw) × 계좌(현금 안에서)를 산다. 밤 손익은 판 날(다음 날)에 잡힌다.

  python3 -m sim.t9.r3_penops_ops3                 # 찾는 기간(2023-12-21 ~ 2025-06-30) → 얼린 쪽의 날마다 값과 맞댄다
  python3 -m sim.t9.r3_penops_ops3 --lock          # 잠근 기간(2025-07-01 ~ 2026-12-24) → collect/data/team9/r3/ops3_nightonly_lock.csv
  --fee2(비용 두 배) · --skip 202603,202604(그 달의 날을 뺀 값) · --cdall(노는 돈을 모두 CD로, 참고) · --code 233740 --day 1.0 --cap 1.0 --keep 0(선 6)
"""
import argparse
import os
import sys

from sim.t9 import r3_penops_common as C

FIND = ("20231221", "20250630")
LOCK = ("20250701", "20261224")
FROZEN = os.path.join(C.DATA, "team9", "r2_pensionops", "ops3_nightonly.csv")
CD = "357870"
SCD = 0.01          # CD를 사고팔 때 불리함 %(지금 추천의 값)


def cd_moves():
    R = C.read_daily(CD)
    M, last = {}, None
    for (d, o, h, l, c, v) in R:
        if last:
            M[d] = (o / last - 1, c / o - 1)
        last = c
    return M


def units(code, a, b, x=1.0, late=None, H=None):
    """날마다의 재료. late = '1000'이면 낮 층의 산 값을 10:00의 실제 값 + 한 칸으로(없으면 9시 1분 모델 값, nolate에 적는다)."""
    E, N = C.Daily(code), C.Night()
    U, nolate, clipped = {}, [], []
    for d in E.days:
        if not a <= d <= b or d not in E.v5:
            continue
        o, h, l, c, _ = E.B[d]
        v5 = E.v5[d]
        vw = E.vw(d)
        g = bool(C.go(d))
        px = o * (1 + x * (C.SLIP_K * v5 + C.half(o)) / 100)
        used = "model"
        if g and late:
            hb = (H or {}).get(d, {}).get("0900")
            if hb and hb[0] > 0:
                k = o / hb[0]
                v = hb[3] * k
                v2 = min(max(v, l), h)
                if abs(v2 - v) > 1e-9:
                    clipped.append(d)
                px = v2 + x * C.tick(o)
                used = "1000"
            else:
                nolate.append(d)
        t = {"go": g, "vw": vw, "day": C.ret(px, c, x), "nb": False, "night": None, "used": used}
        m = N.morning(d)
        if m and d in N.K and E.nxt.get(d):
            z = N.z_close(d)
            t["nb"] = bool(z is not None and z < -0.8 and m[2] >= 20)
            t["night"] = C.night_ret(E, d, None, x)
        U[d] = t
    return U, nolate, clipped


def account(U, M, a, b, day=0.7, nf=0.5, cap=0.7, keep_frac=0.3, x=1.0, cdall=False):
    """{날: 계좌 손익 %}(복리). day = 0이면 낮 층 없음."""
    fee, sl = x * C.FEE / 100, x * (SCD + C.FEE) / 100
    cash, keep, pool, night = 1.0, 0.0, 0.0, None
    E0, out, n = 1.0, {}, 0
    cnt = {"낮": 0, "밤": 0, "주문 날": 0}
    for d in sorted(U):
        if not a <= d <= b:
            continue
        u = U[d]
        m1, m2 = M.get(d, (0.0, 0.0))
        keep *= 1 + m1
        pool *= 1 + m1
        if n == 0 and keep_frac:
            keep, cash = keep_frac * (1 - fee), cash - keep_frac
        if cdall and cash > 0.02 * E0:                       # 참고: 어제 종가에 생긴 현금을 시가 단일가에 CD로
            pool, cash = pool + cash * (1 - fee), 0.0
        if night:
            cash += night[0] * (1 + night[1] / 100)
            night = None
        E = cash + keep + pool
        w = v = 0.0
        if u["go"] and day:
            w = min(cap, day * u["vw"])
            if cdall and w * E > cash and pool:
                z = min(pool, (w * E - cash) / (1 - sl))
                pool, cash = pool - z, cash + z * (1 - sl)
            v = min(w * E, cash)
            cash += v * u["day"] / 100
            cnt["낮"] += 1
        if cdall:
            z = max(0.0, cash - v * (1 + u["day"] / 100)) if v else cash
            if z > 0.02 * E0:
                pool, cash = pool + z * (1 - sl), cash - z
        keep *= 1 + m2
        pool *= 1 + m2
        E = cash + keep + pool
        wn = min(cap, nf * u["vw"]) if (u["nb"] and nf) else 0.0
        if wn:
            if cdall and wn * E > cash and pool:
                z = min(pool, (wn * E - cash) / (1 - sl))
                pool, cash = pool - z, cash + z * (1 - sl)
            z = min(wn * E, cash)
            cash, night = cash - z, (z, u["night"])
            cnt["밤"] += 1
        E = cash + keep + pool + (night[0] if night else 0.0)
        out[d] = (E / E0 - 1) * 100
        E0, n = E, n + 1
        cnt["주문 날"] += bool(w or wn)
    return out, cnt


def run(a, b, code=C.CODE, day=0.7, nf=0.5, cap=0.7, keep=0.3, x=1.0, cdall=False):
    M = cd_moves()
    H = C.hour_bars(code, a, b)
    Ub, nolate, clipped = units(code, a, b, x, late="1000", H=H)
    Uc, _, _ = units(code, a, b, x)
    B, cb = account(Ub, M, a, b, day, nf, cap, keep, x, cdall=False)
    Cn, cc = account(Uc, M, a, b, 0.0, nf, cap, keep, x, cdall=cdall)
    rows = [(d, B[d], Cn[d]) for d in sorted(B)]
    return rows, {"nolate": nolate, "clipped": clipped, "base": cb, "cand": cc, "U": Ub}


def report(rows, label="전체"):
    b, c = [r[1] for r in rows], [r[2] for r in rows]
    df = [y - x for x, y in zip(b, c)]
    (sb, mb), (sc, mc) = C.comp(b), C.comp(c)
    print("  %s %d일 %s ~ %s: 기준(10시에 사는 지금 추천) 복리 %+.2f%%(폭 %.2f, 가장 나쁜 날 %+.2f) → 후보(밤 B + CD 30%%) 복리 %+.2f%%(폭 %.2f, 가장 나쁜 날 %+.2f)"
          " · 날마다 차이 합 %+.2f%%p(t %+.2f)" % (label, len(rows), rows[0][0], rows[-1][0], sb, mb, min(b), sc, mc, min(c), sum(df), C.tstat(df)))
    return sb, mb, sc, mc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lock", action="store_true")
    ap.add_argument("--code", default=C.CODE)
    ap.add_argument("--day", type=float, default=0.7)
    ap.add_argument("--nf", type=float, default=0.5)
    ap.add_argument("--cap", type=float, default=0.7)
    ap.add_argument("--keep", type=float, default=0.3)
    ap.add_argument("--fee2", action="store_true")
    ap.add_argument("--cdall", action="store_true")
    ap.add_argument("--skip", help="뺄 달(쉼표로, 예: 202603,202604) — 뺀 뒤의 값을 한 줄 더 낸다")
    ap.add_argument("--from", dest="a")
    ap.add_argument("--to", dest="b")
    ap.add_argument("--tag", default="")
    ap.add_argument("--csv")
    ap.add_argument("--against")
    a = ap.parse_args()
    lo, hi = LOCK if a.lock else FIND
    lo, hi = a.a or lo, a.b or hi
    if not a.lock and hi > FIND[1]:
        print("찾는 기간 밖은 --lock으로만 돈다")
        return 2
    rows, I = run(lo, hi, a.code, a.day, a.nf, a.cap, a.keep, 2.0 if a.fee2 else 1.0, a.cdall)
    print("ops3 %s %s ~ %s · %s 낮 %.1f · 밤 %.1f · 한도 %.1f · CD %.1f%s%s" % ("잠근 기간" if a.lock else "찾는 기간", lo, hi, a.code, a.day, a.nf, a.cap, a.keep,
                                                                 " · 비용 두 배" if a.fee2 else "", " · 후보의 노는 돈 모두 CD" if a.cdall else ""))
    n_go = sum(1 for u in I["U"].values() if u["go"])
    print("  산 날 %d(10:00 값이 없어 9시 1분 모델 값으로 둔 날 %d%s · 저가 ~ 고가로 잘린 날 %d) · 밤 B %d · 주문한 날 기준 %d / 후보 %d" % (
        n_go, len(I["nolate"]), (" " + ",".join(I["nolate"])) if I["nolate"] else "", len(I["clipped"]), I["cand"]["밤"], I["base"]["주문 날"], I["cand"]["주문 날"]))
    sb, mb, sc, mc = report(rows)
    k1, k2 = mc < mb - 1e-9, sc < sb - 5.0
    print("  깨진 것의 조건: 후보의 폭이 기준보다 깊다 %s · 후보의 복리 합이 기준보다 5%%p 넘게 작다 %s" % ("예" if k1 else "아니오", "예" if k2 else "아니오"))
    print("  덜 잃는 쪽의 선: 폭 %s(%.2f → %.2f) · 가장 나쁜 날 %s · 합이 기준의 90%% 이상 %s" % (
        "줄었다" if mc > mb else "안 줄었다", mb, mc, "줄었다" if min(r[2] for r in rows) > min(r[1] for r in rows) else "안 줄었다",
        ("예(%.0f%%)" % (sc / sb * 100) if sc >= 0.9 * sb else "아니오(%.0f%%)" % (sc / sb * 100)) if sb > 0 else ("기준 합 ≤ 0 — 후보 합 %+.2f이 더 %s" % (sc, "크다" if sc >= sb else "작다"))))
    if I["nolate"]:
        sub = [r for r in rows if r[0] not in set(I["nolate"])]
        report(sub, "10:00 값 없는 날을 뺀")
    if a.skip:
        ms = set(a.skip.split(","))
        sub = [r for r in rows if r[0][:6] not in ms]
        report(sub, "%s을 뺀" % a.skip)
    plain = a.code == C.CODE and not a.fee2 and not a.cdall and not a.tag and not a.a and not a.b and (a.day, a.nf, a.cap, a.keep) == (0.7, 0.5, 0.7, 0.3)
    against = a.against or (FROZEN if (plain and not a.lock) else None)
    if against and os.path.exists(against):
        txt, worst, over, om, ot = C.compare(rows, C.read_dbc(against))
        print(" 맞대기(%s)\n%s" % (os.path.relpath(against, C.ROOT), txt))
    out = a.csv or (os.path.join(C.OUT, "ops3_nightonly_lock%s.csv" % (("_" + a.tag) if a.tag else "")) if a.lock else
                    os.path.join(C.OUT, "ops3_nightonly_find_mine%s.csv" % (("_" + a.tag) if a.tag else "")))
    if not plain and not a.tag and not a.csv:
        out = None
    if out:
        C.write_dbc(out, rows)
        print("  → " + os.path.relpath(out, C.ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
