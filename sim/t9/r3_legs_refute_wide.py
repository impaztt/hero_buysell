"""팀 9 셋째 바퀴 · legs 반박 (나) 6번 선의 덧붙임: 1시간봉이 있는 모든 ETF에 같은 규칙을 대 본다. 주문 없음 · 읽기만.

판정(사는 날 · 다리)은 233740의 것 하나를 모든 종목에 쓴다(§4-23과 같은 틀). 산 값 · 넣는 돈 · 10시 값은 그 종목 것. 넣는 비율 100%.
같은 날 · 같은 시장이라 서로 독립이 아니다 — '몇 종목이 같은 방향인가'를 세는 것이지 시험을 여러 번 한 것이 아니다.
직전 20일 평균 거래대금 10억 원이 안 되는 종목은 뺀다(시험대의 MIN_AMT와 같은 뜻, 종가 × 거래량으로 어림).

  python3 -m sim.t9.r3_legs_refute_wide
"""
import csv
import os
import statistics as st

from sim.t9 import r3_legs_refute_core as C

CANDS = {"x9b": dict(legs=("P",), thr=0.0), "pg10": dict(legs=("PG",), thr=None)}


def liquid(code):
    """2024년부터의 날마다 종가 × 거래량의 가운데 값(억 원)."""
    p = os.path.join(C.DATA, "etf", code + ".csv")
    xs = []
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["date"] >= "20240101":
                try:
                    xs.append(float(r["c"]) * float(r["v"]) / 1e8)
                except ValueError:
                    pass
    return st.median(xs) if len(xs) > 400 else 0.0


def main():
    codes = sorted(f[:-4] for f in os.listdir(os.path.join(C.DATA, "newinfo", "hour")) if f.endswith(".csv"))
    codes = [c for c in codes if os.path.exists(os.path.join(C.DATA, "etf", c + ".csv"))]
    out = {cid: [] for cid in CANDS}
    used = 0
    for code in codes:
        try:
            if liquid(code) < 10.0:
                continue
            A = C.days(code, 1.0, C.FIND[0], C.LOCK[1])
        except Exception:
            continue
        G = [g for g in A if g["go"]]
        if sum(g["d"] >= C.LOCK[0] for g in G) < 55 or sum(g["d"] < C.LOCK[0] for g in G) < 60:
            continue
        used += 1
        for cid, kw in CANDS.items():
            rows = C.rule_rows(G, code=code, **kw)[0]
            out[cid].append((code, C.dsum(rows, *C.FIND), C.dsum(rows, *C.H1), C.dsum(rows, *C.H2), C.nch(rows, *C.LOCK)))
    print("1시간봉 · 일봉이 있고 거래대금이 되는 ETF %d개(파일 %d개 가운데)" % (used, len(codes)))
    for cid, R in out.items():
        for nm, j in (("찾는 기간", 1), ("상반기", 2), ("하반기", 3)):
            xs = [r[j] for r in R]
            print("  %-4s %-6s 차이 합의 가운데 값 %+.2f%%p · 평균 %+.2f · 플러스인 종목 %d / %d (%.0f%%)" % (cid, nm, st.median(xs), st.mean(xs), sum(x > 0 for x in xs), len(xs), 100.0 * sum(x > 0 for x in xs) / len(xs)))
        both = sum(1 for r in R if r[1] > 0 and r[2] > 0 and r[3] > 0)
        lk = [r[2] + r[3] for r in R]
        print("  %-4s 잠근 기간 전체: 가운데 값 %+.2f%%p · 플러스 %d / %d · 세 기간 모두 플러스 %d개" % (cid, st.median(lk), sum(x > 0 for x in lk), len(lk), both))
    with open(os.path.join(C.OUT, "legs_refute_wide.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["cand", "code", "find", "h1", "h2", "changed_lock"])
        for cid, R in out.items():
            for r in R:
                w.writerow([cid, r[0]] + ["%.4f" % x for x in r[1:4]] + [r[4]])


if __name__ == "__main__":
    main()
