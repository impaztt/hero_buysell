"""1분봉(시·고·저·종)과 맞는 가상 틱 경로를 만든다. 실제 틱이 없을 때의 대용이며, 결론을 내는 데 쓰지 않는다.

분봉 안을 한 칸씩 오르내리는 무작위 걸음으로 채운다. 걸음 수는 '무작위 걸음 n걸음의 범위 ≈ 1.6·√n'에서
분봉 범위 R로 정한다: n ≈ k·(R/1.6)². k=1이 기본이고, k를 키우면 분봉 안의 출렁임이 더 많은 세계다.
"""
import random


def _leg(a, b, extra, lo, hi, rng):
    """a→b로 가되 되돌림 extra쌍을 섞는다. [lo, hi]를 벗어나지 않는다."""
    d = 1 if b >= a else -1
    f = abs(b - a) + extra
    bk = extra
    p = a
    out = []
    while f or bk:
        can_f = f > 0 and lo <= p + d <= hi
        can_b = bk > 0 and lo <= p - d <= hi
        if can_f and can_b:
            go_f = rng.random() < f / (f + bk)
        elif can_f:
            go_f = True
        elif can_b:
            go_f = False
        else:              # 막힘: 남은 되돌림을 버린다
            bk = 0
            continue
        if go_f:
            p += d
            f -= 1
        else:
            p -= d
            bk -= 1
        out.append(p)
    return out


def day_path(bars, tick, k=1.0, seed=0):
    """bars: [(HHMM, 시가, 고가, 저가, 종가, ...)] → 한 칸씩 움직이는 경로(칸 번호 리스트)."""
    rng = random.Random(seed)
    path = []
    prev_c = None
    for bar in bars:
        o, h, l, c = (int(round(x / tick)) for x in bar[1:5])
        if prev_c is None:
            path.append(o)
        elif o != prev_c:          # 분봉 사이 간격은 곧게 잇는다
            s = 1 if o > prev_c else -1
            path += list(range(prev_c + s, o + s, s))
        pts = [o, l, h, c] if (c >= o) == (rng.random() < 0.75) else [o, h, l, c]   # 양봉이면 대개 저가 먼저
        mind = sum(abs(pts[i + 1] - pts[i]) for i in range(3))
        n = max(mind, int(k * ((h - l) / 1.6) ** 2))
        ex = (n - mind) // 2
        w = [abs(pts[i + 1] - pts[i]) ** 2 + 1 for i in range(3)]
        for i in range(3):
            path += _leg(pts[i], pts[i + 1], int(ex * w[i] / sum(w)), l, h, rng)
        prev_c = c
    return path
