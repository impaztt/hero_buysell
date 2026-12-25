"""팀 9 셋째 바퀴 · penops 검증 — 등록부의 선 3 · 5 · 6과 '깨진 것'의 둘레를 재는 덧셈. 주문 없음. 값을 고르지 않는다(전부 적는다).

  python3 -m sim.t9.r3_penops_check            # 전부(약 1분) → 화면. 결과 파일은 > collect/data/team9/r3/penops_checks.txt 로 받는다
  python3 -m sim.t9.r3_penops_check A B        # 묶음만(A 맞대기 · B ops1 · C ops2 · D ops3)

잠근 기간을 한 번 연 뒤에만 돌린다(여기의 표는 모두 잠근 기간을 읽는다).
"""
import os
import sys

os.environ.setdefault("T5_ROLE", "verify")          # A2에서 시험대의 지금 추천(t5_final)을 잠근 기간까지 돌려 내 구성과 맞댄다

from sim.t9 import r3_penops_common as C  # noqa: E402
from sim.t9 import r3_penops_ops1 as O1  # noqa: E402
from sim.t9 import r3_penops_ops2 as O2  # noqa: E402
from sim.t9 import r3_penops_ops3 as O3  # noqa: E402


def stat(rows):
    b, c = [r[1] for r in rows], [r[2] for r in rows]
    df = [y - x for x, y in zip(b, c)]
    return {"n": len(rows), "base": sum(b), "cand": sum(c), "diff": sum(df), "m": C.mean(df), "t": C.tstat(df), "pos": sum(1 for x in df if x > 0),
            "wb": min(b) if b else 0.0, "wc": min(c) if c else 0.0, "mb": C.mdd_add(b), "mc": C.mdd_add(c)}


def pct(s):
    return ("%4.0f%%" % (s["cand"] / s["base"] * 100)) if s["base"] > 0 else "  (기준 ≤ 0)"


def line1(nm, s):
    print("  %-34s %3d일 · 기준 %+6.2f → 후보 %+6.2f(%s) · 차이 %+6.2f%%p · 하루 %+.4f · t %+5.2f · 차이 > 0인 날 %d · 가장 나쁜 날 %+.2f → %+.2f · 폭 %+.1f → %+.1f" % (
        nm, s["n"], s["base"], s["cand"], pct(s), s["diff"], s["m"], s["t"], s["pos"], s["wb"], s["wc"], s["mb"], s["mc"]))


# ---------------------------------------------------------------- A 맞대기
def part_a():
    print("\n[A] 내 계산의 재료를 다른 길과 맞댐(잠근 기간 포함)")
    from sim.t9 import r2_critic_lib as K                          # 반박 역할이 원자료에서 따로 짠 산 날(시험대와 132일 끝자리까지 같음)
    E = C.Daily("229200")
    mine = {g["d"]: g for g in C.buy_days(E, "20231221", "20261224", 0.7)}
    KE = K.Etf("229200", lock="20261224")
    theirs = {g["d"]: g for g in K.buy_days(KE, 0.7, "20231221", "20261224")}
    both = sorted(set(mine) & set(theirs))
    mx = max(max(abs(mine[d]["px"] / theirs[d]["px"] - 1) * 100, abs(mine[d]["w"] - theirs[d]["w"]), abs(mine[d]["base"] - theirs[d]["base"])) for d in both)
    print("  A1 산 날(229200, 2023-12-21 ~ 2026-12-24): 내 쪽 %d · r2_critic_lib %d · 같이 %d · 산 값 · 넣는 돈 · 손익의 가장 큰 차이 %.6f" % (len(mine), len(theirs), len(both), mx))
    sys.path.insert(0, os.path.join(C.ROOT, "sim", "day_strats"))
    import t5_final as F                                           # 시험대의 지금 추천(얼린 스크립트도 그 갈래의 lib도 아니다)
    for a, b in (("20231221", "20250630"), ("20250701", "20261224")):
        U, _, _ = O3.units("229200", a, b)
        A, _ = O3.account(U, O3.cd_moves(), a, b, 0.7, 0.5, 0.7, 0.3)
        B = F.daily("pen", a, b, nf=0.5, rest=False)
        ds = sorted(set(A) & set(B))
        mx = max(abs(A[d] - B[d]) for d in ds)
        print("  A2 구성(9시 1분 모델 값, 낮 0.7 + 밤 B 0.5 + CD 30%%) %s ~ %s: 내 쪽 %d일 · t5_final.daily %d일 · 하루 차이 가장 큰 값 %.5f%%p · 복리 합 %+.2f / %+.2f" % (
            a, b, len(A), len(B), mx, C.comp([A[d] for d in ds])[0], C.comp([B[d] for d in ds])[0]))


