"""장중에 다시 판단 B — 2차전지 · 반도체는 낮의 방향이 오후에 이어진다.

12 · 13 · 14 · 15시 정각마다 2차전지 업종의 z(1배 ETF 셋의 가운데 값)가 문턱 이상이면 그 시각 몫의 돈으로 KODEX 2차전지산업레버리지(462330)를
사서 종가 단일가에 판다. 15시에는 반도체 업종의 z가 문턱 이상이면 KODEX 반도체레버리지(494310)도 같이 산다(15시 몫을 나눔).
배우는 것이 없다(매개변수는 문턱 하나). 9시의 산다 / 쉰다와 상관없이 본다.

uv run --with numpy==2.5.5 python sim/sapal_strats/t4_x1_sector.py [--params '{"thr":0.5}'] [--hist] [--json 파일]
퇴직연금 계좌(1배만, 70%까지): --params '{"bat_buy":["305720"],"semi_buy":["396500"],"frac":0.7}'
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import t4_x1_core as C

PARAMS = dict(thr=0.3, frac=1.0, bat_sig=["305720", "305540", "364980"], bat_buy=["462330"], bat_slots=[12, 13, 14, 15],
              semi_sig=["091160", "091230", "396500"], semi_buy=["494310"], semi_slots=[15])


def weights(P, p):
    W = np.zeros(P.Z.shape); n = len(set(p["bat_slots"]) | set(p["semi_slots"])); ix = {c: i for i, c in enumerate(P.codes)}
    for b, H in enumerate(C.SLOTS):
        for t in range(W.shape[2]):
            k = []
            for sig, buy, sl in ((p["bat_sig"], p["bat_buy"], p["bat_slots"]), (p["semi_sig"], p["semi_buy"], p["semi_slots"])):
                if H not in sl:
                    continue
                z = np.array([P.Z[ix[c], b, t] for c in sig if c in ix]); z = z[~np.isnan(z)]
                if len(z) and np.median(z) >= p["thr"]:
                    k += [ix[c] for c in buy if c in ix and not np.isnan(P.E[ix[c], b, t]) and not np.isnan(P.CL[ix[c], t])]
            for a in k:
                W[a, b, t] = p["frac"] / n / len(k)
    return W


if __name__ == "__main__":
    a = C.cli(__doc__); p = dict(PARAMS, **json.loads(a.params))
    P = C.Panel(a.delay)
    C.score(P, weights(P, p), a, "오후 다시 판단 B(2차전지 · 반도체 이어 가기) " + json.dumps(p, ensure_ascii=False))
