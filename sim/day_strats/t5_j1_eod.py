#!/usr/bin/env python3
"""팀 5 · j1 후보 — 장 끝 20분을 '호가 간격이 좁은 테마 ETF 일곱'에서만, 중간가로 기다려 사서 종가 단일가에 판다. 주문 없음.

새로운 것은 신호가 아니라 비용이다. 지난 팀 후보(t4 x4 ③, 테마 37개)는 잠근 기간에도 비용 전 움직임이 그대로였지만 비용 가정(한쪽 max(한 칸, 0.05%) + 수수료)이 60%를 먹어 '약함'이었다.
j1이 실시간 호가 기록(2026-12-21 · 22, 15:00 ~ 15:20)으로 진짜 간격을 재니 37개의 평균은 0.09%이지만 일곱은 0.031 ~ 0.057%였다. 그 일곱만 쓴다(손익이 아니라 간격 ≤ 0.06%로 골랐다).
규칙
  날마다 15:10에 일곱 종목을 같은 금액씩 산다. 중간가 주문(키움 매매구분 29, 매수 · 매도호가의 가운데 값)을 걸고 15:19까지 안 되면 시장가.
  종가 단일가에 모두 판다. 돈 = 1 − 낮 층이 쓴 비율 − 밤 층 B가 단일가에서 살 몫. 퇴직연금은 0.7 × (1 − 낮 층이 쓴 비율).
비용(cost)
  mid   15:10 직전 체결가 + 0.35 × 간격 + 수수료 0.03%(실측한 중간가 비용. 1천만 원 크기에서 가운데 값 대비)
  take  간격의 절반 + 0.03%(시장가)      old  max(한 칸, 0.05%) + 0.03%(지난 팀 가정)      x2  mid의 두 배
자료  min   1분봉(2025-12-01 ~): 15:09 봉 종가 → 15:30 단일가 값
      hour  1시간봉(2023-12-21 ~, 일곱 중 자료가 있는 다섯): 15:00 값 → 종가. 1분봉이 없는 앞 기간의 확인용(산 시각이 10분 이르다)

  python3 sim/day_strats/t5_j1_eod.py                      찾은 기간(1분봉 ~ 2026-09-30, 1시간봉 2025-06 ~ 2026-09)
  T5_ROLE=verify python3 sim/day_strats/t5_j1_eod.py       처음 보는 기간(1분봉 2026-10-01 ~, 1시간봉 2023-12-21 ~ 2025-05-31 · 2026-10 ~)
함수: legs(cost, at, codes, src) → [(날, 종목, %)], daily(kind, cost, …) → {날: 지금 추천에 더할 계좌 %}(sim.t5lib.add에 그대로)
"""
import csv
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), HERE]
from sim import t5lib as T  # noqa: E402

SPREAD = {"091160": .034, "139260": .042, "395160": .038, "396500": .031, "487240": .050, "498400": .042, "445290": .057}     # %, 2026-12-21 실측
CODES = tuple(SPREAD)
MIN_LOCK = "20260930"
LATE = {"20231116", "20241114", "20251113", "20261119"}     # 수능일: 10:00 ~ 16:30 장. 1분봉은 한 시간 밀어 읽고, 1시간봉은 뺀다
_M, _W = {}, {}


