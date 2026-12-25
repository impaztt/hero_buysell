"""팀 9 · entry: 실제 틱 26일(233740, 2026-11-19 ~ 12-24)로 체결 가정만 맞대 본다(C3). 찾는 기간 밖이라 규칙을 고르는 데 쓰지 않고 손익도 내지 않는다.

  python3 -m sim.t9.entry_ticks

잰 것
  1) 시가 단일가가 찍힌 뒤 1 ~ 300초의 값(시가 대비 %): 그 초까지의 마지막 체결 · 그 초까지의 가장 높은 체결(매도호가 어림).
     백테스트의 '9시 1분 비용'(0.027 × vol5 + 반 칸)과 그림자 매매의 '판정 뒤 다음 체결'이 같은 값인가
  2) 시가에 건 지정가: 9시 1분에 값이 시가 위였던 날, 5 · 10분 안에 시가 − 한 칸 아래 체결이 있었는가 · 그 값 아래에서 체결된 수량
"""
import json
import os
import sys

from sim.t9 import entry_lib as L


def sec(t):
    return (t // 10000) * 3600 + (t // 100 % 100) * 60 + t % 100


def main():
    from sim import ticks as TK
    days = TK.load_days(L.DATA, "233740")
    pup = json.load(open(os.path.join(L.DATA, "pup_233740.json"), encoding="utf-8"))
    leg = L.legs_of(sorted(days))
    S = (1, 2, 3, 5, 10, 20, 30, 45, 60, 120, 300, 600)
    rows = []
    for d, (_, R) in days.items():
        if TK.broken(R):
            continue
        t0, o = sec(R[0][0]), R[0][1]
        tk = 5 if o >= 2000 else 1
        v5 = (pup.get(d) or {}).get("vol5") or 3.0
        last, hi = {}, {}
        cur, mx, k = o, o, 0
        for s in S:
            while k < len(R) and sec(R[k][0]) <= t0 + s:
                cur = R[k][1]
                mx = max(mx, cur) if k > 0 else mx
                k += 1
            last[s], hi[s] = (cur / o - 1) * 100, (mx / o - 1) * 100
        # 판정 뒤 다음 체결: 시가가 찍힌 초의 다음 초에 처음 나온 체결들 가운데 가장 높은 값(그림자 매매가 쓰는 '판정 뒤 첫 1초의 가장 높은 값')
        nxt = [p for t, p, q in R[1:] if t0 + 1 <= sec(t) <= t0 + 2]
        first_after = (max(nxt) / o - 1) * 100 if nxt else None
        # 9시 1분(여는 분의 끝)의 값
        m_end = (t0 // 60 + 1) * 60
        p1 = [p for t, p, q in R if sec(t) < m_end][-1]
        back = {}
        for T in (300, 600):
            w = [(p, q) for t, p, q in R if m_end <= sec(t) < m_end - 60 + T]
            back[T] = (any(p <= o - tk for p, q in w), sum(q for p, q in w if p <= o - tk), sum(q for p, q in w if p <= o))
        rows.append({"d": d, "leg": leg.get(d, "?"), "open_sec": t0 % 3600 % 60 + (t0 % 3600 // 60) * 60, "o": o, "tk_pct": tk / o * 100, "model": 0.027 * v5 + 0.5 * tk / o * 100,
                     "last": last, "hi": hi, "first_after": first_after, "p1": (p1 / o - 1) * 100, "p1_mkt": ((p1 + tk) / o - 1) * 100, "back": back, "open_qty": R[0][2]})
    out = {"n": len(rows), "rows": rows}

    def show(name, RS):
        if not RS:
            return
        n = len(RS)
        av = lambda f: sum(f(r) for r in RS) / n
        fa = [r["first_after"] for r in RS if r["first_after"] is not None]
        print("\n%s %d일 · 한 칸 %.3f%% · 모델 비용(0.027 × vol5 + 반 칸) 평균 %+.3f%% · 시가가 찍힌 때 9:00:%02.0f(가운데)" % (name, n, av(lambda r: r["tk_pct"]), av(lambda r: r["model"]), sorted(r["open_sec"] for r in RS)[n // 2]))
        print("  시가 뒤 초:        " + " ".join("%6d" % s for s in S))
        print("  마지막 체결 평균 %: " + " ".join("%+6.2f" % av(lambda r: r["last"][s]) for s in S))
        print("  그때까지 고가 평균%: " + " ".join("%+6.2f" % av(lambda r: r["hi"][s]) for s in S))
        print("  판정 뒤 다음 체결(시가 뒤 1 ~ 2초의 가장 높은 값) 평균 %+.3f%% (%d일) · 9시 1분 값 %+.3f%% · 9시 1분 시장가(+한 칸) %+.3f%% · 모델과의 차이(실제 9:01 시장가 − 모델) %+.3f%%(t %+.1f)" % (
            sum(fa) / len(fa) if fa else 0, len(fa), av(lambda r: r["p1"]), av(lambda r: r["p1_mkt"]), av(lambda r: r["p1_mkt"] - r["model"]), L.tstat([r["p1_mkt"] - r["model"] for r in RS])))
        if fa:
            d2 = [r["first_after"] - r["p1_mkt"] for r in RS if r["first_after"] is not None]
            print("  판정 뒤 다음 체결 − 9시 1분 시장가: 평균 %+.3f%%p (t %+.1f) · 더 쌌던 날 %d / %d" % (sum(d2) / len(d2), L.tstat(d2), sum(1 for x in d2 if x < 0), len(d2)))
        up = [r for r in RS if r["p1"] > 0]
        if up:
            print("  9시 1분에 시가 위였던 %d일: 5분 안에 시가 − 한 칸 아래 체결 %d일 · 10분 안 %d일 · 그 값 아래 체결 수량(10분, 가운데) %s주 · 시가 이하 체결 수량 %s주" % (
                len(up), sum(1 for r in up if r["back"][300][0]), sum(1 for r in up if r["back"][600][0]),
                format(sorted(r["back"][600][1] for r in up)[len(up) // 2], ","), format(sorted(r["back"][600][2] for r in up)[len(up) // 2], ",")))

    print("실제 틱(233740) %d일 %s ~ %s — 찾는 기간 밖, 체결 가정 맞대기만" % (len(rows), rows[0]["d"], rows[-1]["d"]))
    show("모든 날", rows)
    show("사는 날(판정 '산다')", [r for r in rows if r["leg"] != "?"])
    show("쉬는 날", [r for r in rows if r["leg"] == "?"])
    print("\n사는 날 날마다: 날 다리 시가초 | 1초 2초 5초 30초 60초 마지막 체결 % | 판정 뒤 다음 체결 · 9:01 시장가 · 모델")
    for r in rows:
        if r["leg"] != "?":
            print("  %s %-2s %3d초 | %+.2f %+.2f %+.2f %+.2f %+.2f | %s %+.2f %+.2f" % (r["d"], r["leg"], r["open_sec"], r["last"][1], r["last"][2], r["last"][5], r["last"][30], r["last"][60],
                                                                                    ("%+.2f" % r["first_after"]) if r["first_after"] is not None else "  -  ", r["p1_mkt"], r["model"]))
    with open(os.path.join(L.OUT, "ticks_results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)


if __name__ == "__main__":
    sys.exit(main())
