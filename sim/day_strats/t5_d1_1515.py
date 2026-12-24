"""팀 5 · d1 후보 1 — 재조정이 끝나는 15:15의 되돌림(주문 없음, 새 날로 지켜볼 것)

까닭: 2배 ETF(특히 2026-05-27에 상장된 삼성전자 · SK하이닉스 단일종목 2배)는 장 끝에 그날 등락과 같은 방향으로 기초 자산을 사고판다. 1분봉에서 그 주문이 15:15에 끝나는 자국이 보인다:
      15:15:00 ~ 15:16:00 한 분에 그날 등락의 반대로 튄다(오른 날 · 내린 날 모두, 삼성 · 하이닉스가 든 종목만, 하루 378분 가운데 되돌림 1위).
규칙(일반 계좌)
  2026-05-27(단일종목 2배 상장일)부터. 종목 다섯: KODEX 레버리지 122630 · KODEX 반도체레버리지 494310 · TIGER 반도체TOP10레버리지 488080 · KODEX SK하이닉스단일종목레버리지 0193T0 · KODEX 삼성전자단일종목레버리지 0193W0
  15:13 값이 전날 종가보다 5% 넘게 내린 종목을 15:14에(1분봉 시가 + max(한 칸, 0.05%)) 고르게 나눠 사서 15:18에(그 봉의 시가 − max(한 칸, 0.05%)) 판다. 수수료 각 0.015%.
  돈: 1 − 그날 낮 층이 쓴 비율(낮 층은 종가까지 묶임). 15:18에 팔아 밤 층 돈은 종가 단일가 앞에 돌아온다.
퇴직연금판 daily("pen"): 069500(KODEX 200)이 2.5% 넘게 내리면 15:14에 사서 종가 단일가. 돈 = 0.7 × (1 − 낮 층 비율)
이웃 값은 PARAMS를 바꿔 본다: th 4 · 6 · 8, buy 1513 · 1515, sell 1517 · c(종가 단일가), codes 하나씩, gate 1(지난 40거래일 122630의 15:15 한 분 기울기 t ≤ −2일 때만).

  python3 sim/day_strats/t5_d1_1515.py                     찾은 기간(~ 2026-09-30)
  T5_ROLE=verify python3 sim/day_strats/t5_d1_1515.py      처음 보는 기간(2026-10-01 ~)도
"""
import math
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), HERE]
from sim import t5lib as T  # noqa: E402

PARAMS = {"codes": ("122630", "494310", "488080", "0193T0", "0193W0"), "th": 5.0, "look": "1513", "buy": "1514", "sell": "1518", "start": "20260527", "gate": 0, "cost2": 0}
PEN = {"codes": ("069500",), "th": 2.5, "look": "1513", "buy": "1514", "sell": "c", "start": "20260527", "gate": 0, "cost2": 0}
END = "99999999" if T.ROLE == "verify" else "20260930"
TIMES = ("1510", "1511", "1512", "1513", "1514", "1515", "1516", "1517", "1518", "1519")
_M, _W = {}, {}


