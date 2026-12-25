"""팀 9 둘째 바퀴 · pensionops · H4 · H5 · H7: 손 주문하는 사람의 구성, 칸 A의 낮 몫, 쉰 날 뒤 CD로 옮기기(판 돈 재사용 가정). 주문 없음.

  python3 -m sim.t9.r2_pensionops_compose            # 표 전부(탐색자: 일봉 2025-06-30까지, 1시간봉 값은 2025-06-30까지의 산 날에만 쓴다)
계산은 sim/t9/r2_pensionops_lib.compose(t5_final.daily("pen")와 날마다 같음을 확인한 것). 결과 CSV는 collect/data/team9/r2_pensionops/.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim.t9 import r2_pensionops_lib as P  # noqa: E402
from sim.t9 import r2_pensionops_late as LT  # noqa: E402
from sim import exit_study as X  # noqa: E402

A, B = "20220101", P.LOCK_DAY
SEG = (("2022", "20220101", "20221231"), ("2023", "20230101", "20231231"), ("2024", "20240101", "20241231"), ("2025상", "20250101", "20250630"))


def px_at(T="1000", a="20231221", b=P.LOCK_DAY):
    """{산 날: T시에 시장가로 산 값(1시간봉, 일봉 시가에 맞춤, + 한 칸)} 과 한 단위의 늦는 값 평균 %(넣은 돈으로 무게)"""
    b = P.clamp(b, P.LOCK_HOUR)
    G = LT.buy_days(P.CODE, a, b)
    HP = LT.hpaths(P.CODE, G)
    px, late = {}, []
    for g in G:
        Bs = HP.get(g["d"])
        if not Bs or len(Bs) < 5:
            continue
        v = {x[0]: x[4] for x in Bs}
        if T in v:
            p = min(g["h"], max(g["l"], v[T])) + g["tk"]
            px[g["d"]] = p
            late.append((g["w"], g["base"] - X.ret(p, g["c"])))
    sw = sum(w for w, _ in late)
    return px, (sum(w * x for w, x in late) / sw if sw else 0.0), len(late)        # 넣은 돈으로 무게를 준 평균(계좌에 미치는 크기)


def row(nm, R, R2, base=None, info=None, a="0", b="9"):
    s, s2 = P.stats(R, a, b), P.stats(R2, a, b)
    seg = " ".join("%s %+.1f" % (k, P.stats(R, x, y)["합"]) for k, x, y in SEG if P.stats(R, x, y)["n"] and a <= x)
    t = ""
    if base is not None:
        ds = [d for d in sorted(R) if a <= d <= b]
        m, tt = P.paired([R[d] for d in ds], [base[d] for d in ds])
        t = " · 기준과의 차 하루 %+.4f(t %+.1f)" % (m, tt)
    i = ""
    if info:
        i = " | 낮 %d · 밤 %d · 주문 날 %.1f/월 · 주문 %.1f건/월" % (info["낮"], info["밤"], info["주문 날/월"], info["주문/월"])
        if info.get("못 산 낮 몫 %") or info.get("못 산 밤 몫 %"):
            i += " · 못 산 낮 몫 %.0f%% · 못 산 밤 몫 %.0f%%" % (info["못 산 낮 몫 %"], info["못 산 밤 몫 %"])
    print("  %-34s 합 %+6.1f%% 1년 %+5.1f 폭 %5.1f 최악일 %5.2f 10일 빼면 %+6.1f | 비용 두 배 %+6.1f%% 폭 %5.1f | %s%s%s" % (
        nm, s["합"], s["1년"], s["폭"], s["최악일"], s["no10"], s2["합"], s2["폭"], seg, t, i))
    return s, s2


def save(name, base, R):
    return P.write_csv(name, [(d, base[d], R[d]) for d in sorted(R) if d in base])


def main():
    n = 0
    print("퇴직연금 229200 · %s ~ %s · 복리 합 %%" % (A, B))
    i0 = {}
    C1 = P.compose(A, B, info=i0)
    C1x = P.compose(A, B, x=2.0)

    print("\n== H7 손 주문 세 사람의 구성 ==")
    row("C1 9시 5분 안(지금 추천)", C1, C1x, info=i0)
    for late in (0.05, 0.10):
        i = {}
        R = P.compose(A, B, late=late, info=i)
        row("C2 9시 30분까지(늦는 값 %.2f)" % late, R, P.compose(A, B, late=late, x=2.0), C1, i)
        save("h7_C2_late%.2f" % late, C1, R)
        n += 1
    px10, d10, n10 = px_at("1000", b=P.LOCK_HOUR)          # 늦는 값은 1시간봉 잠금(2025-12-31)까지의 산 날로 잰다. 구성에는 2025-06-30까지만 쓰인다
    print("  (1시간봉 산 날 %d일에서 잰 10시의 늦는 값: 한 단위 평균 %+.3f%%, 넣은 돈으로 무게를 줌)" % (n10, d10))
    i = {}
    R = P.compose(A, B, late=d10, info=i)
    C2x = R
    row("C2x 10시에야(늦는 값 %.2f를 5년 내내)" % d10, R, P.compose(A, B, late=d10, x=2.0), C1, i)
    save("h7_C2x_late10", C1, R)
    n += 1
    for cid, nm, o in (("C3a", "C3a 15:20에만 봄: 밤 B + CD 30%", dict(day=0.0)), ("C3b", "C3b 같은 것 + 노는 돈 모두 CD", dict(day=0.0, rest=True)),
                       ("C3c", "C3c 전혀 못 봄: CD만(30%)", dict(day=0.0, nf=0.0)), ("C3d", "C3d 전혀 못 봄: 모두 CD", dict(day=0.0, nf=0.0, rest=True))):
        i = {}
        R = P.compose(A, B, info=i, **o)
        row(nm, R, P.compose(A, B, x=2.0, **o), C1, i)
        save("h7_" + cid, C1, R)
        n += 1
    # 10시의 실제 값으로(1시간봉이 있는 기간만)
    a2 = "20231221"
    print("  -- 10시의 실제 값으로 산 것(1시간봉), %s ~ %s --" % (a2, B))
    c1, c1x = P.compose(a2, B), P.compose(a2, B, x=2.0)
    row("C1 지금 추천", c1, c1x)
    i = {}
    r10 = P.compose(a2, B, late_px=px10, info=i)
    row("C2x 낮 층을 10시 실제 값에", r10, P.compose(a2, B, late_px=px10, x=2.0), c1, i)
    for cid, nm, o in (("C3a", "C3a 밤 B + CD 30%", dict(day=0.0)), ("C3b", "C3b 밤 B + 모두 CD", dict(day=0.0, rest=True))):
        R = P.compose(a2, B, **o)
        row(nm, R, P.compose(a2, B, x=2.0, **o), r10)
        save("h7_%s_vs_10am" % cid, r10, R)
    n += 1

    print("\n== H4 칸 A(전날 외국인 매도 fz < −0.5)의 낮 몫 ==")
    fz = P.fz_table()
    U = P.units(P.CODE, A, B)
    flag = {d for d, u in U.items() if u["go"] and fz(d) is not None and fz(d) < -0.5}
    go = [d for d, u in U.items() if u["go"]]
    ua = [U[d]["day"] for d in go if d in flag]
    ub = [U[d]["day"] for d in go if d not in flag]
    print("  산 날 %d 가운데 칸 A %d일: 한 단위 평균 %+.3f%% (그 밖 %d일 %+.3f%%)" % (len(go), len(ua), sum(ua) / len(ua), len(ub), sum(ub) / len(ub)))
    for y0, y1, nm in (("2022", "2023", "앞 절반(2022 ~ 2023)"), ("2024", "2025", "뒤 절반(2024 ~ 2025-06)")):
        xa = [U[d]["day"] for d in go if d in flag and y0 <= d[:4] <= y1]
        xb = [U[d]["day"] for d in go if d not in flag and y0 <= d[:4] <= y1]
        print("    %s: 칸 A %d일 %+.3f%% · 그 밖 %d일 %+.3f%%" % (nm, len(xa), sum(xa) / max(1, len(xa)), len(xb), sum(xb) / max(1, len(xb))))
    row("지금 추천", C1, C1x, info=i0)
    for m, nm in ((0.5, "칸 A 절반"), (0.0, "칸 A 쉼")):
        i = {}
        dm = {d: m for d in flag}
        R = P.compose(A, B, day_mult=dm, info=i)
        row(nm, R, P.compose(A, B, day_mult=dm, x=2.0), C1, i)
        save("h4_flow_m%.1f" % m, C1, R)
        hA = (P.stats(R, "2022", "20231231")["합"], P.stats(C1, "2022", "20231231")["합"], P.stats(R, "2024", "9")["합"], P.stats(C1, "2024", "9")["합"])
        mA = (P.stats(R, "2022", "20231231")["폭"], P.stats(C1, "2022", "20231231")["폭"], P.stats(R, "2024", "9")["폭"], P.stats(C1, "2024", "9")["폭"])
        print("      앞 절반 %+.1f(기준 %+.1f, 폭 %.1f 대 %.1f) · 뒤 절반 %+.1f(기준 %+.1f, 폭 %.1f 대 %.1f)" % (hA[0], hA[1], mA[0], mA[1], hA[2], hA[3], mA[2], mA[3]))
        n += 1
    # day의 숫자 재현(낮 층만, 2021-01 ~)
    b0 = P.compose("20210101", B, nf=0.0, keep=0.0)
    for m in (0.5, 0.0):
        U1 = P.units(P.CODE, "20210101", B)
        fl = {d: m for d, u in U1.items() if u["go"] and fz(d) is not None and fz(d) < -0.5}
        r = P.compose("20210101", B, nf=0.0, keep=0.0, day_mult=fl)
        print("  재현(낮 층만 2021-01 ~ 2025-06, m %.1f): %+.1f → %+.1f%% · 폭 %.1f → %.1f" % (m, P.stats(b0)["합"], P.stats(r)["합"], P.stats(b0)["폭"], P.stats(r)["폭"]))

    print("\n== H5 쉰 날이 N일 이어진 뒤 노는 돈을 CD로(판 돈을 언제 다시 쓰는가) ==")
    for mode, nm in (("S", "가정 S: 그날 바로"), ("T1", "참고 T1: 다음 거래일"), ("T2", "가정 T2: 이틀 뒤(결제일)")):
        i = {}
        base = P.compose(A, B, reuse=mode, info=i)
        basex = P.compose(A, B, reuse=mode, x=2.0)
        print(" [%s]" % nm)
        row("옮기지 않음(지금 추천)", base, basex, C1 if mode != "S" else None, i)
        if mode != "S":
            save("h5_base_%s" % mode, C1, base)
        for N in (1, 2, 3, 5, 10):
            i = {}
            R = P.compose(A, B, reuse=mode, park_n=N, info=i)
            row("N = %d" % N, R, P.compose(A, B, reuse=mode, park_n=N, x=2.0), base, i)
            save("h5_park_%s_n%d" % (mode, N), base, R)
            n += mode != "T1"
    # 연달아 사는 날 · 밤 B 다음 날의 낮 층이 얼마나 잦은가(재사용 가정이 깨지면 걸리는 날)
    ds = sorted(U)
    gos = [k for k, d in enumerate(ds) if U[d]["go"]]
    c1 = sum(1 for k in gos if k >= 1 and U[ds[k - 1]]["go"])
    c2 = sum(1 for k in gos if k >= 2 and (U[ds[k - 1]]["go"] or U[ds[k - 2]]["go"]))
    nb1 = sum(1 for k in gos if k >= 1 and U[ds[k - 1]]["nb"])
    print("  산 날 %d 가운데: 어제도 산 날 %d(%.0f%%) · 어제나 그제 산 날 %d(%.0f%%) · 어제 밤 B를 산 날 %d" % (len(gos), c1, 100 * c1 / len(gos), c2, 100 * c2 / len(gos), nb1))
    print("\n시험 수 %d" % n)


if __name__ == "__main__":
    main()
