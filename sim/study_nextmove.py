"""한 칸이 큰 종목에서 '다음 한 칸'의 방향을 미리 알 수 있는가(체결 흐름으로).
  PYTHONPATH=. python sim/study_nextmove.py [종목코드, 기본 233740] [이 날짜 앞까지만]

값의 중심(매수·매도 호가의 가운데)은 체결 방향을 짐작해 만든다(직전과 다른 값보다 높게 찍히면 매도호가에서 체결).
중심이 한 칸 움직일 때마다, 그 직전까지의 흐름(직전 움직임의 방향, 최근 체결량의 매수·매도 쏠림)으로 다음 움직임이 위일 확률을 잰다.
사자마자 한 칸 위에 파는 매매가 남으려면: 시장가로 사면 약 75%, 지정가로 사면 약 63%는 맞혀야 한다(틀리면 2칸·1칸을 잃고 수수료가 0.26칸).
"""
import sys
from sim import rules as R, ticks as T

code = next((a for a in sys.argv[1:] if len(a) == 6), "233740")
before = next((a for a in sys.argv[1:] if len(a) == 8), None)
days = [(n, R.prepare_q(rows)) for n, (_, rows) in T.load_days("collect/data", code).items() if not T.broken(rows) and (not before or n < before)]
print("%s %d일 (%s ~ %s)" % (code, len(days), days[0][0], days[-1][0]))
ev = []          # (날짜 번호, 직전 움직임 방향, 그 앞 움직임 방향, 5초 쏠림, 30초 쏠림, 직전 움직임부터 걸린 초, 다음 움직임 방향)
for di, (name, d) in enumerate(days):
    secs, lv, _, _, _, vol, side = d
    mid2 = [2 * p - s for p, s in zip(lv, side)]          # 중심의 2배(매수 체결이면 값 − 0.5칸)
    moves = []                                             # (체결 번호, 방향)
    for i in range(1, len(lv)):
        if mid2[i] != mid2[i - 1]:
            moves.append((i, 1 if mid2[i] > mid2[i - 1] else -1))
    j5 = j30 = 0; b5 = s5 = b30 = s30 = 0.0; k = 0
    acc = []                                               # 체결마다 누적 매수·매도 수량
    cb = cs = 0.0
    for i in range(len(lv)):
        if side[i] > 0: cb += vol[i]
        else: cs += vol[i]
        acc.append((cb, cs))
    import bisect
    for m in range(2, len(moves) - 1):
        i, dirn = moves[m]
        t = secs[i]
        a5 = bisect.bisect_left(secs, t - 5, 0, i); a30 = bisect.bisect_left(secs, t - 30, 0, i)
        def imb(a):
            b = acc[i][0] - (acc[a - 1][0] if a else 0); s = acc[i][1] - (acc[a - 1][1] if a else 0)
            return (b - s) / (b + s) if b + s else 0.0
        ev.append((di, dirn, moves[m - 1][1], imb(a5), imb(a30), t - secs[moves[m - 1][0]], moves[m + 1][1]))
n = len(ev); up = sum(1 for e in ev if e[6] > 0)
print("중심이 움직인 횟수 %d (하루 %d번), 다음이 위일 확률 전체 %.1f%%" % (n, n / len(days), up / n * 100))
def show(label, f):
    sel = [e for e in ev if f(e)]
    if len(sel) < 200: return
    p = sum(1 for e in sel if e[6] > 0) / len(sel) * 100
    by = {}
    for e in sel: by.setdefault(e[0], []).append(e[6] > 0)
    dayp = [sum(v) / len(v) * 100 for v in by.values() if len(v) >= 20]
    print("  %-44s %7d번 (%4.1f%%) | 다음이 위 %5.1f%% | 날짜별 %4.1f ~ %4.1f%%" % (label, len(sel), len(sel) / n * 100, p, min(dayp), max(dayp)))
print("직전 움직임의 방향")
show("직전이 위", lambda e: e[1] > 0); show("직전이 아래", lambda e: e[1] < 0)
show("직전 두 번이 모두 위", lambda e: e[1] > 0 and e[2] > 0); show("직전 두 번이 모두 아래", lambda e: e[1] < 0 and e[2] < 0)
show("아래였다가 위", lambda e: e[1] > 0 and e[2] < 0); show("위였다가 아래", lambda e: e[1] < 0 and e[2] > 0)
print("최근 체결량의 쏠림(+1 = 모두 매수 체결)")
for lo, hi in ((-1.01, -0.6), (-0.6, -0.2), (-0.2, 0.2), (0.2, 0.6), (0.6, 1.01)):
    show("5초 쏠림 %+.1f ~ %+.1f" % (lo, hi), lambda e, lo=lo, hi=hi: lo <= e[3] < hi)
for lo, hi in ((-1.01, -0.4), (-0.4, -0.1), (-0.1, 0.1), (0.1, 0.4), (0.4, 1.01)):
    show("30초 쏠림 %+.1f ~ %+.1f" % (lo, hi), lambda e, lo=lo, hi=hi: lo <= e[4] < hi)
print("겹쳐서")
show("직전이 위 + 5초 쏠림 0.6 이상", lambda e: e[1] > 0 and e[3] >= 0.6)
show("직전이 위 + 5초·30초 쏠림 모두 0.4 이상", lambda e: e[1] > 0 and e[3] >= 0.4 and e[4] >= 0.4)
show("직전 두 번 위 + 5초 쏠림 0.6 이상", lambda e: e[1] > 0 and e[2] > 0 and e[3] >= 0.6)
show("직전이 아래 + 5초 쏠림 0.6 이상(눌림에 매수세)", lambda e: e[1] < 0 and e[3] >= 0.6)
show("직전이 아래 + 30초 쏠림 0.4 이상", lambda e: e[1] < 0 and e[4] >= 0.4)
show("직전이 위 + 1초 안에 움직임", lambda e: e[1] > 0 and e[5] <= 1)
show("직전이 위 + 10초 넘게 걸려 움직임", lambda e: e[1] > 0 and e[5] >= 10)
