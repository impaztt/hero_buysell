"""팀 9 셋째 바퀴 · penops 검증 — ops2_nbtime1500(밤 B를 15:00의 코스닥 지수로 판정)의 독립 재계산. 주문 없음.

규칙 글: 앞날 VIX ≥ 20인 날만. 15:00에 끝난 코스닥 지수 1분봉(14:59 봉)의 종가로
  z = (지수 ÷ 전날 종가 − 1) × 100 ÷ 직전 5일 지수 하루 폭((고 − 저) ÷ 시 %) 평균.  z < −0.8이면 그날 종가 단일가에 229200을
  계좌 × min(0.7, 0.5 × vw)만큼 사서 다음 날 시가 단일가에 판다(매수 값 = 종가 × (1 + (반 칸 + 0.05)%), 수수료 한쪽 0.015%).
  지수 봉이 빠진 분은 30분 안의 앞선 값을 쓴다. 기준 = 일봉 종가로 판정한 지금의 밤 B.
  다른 사는 법(--buy mkt): 15:00에 끝난 229200 1분봉 종가 + 한 칸에 바로 산다(1분봉은 그날 일봉 시가에 맞춘다).
손익은 산 날에 적는다(계좌 대비 % = 넣는 비율 × 밤 손익). 다음 날 시가가 범위 안에 있는 밤만 센다.

  python3 -m sim.t9.r3_penops_ops2                  # 찾는 기간(2025-12-01 ~ 2026-06-30) → 얼린 쪽의 날마다 값과 맞댄다
  python3 -m sim.t9.r3_penops_ops2 --lock           # 잠근 기간(2026-07-01 ~ 2026-12-24) → collect/data/team9/r3/ops2_nbtime1500_lock.csv
  --buy mkt · --T 1430 · --c -0.7 · --fee2 · --code 233740(선 6) · --book sell(손익을 판 날에 적기)
"""
import argparse
import os
import sys

from sim.t9 import r3_penops_common as C

FIND = ("20251201", "20260630")
LOCK = ("20260701", "20261224")
FROZEN = {"close": os.path.join(C.DATA, "team9", "r2_pensionops", "ops2_nbtime1500.csv"),
          "mkt": os.path.join(C.DATA, "team9", "r2_pensionops", "ops2_nbtime1500_mkt.csv")}


def run(a, b, T="1500", c=-0.8, buy="close", code=C.CODE, x=1.0, book="buy", cap=0.7, nf=0.5, etf_back=30):
    E, N = C.Daily(code), C.Night()
    IM = C.idx_min(a, b)
    MB = C.min_bars(code, a, b) if buy == "mkt" else {}
    rows, info = [], {"days": 0, "vix": 0, "base": [], "cand": [], "miss": [], "wrong": [], "both": [], "gap": [], "nojudge": [], "near": [], "det": []}
    pend = {}
    for d in sorted(IM):
        if d not in E.B or d not in N.K:
            continue
        n = E.nxt.get(d)
        if not n or n > b:
            continue
        m = N.morning(d)
        if not m:
            continue
        info["days"] += 1
        prev, w5, vix = m
        zc = N.z_close(d)
        bar, gap = C.bar_ending(IM[d], T, back=30)
        zt = (bar[1] / prev - 1) * 100 / w5 if bar else None
        if bar is None:
            info["nojudge"].append(d)
        elif gap:
            info["gap"].append((d, gap))
        vok = vix >= 20
        info["vix"] += vok
        gb = bool(vok and zc is not None and zc < c)
        gc = bool(vok and zt is not None and zt < c)
        if vok and zt is not None and abs(zt - c) <= 0.15:
            info["near"].append((d, zt, zc))
        wt = min(cap, nf * E.vw(d))
        r_close = C.night_ret(E, d, None, x)
        r_c = r_close
        if buy == "mkt" and gc:
            mb = MB.get(d)
            # 규칙 글은 '15:00에 끝난 229200 1분봉 종가 + 한 칸'뿐이고 그 봉이 없을 때를 적지 않았다.
            # 찾는 기간의 2026-06-08(14:37 ~ 15:06 봉 없음)에서 얼린 쪽과 갈려, 지수와 같이 '30분 안의 앞선 값'으로 읽기로 맞췄다(etf_back).
            pb, pgap = C.bar_ending(mb, T, back=etf_back) if mb else (None, None)
            if pb is not None and pgap:
                info.setdefault("mktgap", []).append((d, pgap))
            if pb is None:
                info.setdefault("nomkt", []).append(d)            # 그 분의 229200 값이 없으면 종가 단일가로 산 것으로 둔다
            else:
                k = E.B[d][0] / mb[0][1]
                r_c = C.night_ret(E, d, pb[4] * k + x * C.tick(E.B[d][0]), x)
        vb, vc = (wt * r_close if gb else 0.0), (wt * r_c if gc else 0.0)
        if gb:
            info["base"].append((d, vb))
        if gc:
            info["cand"].append((d, vc))
        if gb and gc:
            info["both"].append(d)
        if gb and not gc:
            info["miss"].append((d, vb))
        if gc and not gb:
            info["wrong"].append((d, vc))
        if vok:
            info["det"].append((d, vix, zt, zc, gb, gc, wt, r_close, r_c))
        key = d if book == "buy" else n
        pend[key] = (pend.get(key, (0.0, 0.0))[0] + vb, pend.get(key, (0.0, 0.0))[1] + vc)
        pend.setdefault(d, (0.0, 0.0))
    rows = [(d, v[0], v[1]) for d, v in sorted(pend.items())]
    return rows, info


