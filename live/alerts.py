#!/usr/bin/env python3
"""멈춤 규칙 알림(§4-59의 R3) — 알리기만 한다. 주문도, 가상 장부의 매매도 바꾸지 않는다.

등록한 시험(R3)에서 자동으로 줄이거나 멈추게 둘 규칙은 없었다. 그래서 두 가지를 '알림'으로만 쓴다.

  (가) 계좌가 지난 고점에서 −12% / −18% 아래로 내려가면 알림(무엇을 할지는 사용자가 정한다)
  (나) 일반 계좌 낮 거래 손익(계좌 %)의 누적 검사(CUSUM): S = max(0, S + (m / σ²)(m / 2 − x)), m = 0.32
       σ = 지난 낮 거래 194번(2022-01-03 ~ 2026-12-21, 평균 +0.620% · 표준편차 2.361%)과 새 거래를 합친 표준편차
       S ≥ 1.55면 알림. 우위가 살아 있을 때 잘못 울리는 것은 평균 10년에 한 번쯤이고,
       우위가 사라진 뒤 울리기까지는 가운데 값으로 2 ~ 3년 걸렸다(그래서 빨리 알려 주는 장치가 아니다).

읽는 것: collect/data/shadow/book_live.json(가상 계좌 장부, live/book.py). 장 뒤 daily.sh가 부르고, 화면(web/build.py의 _sh_book)이 같은 값을 보인다.

  python3 -m live.alerts
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOK = os.path.join(ROOT, "collect", "data", "shadow", "book_live.json")
DD_HALF, DD_STOP = -12.0, -18.0                 # (가) 고점 대비 %
M, H = 0.32, 1.55                               # (나) 좋음 수준(한 번 %), 문턱
HIST = (194, 0.620, 2.361)                      # 지난 낮 거래: 수, 평균 %, 표준편차 %(팀 7 c-stop의 거래 열)
NAMES = {"gen": "일반", "pen": "퇴직연금"}


def drawdown(cap, eq):
    """eq = [[날, 가진 돈, 그날 %], ...] → (고점, 고점의 날, 지금, 고점 대비 %, 가장 깊었던 %)"""
    peak, pday, worst, now = float(cap), None, 0.0, float(cap)
    for d, e, *_ in eq:
        now = float(e)
        if now > peak:
            peak, pday = now, d
        worst = min(worst, (now / peak - 1) * 100)
    return peak, pday, now, (now / peak - 1) * 100, worst


def cusum(xs, hist=HIST, m=M):
    """낮 거래 손익 열(계좌 %) → (지금의 S, 가장 컸던 S, 쓴 표준편차). σ는 그 거래까지의 지난 기록 + 새 거래."""
    n, s1, s2 = hist[0], hist[0] * hist[1], (hist[0] - 1) * hist[2] ** 2 + hist[0] * hist[1] ** 2      # 표본 표준편차에서 제곱합을 되짚는다
    S, top, sd = 0.0, 0.0, hist[2]
    for x in xs:
        n, s1, s2 = n + 1, s1 + x, s2 + x * x
        sd = math.sqrt(max((s2 - s1 * s1 / n) / (n - 1), 1e-12))                                      # 등록한 시험(팀 7 c-stop)과 같은 표본 분산
        S = max(0.0, S + (m / sd ** 2) * (m / 2 - x))
        top = max(top, S)
    return S, top, sd


def check(state):
    """장부 상태 → {"acc": {계좌: {...}}, "msgs": [알림 문장]}. 알림이 없으면 msgs는 빈 목록."""
    out, msgs = {}, []
    cap = state.get("cap")
    for k, a in (state.get("acc") or {}).items():
        eq = a.get("eq") or []
        c0 = cap or (eq[0][1] / (1 + eq[0][2] / 100) if eq else a.get("eq0") or 0)
        if not c0:
            continue
        peak, pday, now, dd, worst = drawdown(c0, eq)
        level = 18 if dd <= DD_STOP else 12 if dd <= DD_HALF else 0
        r = {"peak": round(peak), "peak_day": pday, "now": round(now), "dd": round(dd, 2), "worst": round(worst, 2), "level": level, "days": len(eq)}
        if level:
            msgs.append("%s 계좌가 고점(%s원%s)에서 %.1f%% 내려와 있습니다(알림 선 %d%%). 자동으로는 아무것도 하지 않습니다. 줄이거나 멈출지는 사용자가 정합니다." % (
                NAMES.get(k, k), format(round(peak), ","), "" if not pday else ", " + pday, dd, -level))
        if k == "gen":
            xs = [t["pct"] for t in a.get("trades") or [] if t.get("leg") == "day" and isinstance(t.get("pct"), (int, float))]
            S, top, sd = cusum(xs)
            r.update(cusum=round(S, 3), cusum_top=round(top, 3), cusum_h=H, n_day=len(xs), sd=round(sd, 3))
            if S >= H:
                msgs.append("일반 계좌 낮 거래 %d번의 누적 검사 값이 %.2f로 문턱 %.2f을 넘었습니다. 낮 층의 우위가 약해졌을 수 있습니다. 자동으로는 아무것도 하지 않습니다." % (len(xs), S, H))
        out[k] = r
    return {"acc": out, "msgs": msgs}


def load(path=BOOK):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    s = load()
    if not s:
        print("멈춤 규칙 알림: 가상 장부 파일이 아직 없습니다(%s)" % BOOK)
        return
    r = check(s)
    for k, a in r["acc"].items():
        print("멈춤 규칙 알림 · %s 계좌: 고점 대비 %+.2f%%(가장 깊었던 때 %+.2f%%, 알림 선 %d%% · %d%%) · %d거래일%s" % (
            NAMES.get(k, k), a["dd"], a["worst"], DD_HALF, DD_STOP, a["days"],
            "" if "cusum" not in a else " · 낮 거래 %d번 누적 검사 %.2f / %.2f" % (a["n_day"], a["cusum"], a["cusum_h"])))
    for m in r["msgs"]:
        print("!! " + m)
    if not r["msgs"]:
        print("  울린 알림 없음(알리기만 하는 장치이고, 매매를 바꾸지 않습니다)")


if __name__ == "__main__":
    main()
