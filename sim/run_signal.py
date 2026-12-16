#!/usr/bin/env python3
"""오르는 신호에 사서 4·5·6칸 위에 파는 매매를 실제 체결 기록으로 돌려 본다.

사용(저장소 맨 위 폴더에서)
  python -m sim.run_signal                     신호 3·5·8칸 × 익절 4·5·6칸, 묶음 100개
  python -m sim.run_signal --up 3 5 --g 5      신호·익절 칸 수를 바꿔서
  python -m sim.run_signal --stop 10           산 값에서 10칸 내려오면 손절
  python -m sim.run_signal --days              날짜별 손익도 같이

표의 손익은 모두 '묶음을 전부 샀을 때 금액' 대비 %다.
"""
import argparse
import os

from . import grid_sim as G
from . import signal_sim as S
from . import ticks as T
from .run_real import ROOT

FILLS = (("through", "보수적 체결(주문에 1초, 그동안 가장 비싼 값에 사고, 주문가를 지나가야 팔림)"),
         ("touch", "낙관적 체결(지연 없이 신호 값에 사고, 닿으면 팔림 · 상한선)"))
EODS = (("liq", "당일 정리"), ("carry", "넘겨 보유"))


def main():
    ap = argparse.ArgumentParser(description="오르는 신호에 사서 몇 칸 위에 파는 매매 시뮬레이션")
    ap.add_argument("--dir", default=os.path.join(ROOT, "collect", "data"))
    ap.add_argument("--code", default="122630")
    ap.add_argument("--up", type=int, nargs="+", default=[3, 5, 8], help="저점에서 몇 칸 오르면 살지")
    ap.add_argument("--g", type=int, nargs="+", default=[4, 5, 6], help="산 값에서 몇 칸 위에 팔지")
    ap.add_argument("--lots", type=int, default=100, help="최대 묶음 수")
    ap.add_argument("--stop", type=int, default=0, help="산 값에서 몇 칸 내려오면 손절할지(0 = 손절 없음)")
    ap.add_argument("--tick", type=int, default=G.TICK, help="호가 단위(원)")
    ap.add_argument("--fee", type=float, default=G.FEE, help="한쪽 수수료율")
    ap.add_argument("--days", action="store_true", help="날짜별 손익도 출력")
    a = ap.parse_args()

    raw = T.load_days(a.dir, a.code)
    if not raw:
        raise SystemExit("체결 파일이 없습니다: %s (collect 폴더의 수집 프로그램을 먼저 실행)" % a.dir)
    days, info = [], []
    print("자료: %s · %d거래일 (%s ~ %s)" % (a.code, len(raw), min(raw), max(raw)))
    print("날짜      체결 수   시가    종가    등락   하루 범위(칸)  2칸 이상 건너뛴 체결  중간가 체결(뺌)")
    for d, (_, rows) in raw.items():
        if T.broken(rows):
            print("%s  자료 이상(값이 %d%% 넘게 건너뛴 곳 %d군데) — 제외" % (d, T.MAX_JUMP * 100, T.broken(rows)))
            continue
        day = S.prepare(rows, a.tick)
        lv = day[1]
        if len(lv) < 2:
            continue
        moves = [abs(y - x) for x, y in zip(lv, lv[1:]) if y != x]
        o, c = rows[0][1], rows[-1][1]
        days.append(day)
        info.append((d, o, c))
        print("%s %8d  %6d  %6d  %+5.2f%%  %6d          %5.1f%%          %6d" % (
            d, len(rows), o, c, (c / o - 1) * 100, max(lv) - min(lv),
            sum(m >= 2 for m in moves) / max(1, len(moves)) * 100, day[4]))
    if not days:
        raise SystemExit("쓸 수 있는 날이 없습니다.")
    print_tables(days, info, a)


def print_tables(days, info, a):
    p0 = info[0][1]
    print("\n왕복 한 번의 순이익(가격 %d원 기준, 수수료 왕복 %.3f%%)" % (p0, a.fee * 200))
    for g in a.g:
        print("  %d칸: %+.1f원/주" % (g, G.round_trip_net(p0, g, a.tick, a.fee)))
    print("규칙: 저점에서 '신호'칸 오르면 매수 → 산 값 + '익절'칸에 매도. 안 팔려도 신호마다 또 산다(최대 %d묶음)%s" % (
        a.lots, ", 손절 %d칸" % a.stop if a.stop else ", 손절 없음"))

    for fill, fname in FILLS:
        for eod, ename in EODS:
            print("\n== %s · %s" % (fname, ename))
            print("신호 익절   기간 합   하루 평균  이익 난 날  최악의 날  최악 빼면  매수/일  익절 비율  손절  최대 묶음  끝에 남은 묶음")
            for up in a.up:
                for g in a.g:
                    res, cap = S.run(days, up, g, a.lots, a.stop, fill, eod, a.tick, a.fee)
                    s = S.summarize(res, cap)
                    print("%3d  %3d  %+7.2f%%  %+7.3f%%   %3d/%-3d   %+7.2f%%  %+7.2f%%  %6.0f   %5.1f%%  %5d   %5d      %5d" % (
                        up, g, s["total"], s["avg"], s["win_days"], s["days"], s["worst"], s["ex_worst"],
                        s["buys"], s["win_rate"], s["stops"], s["max_lots"], s["end_lots"]))
                    if a.days:
                        for (d, o, c), r in zip(info, res):
                            print("          %s  그날 등락 %+5.2f%%  손익 %+6.2f%%  매수 %5d  익절 %5d  손절 %4d  끝에 남은 묶음 %3d" % (
                                d, (c / o - 1) * 100, r[0] / cap * 100, r[1], r[2], r[3], r[5]))
    print("\n같은 기간 그냥 보유: %+.2f%%" % ((info[-1][2] / info[0][1] - 1) * 100))


if __name__ == "__main__":
    main()
