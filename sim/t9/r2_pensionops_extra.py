"""팀 9 둘째 바퀴 · pensionops · 등록하지 않은 측정 둘(규칙을 고르지 않는 비용 · 횟수 재기). 주문 없음.

  E1 15:20에 화면을 못 보는 날 14:00 · 15:00에 시장가로 팔면(229200 1시간봉, 산 날 2023-12-21 ~ 2025-12-31) 종가 단일가보다 얼마 손해인가
  E2 오후에 화면을 봐야 하는 날이 얼마나 되는가: 앞날 VIX ≥ 20인 날, 그 가운데 15:00의 코스닥 지수가 문턱 근처(z < −0.5)인 날(1분봉 2025-12-01 ~ 2026-06-30)
  python3 -m sim.t9.r2_pensionops_extra
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim.t9 import r2_pensionops_lib as P  # noqa: E402
from sim.t9 import r2_pensionops_late as LT  # noqa: E402
from sim.t9 import r2_pensionops_nbtime as NB  # noqa: E402
from sim.t9 import exit_lib as L  # noqa: E402
from sim import exit_study as X  # noqa: E402


def main():
    b = P.clamp("99999999", P.LOCK_HOUR)
    G = LT.buy_days(P.CODE, "20231221", b)
    HP = LT.hpaths(P.CODE, G)
    print("== E1 14:00 · 15:00 시장가 매도 대 종가 단일가(229200 70%%, 산 날 2023-12-21 ~ %s) ==" % b)
    for T in ("1400", "1500"):
        rows, unit = [], []
        for g in G:
            B = HP.get(g["d"])
            if not B or len(B) < 5:
                continue
            v = {x[0]: x[4] for x in B}
            if T not in v:
                continue
            s = min(g["h"], max(g["l"], v[T])) - g["tk"]
            rows.append((g["d"], g["w"] * g["base"], g["w"] * X.ret(g["px"], s)))
            unit.append((s / g["c"] - 1) * 100)
        s = LT.summ(rows)
        P.write_csv("e1_sell_%s" % T, rows)
        print("  %s  산 날 %d · base %+.2f → %+.2f · 차 %+.2f(하루 %+.3f, t %+.1f) · 한 단위(그 시각 값 − 한 칸 대 종가) %s" % (
            T, s["n"], s["base"], s["cand"], s["diff"], s["m"], s["t"], L.fmt(L.tstat(unit))))
    R = NB.table("20251201", "99999999")
    V = [r for r in R if r["vix"] is not None and r["vix"] >= 20]
    N = [r for r in V if "1500" in r["z"] and r["z"]["1500"] < -0.5]
    print("== E2 오후에 화면을 봐야 하는 날(%s ~ %s, %d일) ==" % (R[0]["d"], R[-1]["d"], len(R)))
    print("  앞날 VIX ≥ 20: %d일(%.0f%%) · 그 가운데 15:00에 z < −0.5: %d일(전체의 %.0f%%, 한 달 %.1f일) · 실제 밤 B %d밤" % (
        len(V), 100 * len(V) / len(R), len(N), 100 * len(N) / len(R), len(N) / (len(R) / 20.5), sum(1 for r in R if r["nb_close"])))
    U = P.units(P.CODE, "20220101", P.LOCK_DAY)
    ds = sorted(U)
    vx = [d for d in ds if (L.vix_before(d) or 0) >= 20]
    print("  일봉 2022-01 ~ 2025-06: 앞날 VIX ≥ 20인 날 %d / %d(%.0f%%) · 밤 B %d밤(한 달 %.1f밤)" % (len(vx), len(ds), 100 * len(vx) / len(ds), sum(1 for d in ds if U[d]["nb"]), sum(1 for d in ds if U[d]["nb"]) / (len(ds) / 20.5)))


if __name__ == "__main__":
    main()