def minute(code):
    """{날: {'1513': 그 시각 뒤 첫 봉의 시가, …, 'c': 15:30 종가 단일가, 'pc': 전날 종가}}"""
    if code in _M:
        return _M[code]
    B, out, pc = {}, {}, None
    with open(os.path.join(T.DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
        next(f)
        for ln in f:
            a = ln.split(",")
            if a[0][:8] > END:
                break
            if "1510" <= a[0][8:12] <= "1534":
                B.setdefault(a[0][:8], []).append((a[0][8:12], float(a[1]), float(a[4])))
    for d in sorted(B):
        reg, au = [b for b in B[d] if b[0] < "1520"], [b for b in B[d] if b[0] >= "1528"]
        if not reg or not au:
            pc = None
            continue
        if pc:
            x = {t: next((b[1] for b in reg if b[0] >= t), reg[-1][2]) for t in TIMES}
            out[d] = dict(x, c=au[-1][2], pc=pc)
        pc = au[-1][2]
    _M[code] = out
    return out


def day_weight():
    """지금 규칙의 낮 층이 그날 쓴 돈의 비율 {날: w}(같은 돈을 두 번 쓰지 않으려고). 시험대로 계산"""
    if not _W:
        import t4_final as F
        from sim import day_eval as E
        _, legs, _ = E.run(F.make({"ag": "rethink", "clv": 0.0}), E.load_data(), "gen", "20220101", "20261221", 1.0)
        for x in legs:
            if x["tag"] == "cal2":
                _W[x["d0"]] = _W.get(x["d0"], 0.0) + x["w"]
        _W.setdefault("", 0.0)
    return _W


def gate(win=40, tmin=2.0):
    X = minute("122630")
    ds = sorted(X)
    v = [((X[d]["1515"] / X[d]["pc"] - 1) * 100, (X[d]["1516"] / X[d]["1515"] - 1) * 100) for d in ds]
    g = {}
    for i, d in enumerate(ds):
        h = v[max(0, i - win):i]
        if len(h) == win:
            s = sum(p * p for p, _ in h)
            b = sum(p * q for p, q in h) / s
            g[d] = b / (math.sqrt(sum((p * (q - b * p)) ** 2 for p, q in h)) / s) <= -tmin
    return g


def trades(p=None):
    """[(날, 종목, 비용 뺀 %)]"""
    p = dict(PARAMS, **(p or {}))
    g = gate() if p["gate"] else None
    L = []
    for c in p["codes"]:
        for d, x in minute(c).items():
            if d >= p["start"] and (g is None or g.get(d)) and (x[p["look"]] / x["pc"] - 1) * 100 <= -p["th"]:
                q0, b, q = x[p["buy"]], T.buy_mid(x[p["buy"]]), x[p["sell"]]
                s = q if p["sell"] == "c" else T.sell_mid(q)
                L.append((d, c, T.net2(q0, b, q, s) if p["cost2"] else T.net(b, s)))
    return sorted(L)


def daily(kind="gen", p=None):
    """{날: 계좌에 더해지는 %} — sim.t5lib.add(kind, daily(kind))로 지금 추천에 더한다"""
    base = PEN if kind.startswith("pen") else PARAMS
    W, D = day_weight(), {}
    for d, _, r in trades(dict(base, **(p or {}))):
        D.setdefault(d, []).append(r)
    k = 0.7 if kind.startswith("pen") else 1.0
    return {d: st.mean(v) * k * max(0.0, 1 - W.get(d, 0.0)) for d, v in D.items()}


def main():
    spans = [("20260527", "20260930")] + ([("20261001", "20261221")] if T.ROLE == "verify" else [])
    for a, b in spans:
        print("==", a, "~", b)
        for kind in ("gen", "pen"):
            for c2 in (0, 1):
                D = {d: r for d, r in daily(kind, {"cost2": c2}).items() if a <= d <= b}
                T.score(sorted(D.items()), "%s%s" % (kind, " 비용 두 배" if c2 else ""))
                T.add(kind, D, a, b, name=kind)
        cut = lambda p: [(d, r) for d, _, r in trades(p) if a <= d <= b]
        for n, p in [("한 번씩(기본)", {})] + [("문턱 %g%%" % t, {"th": t}) for t in (3, 4, 6, 8)] + [("산 시각 " + t, {"buy": t}) for t in ("1513", "1515")] + [("판 시각 " + t, {"sell": t}) for t in ("1517", "1519", "c")] + [("스스로 켜지는 문", {"gate": 1})] + [(c, {"codes": (c,)}) for c in PARAMS["codes"]] + [("코스닥 2배(대조)", {"codes": ("233740", "233160")}), ("2차전지 2배(대조)", {"codes": ("462330", "412570")})]:
            T.score(cut(p), n)
        U = [(d, -(x["1518"] / x["1514"] - 1) * 100) for c in PARAMS["codes"] for d, x in minute(c).items() if a <= d <= b and (x["1513"] / x["pc"] - 1) * 100 >= 5]
        T.score(U, "거울: 5%↑ 오른 날 내림(비용 앞)")
        T.score([(d, (-1 if x["1515"] < x["pc"] else 1) * -(x["1516"] / x["1515"] - 1) * 100) for c in PARAMS["codes"] for d, x in minute(c).items() if a <= d <= b and abs(x["1515"] / x["pc"] - 1) >= .05], "15:15 한 분 되돌림(양쪽, 비용 앞)")


if __name__ == "__main__":
    main()
