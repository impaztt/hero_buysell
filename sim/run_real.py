#!/usr/bin/env python3
"""실제 체결 기록으로 4·5·6칸 격자 매매를 돌려 본다.

사용(저장소 맨 위 폴더에서)
  python -m sim.run_real                       KODEX 레버리지(122630), 4·5·6칸, 묶음 100개
  python -m sim.run_real --g 4 5 6 8 10        칸 수를 바꿔서
  python -m sim.run_real --lots 10 --mult 1.5  물타기(내려갈수록 1.5배씩, 10단계)
  python -m sim.run_real --code 069500 --dir collect/data

표의 손익은 모두 '묶음을 전부 샀을 때 금액' 대비 %다.
"""
import argparse
import os
import statistics as st

from . import grid_sim as G
from . import ticks as T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser(description="실제 틱으로 격자 매매 시뮬레이션")
    ap.add_argument("--dir", default=os.path.join(ROOT, "collect", "data"))
    ap.add_argument("--code", default="122630")
    ap.add_argument("--g", type=int, nargs="+", default=[4, 5, 6], help="매수 간격 = 익절 폭(칸)")
    ap.add_argument("--lots", type=int, default=100, help="최대 묶음 수")
    ap.add_argument("--mult", type=float, default=1.0, help="내려갈수록 수량을 몇 배씩 늘릴지")
    ap.add_argument("--tick", type=int, default=G.TICK, help="호가 단위(원)")
    ap.add_argument("--fee", type=float, default=G.FEE, help="한쪽 수수료율")
    a = ap.parse_args()

    paths, info = load_paths(a.dir, a.code, a.tick)
    print_tables(paths, info, a)


def load_paths(data_dir, code, tick):
    """체결 파일을 읽어 날짜별 요약을 찍고 (날짜순 경로, [(날짜, 시가, 종가)])를 돌려준다."""
    days = T.load_days(data_dir, code)
    if not days:
        raise SystemExit("체결 파일이 없습니다: %s (collect 폴더의 수집 프로그램을 먼저 실행)" % data_dir)

    paths, info = [], []
    print("자료: %s · %d거래일 (%s ~ %s)" % (code, len(days), min(days), max(days)))
    print("날짜      출처          체결 수   시가    종가    등락   하루 범위(칸)  값이 바뀐 체결")
    for d, (src, rows) in days.items():
        if T.broken(rows):
            print("%s  %-12s  자료 이상(값이 %d%% 넘게 건너뛴 곳 %d군데) — 제외" % (d, src, T.MAX_JUMP * 100, T.broken(rows)))
            continue
        lv, bad = T.to_levels(rows, tick)
        path = G.unit_path(lv)
        if len(path) < 2:
            print("%s  %-12s  값 변화가 없어 건너뜀" % (d, src))
            continue
        chg = sum(1 for i in range(1, len(lv)) if lv[i] != lv[i - 1])
        o, c = rows[0][1], rows[-1][1]
        info.append((d, o, c))
        paths.append(path)
        print("%s  %-12s %7d  %6d  %6d  %+5.2f%%  %6d       %5.1f%%%s" % (
            d, src, len(rows), o, c, (c / o - 1) * 100, max(lv) - min(lv), chg / len(rows) * 100,
            "  (중간가 체결 %d건 뺌)" % bad if bad else ""))
    if not paths:
        raise SystemExit("쓸 수 있는 날이 없습니다.")
    return paths, info


def print_tables(paths, info, a):
    """paths: 날짜순 경로, info: [(날짜, 시가, 종가)], a: g·lots·mult·tick·fee를 가진 설정."""
    p0 = info[0][1]
    print("\n왕복 한 번의 순이익(가격 %d원 기준, 수수료 왕복 %.3f%%)" % (p0, a.fee * 200))
    for g in a.g:
        print("  %d칸: %+.1f원/주" % (g, G.round_trip_net(p0, g, a.tick, a.fee)))

    hold = (info[-1][2] / info[0][1] - 1) * 100
    for fill, fname in (("through", "보수적 체결(주문가를 한 칸 지나가야 체결)"), ("touch", "낙관적 체결(닿으면 체결 · 상한선)")):
        for eod, ename in (("liq", "당일 정리"), ("carry", "넘겨 보유")):
            print("\n== %s · %s" % (fname, ename))
            print("칸   기간 합   하루 평균  이익 난 날  최악의 날  최악 빼면  왕복/일  최대 묶음  끝에 남은 묶음")
            for g in a.g:
                res, cap = G.run(paths, g, g, a.lots, a.mult, fill, eod, a.tick, a.fee)
                s = G.summarize(res, cap)
                print("%2d  %+7.2f%%  %+7.3f%%   %3d/%-3d   %+7.2f%%  %+7.2f%%  %6.0f   %5d      %5d" % (
                    g, s["total"], s["avg"], s["win_days"], s["days"], s["worst"], s["ex_worst"], s["round_trips"], s["max_lots"], s["end_lots"]))
    print("\n같은 기간 그냥 보유: %+.2f%%" % hold)
    ups = [i for i, (_, o, c) in enumerate(info) if c > o]
    print("오른 날 %d일 · 내린 날 %d일 · 하루 등락 평균 %+.2f%%" % (len(ups), len(info) - len(ups), st.mean((c / o - 1) * 100 for _, o, c in info)))


if __name__ == "__main__":
    main()