# ---------------------------------------------------------------- B ops1
def part_b():
    lo, hi = O1.LOCK
    print("\n[B] ops1_late0930 — 잠근 기간 %s ~ %s (1분봉, 229200 × 0.7)" % (lo, hi))
    print(" B1 시각을 옮겨 보기(등록된 여덟 시각 전부. 고르려는 것이 아니다)")
    for T in ("0902", "0905", "0910", "0920", "0930", "0940", "0950", "1000"):
        rows, _, _ = O1.run(lo, hi, T)
        line1("T %s" % T, stat(rows))
    print(" B1b 같은 표, 찾는 기간(2025-12-01 ~ 2026-06-30. 얼린 쪽이 이미 본 값 — 견주기용)")
    for T in ("0905", "0920", "0930", "0940", "1000"):
        rows, _, _ = O1.run(O1.FIND[0], O1.FIND[1], T)
        line1("T %s" % T, stat(rows))
    print(" B2 늦게 연 날(2026-11-19, 10시 개장)을 연 뒤 30분(10:30)으로 옮겨 넣으면")
    rows, notes, _ = O1.run(lo, hi, "0930", shift_late=True)
    line1("T 0930 + 11-19는 1030", stat(rows))
    r19 = [r for r in rows if r[0] == "20261119"]
    if r19:
        print("     2026-11-19: 기준 %+.3f · 후보 %+.3f" % (r19[0][1], r19[0][2]))
    print(" B3 비용 두 배(수수료 · 한 칸 · 9시 1분 모델의 늦는 값 모두 두 배)")
    rows, _, _ = O1.run(lo, hi, "0930", x=2.0)
    line1("T 0930 × 2", stat(rows))
    print(" B4 다른 종목(같은 판정 · 같은 규칙. 넣는 돈은 그 종목의 vw × 괄호 안의 비율)")
    for code, fr in (("232080", 0.7), ("233740", 1.0), ("233160", 1.0), ("122630", 1.0), ("069500", 0.7)):
        try:
            rows, notes, _ = O1.run(lo, hi, "0930", code=code, frac=fr)
        except OSError as e:
            print("  %s 자료 없음(%s)" % (code, e))
            continue
        line1("%s(× %.1f)" % (code, fr), stat(rows))
    print(" B5 어디서 갈렸나: 산 값을 셋으로 — 9시 1분 모델 값 / 9시 1분의 실제 값(9:00 봉 종가 + 한 칸) / 9:30 값 + 한 칸")
    E = C.Daily("229200")
    for nm, (a, b) in (("찾는 기간", O1.FIND), ("잠근 기간", O1.LOCK)):
        G = C.buy_days(E, a, b, 0.7)
        M = C.min_bars("229200", a, b)
        r1, r2, r3, n = [], [], [], 0
        slip_model, slip_901, drift = [], [], []
        for g in G:
            bars = M.get(g["d"])
            if not bars or bars[0][0] != "0900":
                continue
            k = g["o"] / bars[0][1]
            b901, _ = C.bar_ending(bars, "0901")
            b930, _ = C.bar_ending(bars, "0930", back=5)
            if not b901 or not b930:
                continue
            p901, p930 = b901[4] * k + C.tick(g["o"]), b930[4] * k + C.tick(g["o"])
            r1.append(g["w"] * C.ret(g["px"], g["c"]))
            r2.append(g["w"] * C.ret(p901, g["c"]))
            r3.append(g["w"] * C.ret(p930, g["c"]))
            slip_model.append((g["px"] / g["o"] - 1) * 100)
            slip_901.append((p901 / g["o"] - 1) * 100)
            drift.append((p930 / p901 - 1) * 100)
        print("  %s %d일: 모델 값 %+.2f%% · 9시 1분 실제 %+.2f%% · 9:30 %+.2f%% | 시가 → 모델 값 평균 %+.3f%% · 시가 → 9시 1분 실제 %+.3f%% · 9시 1분 → 9:30 평균 %+.3f%%(t %+.1f, 오른 날 %d/%d)" % (
            nm, len(r1), sum(r1), sum(r2), sum(r3), C.mean(slip_model), C.mean(slip_901), C.mean(drift), C.tstat(drift), sum(1 for x in drift if x > 0), len(drift)))
    print(" B6 잠근 기간의 날마다(차이가 큰 순)")
    rows, _, det = O1.run(lo, hi, "0930")
    D = {x[0]: x for x in det}
    for d, b, c in sorted(rows, key=lambda r: r[2] - r[1])[:8]:
        print("    %s 기준 %+.3f · 후보 %+.3f · 차이 %+.3f · 넣는 비율 %.3f · 모델 값 %.1f → 9:30 값 %.1f(%+.2f%%)" % (d, b, c, c - b, D[d][1], D[d][3], D[d][4], (D[d][4] / D[d][3] - 1) * 100))
    df = sorted((c - b for _, b, c in rows))
    print("    가장 나쁜 3일을 빼면 차이 %+.2f%%p · 가장 좋은 3일을 빼면 %+.2f%%p" % (sum(df[3:]), sum(df[:-3])))
    print(" B7 10시에 사면(1시간봉의 9시 봉 종가 + 한 칸, 2026년의 산 날 — 얼린 쪽의 '늦으면' 숫자)")
    H = C.hour_bars("229200", "20260101", "20261224")
    G = C.buy_days(E, "20260101", "20261224", 0.7)
    for nm, a, b in (("2026 상반기", "20260101", "20260630"), ("2026 하반기", "20260701", "20261224"), ("2026 전체", "20260101", "20261224")):
        rows = []
        for g in G:
            hb = H.get(g["d"], {}).get("0900")
            if not (a <= g["d"] <= b) or not hb:
                continue
            k = g["o"] / hb[0]
            rows.append((g["d"], g["w"] * g["base"], g["w"] * C.ret(hb[3] * k + C.tick(g["o"]), g["c"])))
        line1("T 1000(1시간봉) %s" % nm, stat(rows))


