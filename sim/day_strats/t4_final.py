"""팀 4 정리(2026-12-22) — 일반 계좌의 합친 구성. 주문 없음, 새 날로 지켜볼 것.

층(위에서부터 돈을 먼저 쓴다. 같은 돈을 두 번 쓰지 않는다)
  낮    지금 규칙 그대로(9시 1분에 233740을 출렁임 비율만큼 사서 종가 단일가에 판다)
  밤 B  지금 추천 그대로(코스닥 지수가 직전 5일 폭의 0.8배 넘게 빠지고 앞날 VIX ≥ 20 → 장 끝에 233740 절반 × 출렁임 비율 → 다음 날 시가 단일가)
  밤 U  새로 더함: B가 아닌 밤이라도 미국이 단기 과매도(S&P500 · 나스닥100 가운데 하나라도 RSI2 < 20, 그날 아침에 이미 아는 값)이고
        코스피가 그날 범위의 아래쪽 20% 안에서 끝나면 장 끝에 233740 절반 × 출렁임 비율 → 다음 날 시가 단일가
  오후  새로 더함(일봉 시험대가 아니라 아래 main에서만): 12 · 13 · 14 · 15시에 2차전지 1배 ETF 셋의 전일비 ÷ 하루 폭 가운데 값 ≥ 0.3이면
        462330(KODEX 2차전지산업레버리지)을 그 시각 몫(돈의 1/8)만큼 사서 종가 단일가에. 낮 층이 쓴 돈과 밤 층 몫 절반(그날 밤을 살지 아직 모르므로 늘)을 비워 둔 나머지로만.
뺀 것: '미국도 과매도면 B를 두 배로'(t4_x4_nights의 us_boost)는 신호가 아니라 크기의 문제라 넣지 않았다. 켜면 오후 층과 종가 단일가의 돈이 겹친다.

ag: "rethink" = 그림자 매매 · 웹이 실제로 쓰는 그해 기준(collect/data/rethink.json), "v5" = 지금 추천(e4_nbv --wf)이 고른 그해 기준(고정해서 층만 켜고 끄며 견주려고).
  python3 -m sim.day_eval sim/day_strats/t4_final.py --to 20261221 --split 20250701            낮 + 밤 B + 밤 U(일봉 시험대)
  python3 -m sim.day_eval sim/day_strats/t4_final.py --params '{"clv":0}'                       밤 U를 끈 것 = 지금 추천
  SAPAL_MIN_LOCK=20261221 uv run --with numpy==2.5.5 python sim/day_strats/t4_final.py          오후 층까지 합친 표(2025-01 ~)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import t4_x4_core as X  # noqa: E402

V5 = {"2022": (0.60, 99.0), "2023": (0.60, 0.5), "2024": (0.58, 0.5), "2025": (0.58, 0.5), "2026": (0.58, 0.5)}
PARAMS = dict(X.BASE, us_boost=1.0, us_r=20.0, clv=0.2, ag="rethink")
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0]}


class S(X.S):
    def base_go(self, V):
        if self.p.get("ag") == "v5" and V.day[:4] in V5:
            self.p["a"], self.p["g"] = V5[V.day[:4]]
        return super().base_go(V)


def make(p):
    return S(dict(PARAMS, **p))


# ---------------------------------------------------------------- 오후 층까지 합친 표
def afternoon(P, reserve=0.5, cap=0.5, thr=0.3, buy=("462330",)):
    """→ 날짜별 {날: (보통, 비용 두 배, 1분 늦게, 넣는 비율)} (넣는 비율은 돈 전부를 쓴 경우. 실제 몫은 combine이 줄인다)"""
    import numpy as np
    import t4_x1_sector as B
    W = B.weights(P, dict(B.PARAMS, thr=thr, bat_buy=list(buy), semi_slots=[]))
    f = lambda R: np.nansum(W * np.nan_to_num(R), axis=(0, 1))
    a, b, c, w = f(P.ret(1)), f(P.ret(2)), f(P.ret(1, True)), W.sum(axis=(0, 1))
    return {d: (float(a[i]), float(b[i]), float(c[i]), float(w[i])) for i, d in enumerate(P.days)}


def combine(rows, legs, aft, which=0, reserve=0.5, cap=0.5, lim=1.0):
    """일봉 결과에 오후 층을 더한다. 몫 = min(cap, lim − 그날 낮 층이 넣은 비율 − 밤 층 몫 reserve). → rows, 산 날 집합"""
    day = {}
    for x in legs:
        if x["tag"] == "cal2":
            day[x["d0"]] = day.get(x["d0"], 0.0) + x["w"]
    out, buys = [], {x["d0"] for x in legs if x["tag"] not in ("keep", "us", "park", "park2")}
    for d, r, tot in rows:
        a = aft.get(d)
        k = max(0.0, min(cap, lim - reserve - day.get(d, 0.0))) if a else 0.0
        if a and a[3] > 0 and k > 0:
            buys.add(d)
        out.append([d, r + (a[which] * k if a else 0.0), tot])
    return out, buys


def main():
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "sapal_strats"))
    import t4_x1_core as C
    from sim import day_eval as E
    D, P = E.load_data(), C.Panel(1)
    aft = afternoon(P)
    end = min(C.LOCK, "20261221")
    for ag in ("rethink", "v5"):
        for lab, clv, on in (("지금 추천", 0.0, 0), ("+ 밤 U", 0.2, 0), ("+ 오후", 0.0, 1), ("+ 밤 U + 오후", 0.2, 1)):
            for cx in (1.0, 2.0):
                rows, legs, _ = E.run(make({"ag": ag, "clv": clv}), D, "gen", "20220101", end, cx)
                if on:
                    rows, _b = combine(rows, legs, aft, 0 if cx == 1.0 else 1)
                for a, b in (("20250101", "20250630"), ("20250701", "20261221"), ("20261001", "20261221")):
                    s = E.summary([r for r in rows if a <= r[0] <= b], [])
                    print("%-8s %-14s 비용%d배 %s ~ %s 합 %+.1f%% 줄어든 폭 %.1f 가장 나쁜 날 %.1f" % (ag, lab, cx, a, b, s["ret"], s["mdd"], s["worst"]))


if __name__ == "__main__":
    main()
