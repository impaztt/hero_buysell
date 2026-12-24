"""장중에 다시 판단 A — 종목마다 '오후에 이어 가는 버릇'을 걸어가며 배운다.

9시에 쉰 날이든 산 날이든 12 · 13 · 14 · 15시 정각에 다시 본다. 관심 종목마다 바로 앞 N거래일(그날 제외)의
(그 시각까지의 움직임 z → 남은 시간 등락 y) 직선 기울기를 배워 오늘의 남은 시간 등락을 어림하고,
어림이 문턱(%)을 넘는 종목 가운데 위 K개를 그 시각 몫의 돈으로 사서 종가 단일가에 판다. 시각마다 몫은 같다(frac ÷ 4).
시각 · 종목 · 방향(이어 감 / 되돌림)을 사람이 고르지 않는다. 고정한 것은 N · K · 문턱 · 줄이는 정도 · 거래대금 하한뿐이다.

python3 -m는 쓰지 않는다: uv run --with numpy==2.5.5 python sim/sapal_strats/t4_x1_adapt.py [--params '{"K":3}'] [--hist] [--json 파일]
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import t4_x1_core as C

PARAMS = dict(N=90, K=2, mg=0.20, shr=0.09, amin=100.0, frac=1.0, lev=True, slots=[12, 13, 14, 15])


def predict(P, p):
    """어림한 남은 시간 등락 %. 그날 앞의 N거래일만 쓴다."""
    N = int(p["N"]); Q = np.full(P.Z.shape, np.nan)
    for a in range(Q.shape[0]):
        for b in range(Q.shape[1]):
            z, y = P.Z[a, b], np.clip(P.Y[a, b], -1.5, 1.5)
            for t in range(N, Q.shape[2]):
                if np.isnan(z[t]) or np.isnan(P.V5[a, t]):
                    continue
                zz, yy = z[t - N:t], y[t - N:t]
                ok = ~np.isnan(zz) & ~np.isnan(yy)
                if ok.sum() < N * 0.8:
                    continue
                zz, yy = zz[ok], yy[ok]
                s = ((zz - zz.mean()) ** 2).sum()
                be = ((zz - zz.mean()) * (yy - yy.mean())).sum() / (s + p["shr"] * len(zz))
                Q[a, b, t] = (0.5 * yy.mean() + be * (z[t] - zz.mean())) * P.V5[a, t]
    return Q


def weights(P, p, Q=None):
    Q = predict(P, p) if Q is None else Q
    W = np.zeros(Q.shape); n = len(p["slots"])
    for b, H in enumerate(C.SLOTS):
        if H not in p["slots"]:
            continue
        ok = (P.AM >= p["amin"]) & ~np.isnan(Q[:, b]) & ~np.isnan(P.E[:, b])
        if not p["lev"]:
            ok &= ~P.lev[:, None]
        q = np.where(ok, Q[:, b], -9.0)
        for t in range(q.shape[1]):
            k = [a for a in np.argsort(-q[:, t], kind="stable")[:int(p["K"])] if q[a, t] >= p["mg"]]
            for a in k:
                W[a, b, t] = p["frac"] / n / len(k)
    return W


if __name__ == "__main__":
    a = C.cli(__doc__); p = dict(PARAMS, **json.loads(a.params))
    P = C.Panel(a.delay); W = weights(P, p)
    C.score(P, W, a, "오후 다시 판단 A(버릇을 배움) " + json.dumps(p, ensure_ascii=False))
    if a.list:
        R = P.ret()
        for t in range(P.n0, len(P.days)):
            for b, H in enumerate(C.SLOTS):
                for i in np.where(W[:, b, t] > 0)[0]:
                    print(P.days[t], H, P.codes[i], P.name[P.codes[i]], "%.3f %+.2f%%" % (W[i, b, t], R[i, b, t]))
