"""팀 5 · d1 후보 2 — 밤 층 B를 종가 단일가가 아니라 15:14에 산다(주문 없음, 새 자리가 아니라 사는 시각을 바꾸는 것)

까닭: 크게 내린 날 재조정 매도가 15:15 앞에 끝나고, 2배 ETF의 종가 단일가는 오히려 튀어 오른다(233740 z ≤ −0.8인 날 15:19 → 단일가 +0.39%). 밤 층 B는 바로 그런 날에만 사므로 단일가에 사는 것이 가장 비싸다.
규칙: 밤 층 B의 조건(코스닥 지수가 직전 5일 하루 폭의 0.8배 넘게 하락, 앞날 VIX ≥ 20)을 15:13 값으로 판정해 15:14에 233740을 (1분봉 시가 + max(한 칸, 0.05%)) 산다. 비율 · 다음 날 시가 단일가 매도는 그대로.
      15:13 판정과 종가 판정은 98% 넘게 같다(팀 4 x4가 15:10 값으로 확인). 여기서는 종가로 판정된 밤에서 산 값의 차이만 더한다.
daily() = {밤 층을 산 날: 밤 층 비율 × (종가 + 반 칸 + 0.05% 대 15:14 산 값)의 차 %} → sim.t5lib.add("gen", daily())
wide(z) = 밤 층과 상관없이 코스닥 지수가 z배 넘게 빠진 모든 날의 [(날, 싸게 산 %)] — 표본이 넓은 검사

  python3 sim/day_strats/t5_d1_nb1514.py    ·    T5_ROLE=verify python3 sim/day_strats/t5_d1_nb1514.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), HERE]
import t5_d1_1515 as A  # noqa: E402
T = A.T
CODE = "233740"


def night_weight():
    import t4_final as F
    from sim import day_eval as E
    _, legs, _ = E.run(F.make({"ag": "rethink", "clv": 0.0}), E.load_data(), "gen", "20220101", "20261221", 1.0)
    w = {}
    for x in legs:
        if x["tag"] == "nb":
            w[x["d0"]] = w.get(x["d0"], 0.0) + x["w"]
    return w


def better(x, buy="1514"):
    return (T.buy_close(x["c"]) / T.buy_mid(x[buy]) - 1) * 100


def daily(buy="1514", code=CODE):
    M = A.minute(code)
    return {d: w * better(M[d], buy) for d, w in night_weight().items() if d in M}


def wide(z=0.8, buy="1514", code=CODE):
    B, out, M = {}, [], A.minute(code)
    with open(os.path.join(T.DATA, "kiwoom_idxmin_101.csv"), encoding="utf-8") as f:
        next(f)
        for ln in f:
            a = ln.split(",")
            if a[0][:8] > A.END:
                break
            if a[0][8:12] <= "1534":
                B.setdefault(a[0][:8], []).append((a[0][8:12], float(a[1]), float(a[2]), float(a[3]), float(a[4])))
    h, pc = [], None
    for d in sorted(B):
        b = B[d]
        p = next((x[1] for x in b if x[0] >= "1513"), None)
        if pc and p and len(h) >= 5 and d in M and (p / pc - 1) <= -z * sum(h[-5:]) / 5:
            out.append((d, better(M[d], buy)))
        if pc:
            h.append((max(x[2] for x in b) - min(x[3] for x in b)) / pc)
        pc = b[-1][4]
    return out


def main():
    for a, b in [("20251201", "20260930")] + ([("20261001", "20261221")] if T.ROLE == "verify" else []):
        print("==", a, "~", b)
        D = {d: r for d, r in daily().items() if a <= d <= b}
        T.score(sorted(D.items()), "계좌에 더해지는 %")
        T.add("gen", D, a, b, name="gen")
        for z in (0.5, 0.8, 1.2):
            T.score([x for x in wide(z) if a <= x[0] <= b], "지수 −%.1f배↓ 모든 날, 싸게 산 %%" % z)
        for t in ("1510", "1513", "1515", "1517", "1519"):
            T.score([x for x in wide(0.8, t) if a <= x[0] <= b], "   산 시각 " + t)
        for c in ("229200", "233160", "122630", "462330"):
            T.score([x for x in wide(0.8, "1514", c) if a <= x[0] <= b], "   종목 " + c)


if __name__ == "__main__":
    main()