def minute(code):
    """{날: {'HHMM': 종가}} — 15:30은 종가 단일가"""
    if code not in _M:
        D = {}
        with open(os.path.join(T.DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                d = r["tm"][:8]
                if T.ROLE == "verify" or d <= MIN_LOCK:
                    D.setdefault(d, {})[r["tm"][8:12]] = float(r["c"])
        for d in LATE & set(D):
            D[d] = {"%02d%s" % (int(k[:2]) - 1, k[2:]): v for k, v in D[d].items()}
        _M[code] = {d: b for d, b in D.items() if len(b) > 300 and "1530" in b}
    return _M[code]


def before(b, hhmm):
    ks = [k for k in b if k < hhmm]
    return b[max(ks)] if ks else None


def cost_of(code, px, cost):
    sp, tk = SPREAD.get(code, 0.09), T.tick(px) / px * 100
    return {"0": 0.0, "mid": .35 * sp + .03, "take": sp / 2 + .03, "old": max(tk, .05) + .03, "x2": 2 * (.35 * sp + .03)}[cost]


def legs(cost="mid", at="1510", codes=CODES, src="min", out="1530"):
    L = []
    for c in codes:
        if src == "min":
            for d, b in minute(c).items():
                p, q = before(b, at), b["1530"] if out == "1530" else before(b, out)
                if p and q:
                    L.append((d, c, (q / p - 1) * 100 - cost_of(c, p, cost)))
        else:
            if not os.path.exists(os.path.join(T.NEW, "hour", c + ".csv")):
                continue
            H = T.hour(c)
            with open(os.path.join(T.NEW, "etfday", c + ".csv"), encoding="utf-8") as f:
                D = {r["date"]: (r["date"], float(r["open"] or 0), 0, 0, float(r["close"] or 0)) for r in csv.DictReader(f) if r["date"] in H}
            for d in set(H) - LATE:
                q = T.close_raw(H, D, d) if d in D and D[d][1] else None
                if q and "1400" in H[d]:
                    p = H[d]["1400"][3]
                    L.append((d, c, (q / p - 1) * 100 - cost_of(c, p, cost)))
    return sorted(L)


def weights():
    """({날: 낮 층 비율}, {날: 밤 층 B 비율}) — 비율만 쓰고 손익은 보지 않는다"""
    if not _W:
        import t4_final as F
        from sim import day_eval as E
        _, G, _ = E.run(F.make({"ag": "rethink", "clv": 0.0}), E.load_data(), "gen", "20220101", "20261221", 1.0)
        a, b = {}, {}
        for x in G:
            k = a if x["tag"] == "cal2" else b
            k[x["d0"]] = k.get(x["d0"], 0.0) + x["w"]
        _W["day"], _W["night"] = a, b
    return _W["day"], _W["night"]


def byday(L):
    D = {}
    for d, _, r in L:
        D.setdefault(d, []).append(r)
    return {d: st.mean(v) for d, v in D.items()}


def daily(kind="gen", cost="mid", **kw):
    a, b = weights()
    f = (lambda d: .7 * (1 - a.get(d, 0.0))) if kind.startswith("pen") else (lambda d: 1 - a.get(d, 0.0) - b.get(d, 0.0))
    return {d: r * max(0.0, f(d)) for d, r in byday(legs(cost, **kw)).items()}


def main():
    V = T.ROLE == "verify"
    cut = lambda D, a, b: sorted((d, r) for d, r in D.items() if a <= d <= b)
    for a, b in [("20251201", "20260930")] + ([("20261001", "20261222")] if V else []):
        print("== 1분봉", a, "~", b, "(날마다 일곱의 평균, 매일)")
        for c in ("0", "mid", "take", "old", "x2"):
            T.score(cut(byday(legs(c)), a, b), "비용 " + c)
        for h in ("1500", "1505", "1511", "1512", "1515", "1519"):
            T.score(cut(byday(legs("mid", at=h)), a, b), "이웃: %s에 삼" % h)
        for h, o in (("1310", "1330"), ("1410", "1430"), ("1440", "1500"), ("1510", "1520")):
            T.score(cut(byday(legs("0", at=h, out=o)), a, b), "대조(비용 앞) %s → %s" % (h, o))
        for c in CODES:
            T.score(cut(byday(legs("mid", codes=(c,))), a, b), c)
        W, _ = weights()
        T.score([x for x in cut(byday(legs("mid")), a, b) if x[0] not in W], "낮 층이 쉰 날만")
        for k in ("gen", "pen"):
            for c in ("mid", "take", "x2"):
                T.add(k, dict(cut(daily(k, c), a, b)), a, b, name="%s %s" % (k, c))
    for a, b in ([("20231221", "20250531")] if V else []) + [("20250601", "20260930")] + ([("20261001", "20261222")] if V else []):
        print("== 1시간봉 15:00 → 종가", a, "~", b)
        for c in ("0", "mid", "x2"):
            T.score(cut(byday(legs(c, src="hour")), a, b), "비용 " + c)
        for k in ("gen", "pen"):
            T.add(k, dict(cut(daily(k, "mid", src="hour"), a, b)), a, b, name=k + " mid")


if __name__ == "__main__":
    main()
