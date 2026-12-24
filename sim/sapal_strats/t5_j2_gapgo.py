"""t5 j2 — '크게 올라 시작했고 첫 시간에도 크게 오른 업종'만 10시에 사서 15시에 판다(하루 1 ~ 3번, 나머지 날은 안 함). 약한 후보다: 1시간봉이 잠긴 기간(2023-12 ~ 2025-05 · 2026-10 ~)이 첫 시험이다.

규칙(업종 대표 1배 ETF 17개, 성적을 보기 전에 정함)
  v5 = 직전 5거래일의 (9 ~ 15시 고가 − 저가) ÷ 그 앞날 15시 값의 평균.  간격 g = (9시 시가 ÷ 앞날 15시 값 − 1) ÷ v5.  첫 시간 f = (10시 값 ÷ 9시 시가 − 1) ÷ v5.
  10:00에 g ≥ 0.5 이고 f ≥ 0.5 인 업종을 (g + f) 큰 순으로 3개까지, 하나에 돈의 1/3씩 10시 값 + max(한 칸, 0.05%)에 사서 15:00 값 − max(한 칸, 0.05%)에 판다. 수수료 0.03%.
  9시에 열지 않은 날(수능 · 새해 첫날)은 안 한다. 값은 모두 1시간봉(sim/t5lib.hour) 하나로 재므로 일봉이 필요 없다.
daily(rest=True)   지금 추천의 낮 층(233740)이 쉰 날만 → T.add에 그대로 넣어도 돈이 겹치지 않는다(15시에 팔므로 밤 층과도 안 겹침). rest=False는 신호 자체를 보는 값(모든 날)
trades(...)        [(날, 업종, 코드, g, f, 비용 뒤 %, 비용 두 배 %)]
실행: PYTHONPATH=. python3 sim/sapal_strats/t5_j2_gapgo.py            (T5_ROLE=verify면 처음 보는 기간까지. 기간별로 나눠 찍는다)
"""
import json
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim import t5lib as T

SEC = {"코스닥150": "229200", "코스피200": "069500", "반도체": "091160", "2차전지": "305720", "바이오": "244580", "자동차": "091180", "은행": "091170", "증권": "102970", "조선": "466920", "방산": "449450",
       "로봇": "445290", "건설": "117700", "철강": "117680", "화장품": "228790", "인터넷": "157490", "에너지화학": "139250", "원자력": "434730"}
HRS = ("0900", "1000", "1100", "1200", "1300", "1400")
_S = {}


def signals(code):
    """{날: (g, f, 10시 값, 15시 값)} — 그날 값은 9시 시가와 10시 값만 판단에 쓴다"""
    if code in _S:
        return _S[code]
    H = {d: b for d, b in T.hour(code).items() if "0900" in b and "1000" in b and "1400" in b}
    D, rng, o = sorted(H), {}, {}
    for i in range(1, len(D)):
        b = [H[D[i]][h] for h in HRS if h in H[D[i]]]
        rng[D[i]] = (max(x[1] for x in b) - min(x[2] for x in b)) / H[D[i - 1]]["1400"][3]
    for i in range(8, len(D)):
        b, v5 = H[D[i]], st.mean(rng[x] for x in D[i - 5:i])
        p9, p10, p15 = b["0900"][0], b["1000"][0], b["1400"][3]
        if v5 > 0 and p9 > 0:
            o[D[i]] = ((p9 / H[D[i - 1]]["1400"][3] - 1) / v5, (p10 / p9 - 1) / v5, p10, p15)
    _S[code] = o
    return o


def trades(g0=0.5, f0=0.5, k=3, rest=False, codes=None):
    B = {d: r for d, r in json.load(open(os.path.join(T.DATA, "team5", "base.json")))["gen_day"]}
    by = {}
    for nm, c in (codes or SEC).items():
        for d, (g, f, p10, p15) in signals(c).items():
            if g >= g0 and f >= f0 and (not rest or B.get(d) == 0):
                b, s = T.buy_mid(p10), T.sell_mid(p15)
                by.setdefault(d, []).append((d, nm, c, g, f, T.net(b, s), T.net2(p10, b, p15, s)))
    return [x for d in sorted(by) for x in sorted(by[d], key=lambda x: -(x[3] + x[4]))[:k]]


def daily(rest=True, dbl=False, k=3, **kw):
    o = {}
    for x in trades(k=k, rest=rest, **kw):
        o[x[0]] = o.get(x[0], 0.0) + x[6 if dbl else 5] / k
    return o


def _t(rows):
    dd = {}
    for d, x in rows:
        dd.setdefault(d, []).append(x)
    v = [st.mean(x) for x in dd.values()]
    return st.mean(v) / (st.stdev(v) / math.sqrt(len(v))) if len(v) > 3 else float("nan")


if __name__ == "__main__":
    P = [("찾은 기간", "20250616", "20260930")] + ([("처음 보는 앞", "20231221", "20250531"), ("처음 보는 뒤", "20261001", "20261222")] if T.ROLE == "verify" else [])
    for nm, a, b in P:
        for rest in (False, True):
            for g0, f0 in ((.5, .5), (.4, .4), (.6, .6), (.4, .5), (.5, .4)):
                L = [x for x in trades(g0, f0, rest=rest) if a <= x[0] <= b]
                if len(L) < 4:
                    print(nm, g0, f0, len(L), "번뿐"); continue
                v = sorted(r for d, r in daily(rest, g0=g0, f0=f0).items() if a <= d <= b); w = sum(r for d, r in daily(rest, True, g0=g0, f0=f0).items() if a <= d <= b)
                print("%s %s %.1f · %.1f  %3d번 %3d일 한 번 %+.3f(두 배 %+.3f) 날 t %+.1f 이김 %2.0f%% | 계좌 합 %+.1f 두 배 %+.1f 좋은 3일 빼면 %+.1f" % (nm, "쉰 날 " if rest else "모든 날", g0, f0, len(L), len(v), st.mean(x[5] for x in L), st.mean(x[6] for x in L), _t([(x[0], x[5]) for x in L]), 100 * sum(x[5] > 0 for x in L) / len(L), sum(v), w, sum(v[:-3])))
        T.add("gen", daily(), a, b, name=nm + " 쉰 날 더함")
