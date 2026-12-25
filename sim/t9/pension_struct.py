"""팀 9 · pension · P8: 손이 덜 가는 구성과 '늦게 사면 얼마까지 버티나'(주문 없음).

sim/day_strats/t5_final.py의 daily("pen", …)를 그대로 불러 쓴다(고치지 않는다). T5_ROLE=explore(기본)라 2025-06-30까지만 보인다.
  S0 지금 추천: 낮 229200 70% × vw + 밤 B 50% + CD 30%
  S1 낮 + CD 30%(밤 없음)        S2 밤 B 50% + CD 30%(낮 없음)     S3 밤 B 70% + CD 30%(낮 없음)
  S4 밤 B 50% + 나머지 모두 CD(낮 없음)      S5 지금 추천 + 노는 돈 모두 CD
  늦게 사기 깎기: 낮 층을 살 때마다 d%를 더 준다고 보고(d = 0.05 ~ 0.42) S0를 다시 돈다. P1 · P2에서 잰 '늦는 값'을 여기에 대 본다.
밤 B는 두 주문이 모두 단일가(장 끝 매수 · 다음 날 시가 매도)라 미리 넣어 둘 수 있다.

  python3 -m sim.t9.pension_struct
결과: collect/data/team9/pension/p8_<id>.csv(d,base,cand — base는 S0) · struct.json
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "collect", "data", "team9", "pension")
A, B = "20220101", "20250630"
SEG = (("2022", "20220101", "20221231"), ("2023", "20230101", "20231231"), ("2024", "20240101", "20241231"), ("2025상", "20250101", "20250630"))


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, os.path.join(ROOT, "sim", "day_strats"))
    import t5_final as F
    os.makedirs(OUT, exist_ok=True)
    S = [("S0_now", dict(nf=0.5, rest=False)), ("S1_day_cd30", dict(nf=0.0, rest=False)), ("S2_night50_cd30", dict(day=0.0, nf=0.5, rest=False)),
         ("S3_night70_cd30", dict(day=0.0, nf=0.7, rest=False)), ("S4_night50_cdall", dict(day=0.0, nf=0.5, rest=True)), ("S5_now_cdall", dict(nf=0.5, rest=True))]
    J, R = {}, {}
    for cid, o in S:
        info = {}
        R[cid] = F.daily("pen", A, B, info=info, **o)
        R2 = F.daily("pen", A, B, x=2.0, **o)
        s, s2 = F.stats(R[cid]), F.stats(R2)
        months = len({d[:6] for d in R[cid]})
        J[cid] = {"ret": s["합"], "cagr": s["1년"], "mdd": s["폭"], "worst": s["최악일"], "no_top10": s["no10"], "sharpe": s["샤프"], "ret_cost2": s2["합"],
                  "seg": {nm: F.stats(R[cid], a, b)["합"] for nm, a, b in SEG}, "days": info["낮"], "nights": info["밤"],
                  "day_per_month": info["낮"] / months, "night_per_month": info["밤"] / months, "n": s["n"]}
    # 늦게 사기 깎기: 낮 층의 한 단위 손익에서 d%를 뺀다(실행 중의 사본만 바꾼다)
    U0 = F.units("229200", 1.0)
    for d in (0.05, 0.10, 0.20, 0.30, 0.42):
        F._U[("229200", 1.0)] = {k: dict(v, day=v["day"] - d) for k, v in U0.items()}
        cid = "S0_late_%.2f" % d
        R[cid] = F.daily("pen", A, B, nf=0.5, rest=False)
        s = F.stats(R[cid])
        J[cid] = {"ret": s["합"], "cagr": s["1년"], "mdd": s["폭"], "worst": s["최악일"], "no_top10": s["no10"], "sharpe": s["샤프"],
                  "seg": {nm: F.stats(R[cid], a, b)["합"] for nm, a, b in SEG}, "n": s["n"]}
    F._U[("229200", 1.0)] = U0
    # 오후에 화면을 봐야 하는 날: 그날 앞의 VIX ≥ 20인 날(밤 B의 한 조건은 아침에 이미 안다)
    import bisect
    VX = F.E3._long("VIX")
    vk = sorted(VX)
    ds = sorted(R["S0_now"])
    need = sum(1 for d in ds if VX[vk[bisect.bisect_left(vk, d) - 1]][3] >= 20)
    J["_afternoon_look"] = {"days": len(ds), "vix20_days": need, "share": need / len(ds)}
    for cid, r in R.items():
        with open(os.path.join(OUT, "p8_%s.csv" % cid), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["d", "base", "cand"])
            for d in sorted(r):
                w.writerow([d, "%.5f" % R["S0_now"][d], "%.5f" % r[d]])
    J["_tests"] = len(R) - 1
    with open(os.path.join(OUT, "struct.json"), "w", encoding="utf-8") as f:
        json.dump(J, f, ensure_ascii=False, indent=1)
    print("퇴직연금 %s ~ %s (%d일), 복리 합 %%" % (A, B, J["S0_now"]["n"]))
    for cid in R:
        s = J[cid]
        print("%-18s 합 %+6.1f 1년 %+5.1f 폭 %5.1f 최악일 %5.1f 샤프 %.2f 10일 빼면 %+6.1f %s | 구간 %s %s" % (
            cid, s["ret"], s["cagr"], s["mdd"], s["worst"], s["sharpe"], s["no_top10"], ("비용×2 %+6.1f" % s["ret_cost2"]) if "ret_cost2" in s else "",
            " ".join("%s %+.1f" % kv for kv in s["seg"].items()),
            ("| 낮 %d(월 %.1f) · 밤 %d(월 %.1f)" % (s["days"], s["day_per_month"], s["nights"], s["night_per_month"])) if "days" in s else ""))
    a = J["_afternoon_look"]
    print("오후에 화면을 봐야 하는 날(앞날 VIX ≥ 20): %d / %d일 = %.0f%%" % (a["vix20_days"], a["days"], a["share"] * 100))
    print("시험 수 %d" % J["_tests"])


if __name__ == "__main__":
    main()
