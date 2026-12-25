"""팀 9 · entry: 결과를 본 뒤의 덤 계산 둘(등록한 가설이 아니다 — 다른 역할에게 넘길 아이디어의 첫눈) + 후보별 날마다 파일 묶기.

  python3 -m sim.t9.entry_extra

1) 다리별 첫 1분(시가 → 9시 1분)의 오름과 t (1분봉 ~ 2026-06-30)
2) '첫 한 시간에 시가 아래로 안 눌린 날'(9시 봉 저가 ≥ 시가 × (1 − k × vol5%))의 10시 → 종가 (1시간봉 ~ 2025-12-31). scale(더 사기) 역할용
3) 후보 id.csv(d,base,cand)를 collect/data/team9/entry/ 바로 아래에 둔다(233740 기준, 퇴직연금은 _pen)
"""
import os
import shutil
import sys

from sim.t9 import entry_lib as L

CANDS = {   # 후보 id → 날마다 파일(days/<규칙>__<종목>.csv)
    "entry_h1_lim_open_mkt0905": "h1_lim_o_k000_0905_mkt", "entry_h1_lim_open_mkt0910": "h1_lim_o_k000_0910_mkt", "entry_h1_lim_k010_mkt0905": "h1_lim_o_k010_0905_mkt",
    "entry_h1_lim_p1_mkt0910": "h1_lim_p1_k000_0910_mkt",
    "entry_h2_lim_open_skip0930": "h2_lim_o_k000_0930_skip", "entry_h2_lim_k020_skip_end": "h2_lim_o_k020_end_skip", "entry_h2d_lim_k020_skip_daily": "h2d_lim_o_k020_skip",
    "entry_h3_leg_lim_k010_mkt0930": "h1_lim_o_k010_0930_mkt",
    "entry_h4_up_open_0930": "h4_up_o_0930", "entry_h4_dn_open_0930": "h4_dn_o_0930", "entry_h4_half_open_0910": "h4_half_o_0910",
    "entry_h5_lad_k020_mkt0930": "h5_lad_k020_0930_mkt", "entry_h5_lad_k020_skip": "h5_lad_k020_end_skip", "entry_h5d_lad_k020_skip_daily": "h5d_lad_k020_skip",
    "entry_h6_vwap_x000_0930": "h6_vwap_x000_0930", "entry_h7_brk_n01_1000_skip": "h7_brk_n01_1000_skip", "entry_h7_brk_n05_1000_mkt": "h7_brk_n05_1000_mkt",
    "entry_h8a_late_1000": "h8a_late_1000", "entry_h8b_half_1200": "h8b_half_1200", "entry_h8c_dip_k000_mkt": "h8c_dip_k000_mkt",
}


def main():
    L.lock("min")
    X = L._x()
    # 1) 다리별 첫 1분
    print("[1] 다리별 시가 → 9시 1분(%%), 1분봉 ~ %s" % L.LIMIT["min"])
    for c in ("233740", "233160", "229200", "122630"):
        DS = L.load_min(c)
        leg = L.legs_of([D.d for D in DS])
        s = []
        for k in ("P", "G", "PG"):
            xs = [(D.p1 / D.o - 1) * 100 for D in DS if leg[D.d] == k]
            s.append("%s %d일 %+.3f(t%+.1f, 오른 날 %d)" % (k, len(xs), sum(xs) / len(xs), L.tstat(xs), sum(1 for x in xs if x > 0)))
        gp = [(D.p1 / D.o - 1) * 100 for D in DS if leg[D.d] in ("G", "PG")]
        s.append("G+PG %d일 %+.3f(t%+.1f)" % (len(gp), sum(gp) / len(gp), L.tstat(gp)))
        print("  %s " % c + " · ".join(s))

    # 2) 첫 한 시간에 안 눌린 날의 10시 → 종가
    os.environ["DAY_EVAL_LOCK"] = L.LIMIT["hour"]
    print("\n[2] 첫 한 시간(9시 봉)의 저가가 시가 × (1 − k × vol5%%) 위에 머문 날 / 아닌 날: 10시 → 종가 %% (비용 전), 1시간봉 ~ %s" % L.LIMIT["hour"])
    for c in ("233740", "229200", "122630"):
        G = [g for g in X.buy_days(c, 1.0, "gen", a="20231221", b=L.LIMIT["hour"]) if g["d"] <= L.LIMIT["hour"]]
        HP = X.hour_paths(c)
        for k in (0.0, 0.1, 0.2):
            A, B = [], []
            for g in G:
                p = HP.get(g["d"])
                if not p or len(p) < 5 or p[0][0] != "1000":
                    continue
                f = g["o"] / p[0][1]
                if abs(f - 1) > 0.03:
                    continue
                lo, c10 = max(g["l"], p[0][3] * f), min(g["h"], max(g["l"], p[0][4] * f))
                r = (g["c"] / (c10 + g["tk"]) - 1) * 100
                (A if lo >= g["o"] * (1 - k * g["v5"] / 100) - 1e-9 else B).append((g["d"], r, (c10 / g["o"] - 1) * 100))
            st = lambda R: "%2d일 10시→종가 %+.2f(t%+.1f, 오른 날 %d) · 10시 값(시가 대비) %+.2f" % (len(R), sum(r[1] for r in R) / max(1, len(R)), L.tstat([r[1] for r in R]), sum(1 for r in R if r[1] > 0), sum(r[2] for r in R) / max(1, len(R)))
            yr = " | ".join("%s: 안 눌림 %d일 %+.2f / 눌림 %d일 %+.2f" % (y, sum(1 for r in A if r[0][:4] == y), sum(r[1] for r in A if r[0][:4] == y) / max(1, sum(1 for r in A if r[0][:4] == y)),
                                                                   sum(1 for r in B if r[0][:4] == y), sum(r[1] for r in B if r[0][:4] == y) / max(1, sum(1 for r in B if r[0][:4] == y))) for y in ("2024", "2025"))
            print("  %s k=%.1f  안 눌린 날 %s  ||  눌린 날 %s  ||  %s" % (c, k, st(A), st(B), yr))

    # 3) 후보 파일
    n = 0
    for cid, rid in CANDS.items():
        for suf, code in (("", "233740"), ("_pen", "229200pen")):
            src = os.path.join(L.OUT, "days", "%s__%s.csv" % (rid, code))
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(L.OUT, cid + suf + ".csv"))
                n += 1
    print("\n후보 파일 %d개 → %s" % (n, L.OUT))


if __name__ == "__main__":
    sys.exit(main())