# ---------------------------------------------------------------- C ops2
def part_c():
    lo, hi = O2.LOCK
    print("\n[C] ops2_nbtime1500 — 잠근 기간 %s ~ %s (코스닥 지수 1분봉)" % (lo, hi))
    print(" C1 시각 · 문턱을 옮겨 보기(등록된 값 전부)")
    for T, c in (("1430", -0.8), ("1500", -0.8), ("1510", -0.8), ("1519", -0.8), ("1500", -0.7), ("1500", -0.9)):
        rows, I = O2.run(lo, hi, T, c)
        # 문턱을 옮긴 줄의 기준은 같은 문턱의 종가 판정이다(run이 그렇게 낸다)
        print("  T %s · c %+.1f: 종가 판정 밤 %d(%+.2f%%) · T 판정 밤 %d(%+.2f%%) · 같은 밤 %d · 놓친 밤 %d(%+.2f) · 잘못 산 밤 %d(%+.2f)" % (
            T, c, len(I["base"]), sum(v for _, v in I["base"]), len(I["cand"]), sum(v for _, v in I["cand"]), len(I["both"]),
            len(I["miss"]), sum(v for _, v in I["miss"]), len(I["wrong"]), sum(v for _, v in I["wrong"])))
    print(" C2 등록한 다른 사는 법(15:00 시장가) · 비용 두 배")
    for nm, kw in (("종가 단일가", {}), ("15:00 시장가", {"buy": "mkt"}), ("종가 단일가 × 비용 2", {"x": 2.0}), ("15:00 시장가 × 비용 2", {"buy": "mkt", "x": 2.0})):
        rows, I = O2.run(lo, hi, **kw)
        print("  %-22s 기준 %+.2f%% → 후보 %+.2f%% · 차이 %+.2f%%p (밤 %d)" % (nm, sum(r[1] for r in rows), sum(r[2] for r in rows), sum(r[2] - r[1] for r in rows), len(I["cand"])))
    print(" C3 VIX 조건을 떼고 '급락 판정'만 보면(사건 수를 늘려 '같은 날을 고르는가'만 잰다. 손익은 보지 않는다)")
    E, N = C.Daily("229200"), C.Night()
    for nm, (a, b) in (("찾는 기간", O2.FIND), ("잠근 기간", O2.LOCK), ("둘 합쳐", (O2.FIND[0], O2.LOCK[1]))):
        IM = C.idx_min(a, b)
        nb = nt = both = 0
        dz, near, flips, vixdays, vixsame = [], 0, [], 0, 0
        for d in sorted(IM):
            m = N.morning(d)
            if not m or d not in N.K:
                continue
            bar, gap = C.bar_ending(IM[d], "1500", back=30)
            if not bar:
                continue
            zt, zc = (bar[1] / m[0] - 1) * 100 / m[1], N.z_close(d)
            dz.append(zc - zt)
            gb, gt = zc < -0.8, zt < -0.8
            nb, nt, both = nb + gb, nt + gt, both + (gb and gt)
            near += abs(zt + 0.8) <= 0.15
            if gb != gt:
                flips.append("%s(15시 %+.2f → 종가 %+.2f%s)" % (d, zt, zc, ", VIX %.1f" % m[2]))
            if m[2] >= 20:
                vixdays += 1
                vixsame += gb == gt
        import statistics as st
        print("  %s %d일: 종가로 급락 %d · 15시로 급락 %d · 같은 날 %d(종가 급락의 %s) · 15시 → 종가 z 변화의 표준편차 %.3f(가장 큰 |변화| %.2f) · 문턱 ±0.15 안 %d일 · VIX ≥ 20인 %d일 가운데 판정이 같은 날 %d" % (
            nm, len(dz), nb, nt, both, ("%.0f%%" % (both / nb * 100)) if nb else "-", st.pstdev(dz), max(abs(x) for x in dz), near, vixdays, vixsame))
        if flips:
            print("     갈린 날: " + " · ".join(flips))
    print(" C4 자료: 지수 1분봉의 15:20 뒤 마지막 값 대 일봉 종가(0.05% 넘게 다른 날) · 15:00 봉이 빠진 날")
    IM = C.idx_min(lo, hi)
    bad, gapd, late = [], [], []
    for d in sorted(IM):
        if d not in N.K:
            continue
        last = IM[d][-1][1]
        if abs(last / N.K[d][3] - 1) > 0.0005:
            bad.append("%s(%.2f 대 %.2f)" % (d, last, N.K[d][3]))
        bar, gap = C.bar_ending(IM[d], "1500", back=30)
        if bar is None or gap:
            gapd.append("%s(%s)" % (d, "없음" if bar is None else "%d분" % gap))
        if IM[d][0][0] != "0900" or IM[d][-1][0] > "1535":
            late.append("%s(%s ~ %s)" % (d, IM[d][0][0], IM[d][-1][0]))
    print("  %d일 가운데 종가가 다른 날 %d%s · 15:00 봉이 빠진 날 %d%s · 여닫는 시각이 다른 날 %s" % (len(IM), len(bad), (" " + ",".join(bad[:5])) if bad else "", len(gapd), (" " + ",".join(gapd)) if gapd else "", ",".join(late) or "없음"))
    for d in ("20261119",):
        if d in IM and N.morning(d):
            m = N.morning(d)
            zs = []
            for T in ("1500", "1600"):
                bar, gap = C.bar_ending(IM[d], T, back=30)
                zs.append("%s %s" % (T, ("%+.2f" % ((bar[1] / m[0] - 1) * 100 / m[1])) if bar else "없음"))
            print("  늦게 닫은 날 %s(앞날 VIX %.1f): z %s · 종가 %+.2f — 글자대로 15:00에 보면 종가 단일가(16:20 ~ 16:30)까지 1시간 반이 남는다" % (d, m[2], " · ".join(zs), N.z_close(d)))