def report(rows, I, c):
    sb, sc = sum(r[1] for r in rows), sum(r[2] for r in rows)
    nb = len(I["base"])
    print("  날 %d(앞날 VIX ≥ 20인 날 %d) · 종가 판정 밤 %d(합 %+.2f%%) · 15시 판정 밤 %d(합 %+.2f%%%s) · 차이 %+.2f%%p" % (
        I["days"], I["vix"], nb, sb, len(I["cand"]), sc, (", 기준의 %.0f%%" % (sc / sb * 100)) if sb > 0 else "", sc - sb))
    print("  같은 밤 %d/%d%s · 놓친 밤 %d(%+.2f%%)%s · 잘못 산 밤 %d(%+.2f%%)%s" % (
        len(I["both"]), nb, (" (%.0f%%)" % (len(I["both"]) / nb * 100)) if nb else "",
        len(I["miss"]), sum(v for _, v in I["miss"]), (" " + ",".join(d for d, _ in I["miss"])) if I["miss"] else "",
        len(I["wrong"]), sum(v for _, v in I["wrong"]), (" " + ",".join("%s(%+.2f)" % t for t in I["wrong"])) if I["wrong"] else ""))
    print("  지수 봉이 빠져 앞선 값을 쓴 날 %d%s · 30분 안에 값이 없어 판정 못 한 날 %d%s · 문턱 ±0.15 안(VIX ≥ 20) %d일" % (
        len(I["gap"]), (" " + ",".join("%s(%d분)" % t for t in I["gap"][:8])) if I["gap"] else "", len(I["nojudge"]),
        (" " + ",".join(I["nojudge"][:8])) if I["nojudge"] else "", len(I["near"])))
    if I.get("mktgap"):
        print("  ! 15시 229200 봉이 빠져 앞선 값을 쓴 밤: " + ",".join("%s(%d분)" % t for t in I["mktgap"]))
    if I.get("nomkt"):
        print("  ! 15시 229200 값이 없어 종가 단일가로 둔 밤: " + ",".join(I["nomkt"]))
    # 얼린 쪽이 적은 '깨진 것'
    wr = sum(v for _, v in I["wrong"])
    k1 = (len(I["both"]) < 0.8 * nb) if nb else None
    k2 = (sc < 0.8 * sb) if sb > 0 else None
    k3 = (wr < -0.5 * sb) if sb > 0 else (wr < 0 if I["wrong"] else False)
    f = lambda v: "가릴 수 없음" if v is None else ("예" if v else "아니오")
    print("  깨진 것의 조건: 종가 판정 밤의 80%% 미만 %s · 합이 기준의 80%% 미만 %s · 잘못 산 밤 손실이 기준 합의 절반 넘음 %s" % (f(k1), f(k2), f(k3)))
    return k1, k2, k3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lock", action="store_true")
    ap.add_argument("--T", default="1500")
    ap.add_argument("--c", type=float, default=-0.8)
    ap.add_argument("--buy", default="close", choices=("close", "mkt"))
    ap.add_argument("--code", default=C.CODE)
    ap.add_argument("--cap", type=float, default=0.7)
    ap.add_argument("--nf", type=float, default=0.5)
    ap.add_argument("--fee2", action="store_true")
    ap.add_argument("--book", default="buy", choices=("buy", "sell"))
    ap.add_argument("--tag", default="")
    ap.add_argument("--csv")
    ap.add_argument("--against")
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--etf-back", type=int, default=30, help="mkt 판에서 229200 봉이 빠진 분에 몇 분 앞의 값까지 쓰는가")
    a = ap.parse_args()
    lo, hi = LOCK if a.lock else FIND
    rows, I = run(lo, hi, a.T, a.c, a.buy, a.code, 2.0 if a.fee2 else 1.0, a.book, a.cap, a.nf, a.etf_back)
    print("ops2 %s %s ~ %s · T %s · c %.1f · 사는 법 %s · %s%s" % ("잠근 기간" if a.lock else "찾는 기간", lo, hi, a.T, a.c, a.buy, a.code, " · 비용 두 배" if a.fee2 else ""))
    report(rows, I, a.c)
    if a.detail:
        for (d, vix, zt, zc, gb, gc, wt, rc, rm) in I["det"]:
            if gb or gc or (zt is not None and abs(zt - a.c) <= 0.3):
                print("    %s VIX %.1f · z(T) %s · z(종가) %+.2f · 종가 판정 %s · T 판정 %s · 넣는 비율 %.3f · 밤 %+.2f%% (후보의 산 값으로 %+.2f%%)" % (
                    d, vix, ("%+.2f" % zt) if zt is not None else "없음", zc, "산다" if gb else "-", "산다" if gc else "-", wt, rc, rm))
    plain = a.T == "1500" and a.c == -0.8 and a.code == C.CODE and not a.fee2 and not a.tag and a.book == "buy" and a.cap == 0.7 and a.nf == 0.5
    against = a.against or (FROZEN[a.buy] if (plain and not a.lock) else None)
    if against and os.path.exists(against):
        txt, worst, over, om, ot = C.compare(rows, C.read_dbc(against))
        print(" 맞대기(%s)\n%s" % (os.path.relpath(against, C.ROOT), txt))
    suf = ("_mkt" if a.buy == "mkt" else "") + (("_" + a.tag) if a.tag else "")
    out = a.csv or (os.path.join(C.OUT, "ops2_nbtime1500%s_lock.csv" % suf) if a.lock else os.path.join(C.OUT, "ops2_nbtime1500%s_find_mine.csv" % suf))
    if not plain and not a.tag and not a.csv:
        out = None
    if out:
        C.write_dbc(out, rows)
        print("  → " + os.path.relpath(out, C.ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