# ---------------------------------------------------------------- D ops3
def part_d():
    lo, hi = O3.LOCK
    print("\n[D] ops3_nightonly — 잠근 기간 %s ~ %s (복리)" % (lo, hi))

    def show(nm, rows):
        b, c = [r[1] for r in rows], [r[2] for r in rows]
        (sb, mb), (sc, mc) = C.comp(b), C.comp(c)
        df = [y - x for x, y in zip(b, c)]
        print("  %-30s %3d일 · 기준 %+6.2f%%(폭 %5.2f · 가장 나쁜 날 %+.2f) → 후보 %+6.2f%%(폭 %5.2f · %+.2f) · 합 차이 %+6.2f%%p · 날마다 차이 t %+.2f · 깨진 것: 폭 %s / 합 −5%%p %s" % (
            nm, len(rows), sb, mb, min(b), sc, mc, min(c), sc - sb, C.tstat(df), "예" if mc < mb else "아니오", "예" if sc < sb - 5 else "아니오"))

    rows, I = O3.run(lo, hi)
    print(" D1 얼린 값 그대로 · 비용 두 배 · 참고(노는 돈 모두 CD)")
    show("얼린 값", rows)
    show("비용 두 배", O3.run(lo, hi, x=2.0)[0])
    show("참고: 후보의 노는 돈 모두 CD", O3.run(lo, hi, cdall=True)[0])
    print(" D2 기간을 갈라(같은 계좌를 이어 굴린 날마다 값에서 그 구간만 곱함)")
    for nm, a, b in (("2025 하반기", "20250701", "20251231"), ("2026 상반기", "20260101", "20260630"), ("2026 하반기", "20260701", "20261224"),
                     ("2026-03 ~ 04를 뺀", None, None), ("10:00 값 없는 날을 뺀", None, None)):
        if a:
            sub = [r for r in rows if a <= r[0] <= b]
        elif "03" in nm:
            sub = [r for r in rows if r[0][:6] not in ("202603", "202604")]
        else:
            sub = [r for r in rows if r[0] not in set(I["nolate"])]
        show(nm, sub)
    print(" D3 낮 층만: 산 날에 9시 1분 모델 값 대 10:00의 실제 값(계좌 대비 %의 합, 넣는 비율 0.7 × vw)")
    E = C.Daily("229200")
    H = C.hour_bars("229200")
    for nm, a, b in (("찾는 기간 2023-12-21 ~ 2025-06", "20231221", "20250630"), ("2025 하반기", "20250701", "20251231"), ("2026 상반기", "20260101", "20260630"),
                     ("2026 하반기", "20260701", "20261224"), ("잠근 기간 전체", lo, hi)):
        rr = []
        for g in C.buy_days(E, a, b, 0.7):
            hb = H.get(g["d"], {}).get("0900")
            if not hb:
                continue
            k = g["o"] / hb[0]
            px = min(max(hb[3] * k, g["l"]), g["h"]) + C.tick(g["o"])
            rr.append((g["d"], g["w"] * g["base"], g["w"] * C.ret(px, g["c"])))
        line1(nm, stat(rr))
    print(" D4 다른 종목(선 6): 쌍둥이 232080(퇴직연금 꼴 그대로) · 233740(일반 꼴: 낮 1.0 · 밤 0.5 · 한도 1.0 · CD 없음)")
    for nm, kw in (("232080 0.7 / 0.5 / CD 0.3", dict(code="232080")), ("233740 1.0 / 0.5 / CD 0", dict(code="233740", day=1.0, cap=1.0, keep=0.0))):
        try:
            r2, I2 = O3.run(lo, hi, **kw)
        except OSError as e:
            print("  %s 자료 없음(%s)" % (nm, e))
            continue
        show(nm, r2)
        print("       10:00 값 없는 산 날 %d" % len(I2["nolate"]))
    print(" D5 시작 날을 옮겨도(계좌를 그날 새로 시작) 같은가")
    for a in ("20250701", "20251001", "20260102", "20260401", "20260701"):
        show("%s ~" % a, O3.run(a, hi)[0])


def main():
    want = [x.upper() for x in sys.argv[1:]] or ["A", "B", "C", "D"]
    for k, f in (("A", part_a), ("B", part_b), ("C", part_c), ("D", part_d)):
        if k in want:
            f()
    return 0


if __name__ == "__main__":
    sys.exit(main())
