#!/usr/bin/env python3
"""RSI와 수급이 같이 들어올 때 사서 방향을 탄다(§4-18). 틱띠기가 아니다: 하루 0 ~ 2번 사서 장 끝(또는 꺾일 때)까지 든다.

  들어가기: 1분봉 RSI(14, 전날에서 이어서 계산)가 ent를 위로 넘는 순간,
            그 1분 거래량이 직전 20분 평균의 v배 이상이고(거래량이 실림),
            최근 5분의 수급(오른 봉의 거래량 − 내린 봉의 거래량, 전체 대비 −1 ~ +1)이 f 이상이면
            다음 1분봉 시가에 한 칸 불리하게 산다. 장 끝 20분 전부터는 사지 않는다.
  나오기  : ex = "close" 장 끝까지 / "trail" 1분봉 종가가 산 뒤 고점에서 하루 폭의 0.3배 밀리면 / "r50" RSI 50 아래 / "vwap" 그날 평균가 −1% 아래.
            산 값에서 하루 폭(vol5, 직전 5일 평균 %)의 stop배 빠지면 손절(한 칸 불리하게).
  손익    : 넣은 돈 대비 %, 거래마다 수수료 왕복 0.03%.

  수급으로 쓴 것은 거래량과 봉의 방향뿐이다. 외국인·기관·프로그램 순매수는 쓰지 못했다:
  키움 종목시간별프로그램매매추이(ka90008)는 ETF에는 빈 값이고, 주식도 날짜를 줘도 오늘 것만 준다(2026-12-17 확인).

사용(저장소 맨 위 폴더에서. 먼저 python -m sim.study_window table 로 collect/data/daytab.json을 만든다)
  python -m sim.ride                       코스닥150레버리지, 1분봉 256일: 날의 범위별 성적과 근처 설정
  python -m sim.ride --code 122630         KODEX 레버리지
  python -m sim.ride --ticks               실제 틱이 있는 날에 같은 신호를 넣는다(체결은 틱으로): 날짜별 거래
"""
import argparse
import json
import math
import statistics
import urllib.request

from . import lab as L
from . import ticks as T

TICK, FEE2, NB = 5, 0.03, 380
DEFAULT = {"ent": 70, "f": 0.6, "v": 2.5, "ex": "close", "stop": 0.5}


def grid(tv):
    """1분봉 [(시작 초, 시, 고, 저, 종, 량)] → 장 시작부터 380칸으로 맞춘 (시, 고, 저, 종, 량, 평균가). 빈 분은 앞 값으로 채운다."""
    t0, cols = tv[0][0], []
    for k in (1, 2, 3, 4, 5):
        g = [None] * NB
        for x in tv:
            i = (x[0] - t0) // 60
            if 0 <= i < NB:
                g[i] = x[k]
        last = tv[0][1]
        for i in range(NB):
            if g[i] is None:
                g[i] = last if k != 5 else 0
            elif k != 5:
                last = g[i]
        cols.append(g)
    O, H, Lo, C, V = cols
    cv = cpv = 0.0
    vw = []
    for k in range(NB):
        cv += V[k]
        cpv += V[k] * (H[k] + Lo[k] + C[k]) / 3
        vw.append(cpv / cv if cv else C[k])
    return O, H, Lo, C, V, vw


def features(days, G, n=14):
    """{날짜: (RSI, 수급, 거래량 배수)} — 날짜순으로 이어서 계산한다."""
    out, au, ad, prev, cnt = {}, 0.0, 0.0, None, 0
    for d in days:
        O, H, Lo, C, V, vw = G[d]
        rsi, flow, vr = [50.0] * NB, [0.0] * NB, [1.0] * NB
        for k in range(NB):
            if prev is not None:
                dv = C[k] - prev
                up, dn = max(dv, 0), max(-dv, 0)
                cnt += 1
                if cnt <= n:
                    au += up / n
                    ad += dn / n
                else:
                    au, ad = (au * (n - 1) + up) / n, (ad * (n - 1) + dn) / n
                rsi[k] = 100 * au / (au + ad) if au + ad > 0 else 50.0
            prev = C[k]
            a = max(0, k - 4)
            sv = sum(V[a:k + 1])
            flow[k] = sum((1 if C[j] > O[j] else -1 if C[j] < O[j] else 0) * V[j] for j in range(a, k + 1)) / sv if sv else 0.0
            b = max(0, k - 20)
            base = sum(V[b:k]) / (k - b) if k - b >= 5 else 0
            vr[k] = V[k] / base if base else 1.0
        out[d] = (rsi, flow, vr)
    return out


def _enter(fe, k, ent, f, v):
    rsi, flow, vr = fe
    return rsi[k - 1] < ent <= rsi[k] and flow[k] >= f and vr[k] >= v


def _leave(g, fe, k, ex, hi, vol5):
    O, H, Lo, C, V, vw = g
    return (ex == "r50" and fe[0][k] < 50) or (ex == "trail" and C[k] <= hi * (1 - 0.3 * vol5 / 100)) or (ex == "vwap" and C[k] < vw[k] * 0.99)


def ride_bars(g, fe, close, vol5, ent=70, f=0.6, v=2.5, ex="close", stop=0.5, k0=3, max_tr=8, last=20):
    """1분봉으로 계산. close: 그날 종가(동시호가). → [{"k_in", "buy", "k_out", "sell", "pct", "why"}]"""
    O, H, Lo, C, V, vw = g
    out, pos, bp, hi, k_in, pend = [], False, 0, 0, 0, None

    def sell(k, price, why):
        out.append({"k_in": k_in, "buy": bp, "k_out": k, "sell": price, "pct": math.log(price / bp) * 100 - FEE2, "why": why})

    for k in range(k0, NB):
        if pend == "buy":
            bp, pos, hi, k_in = O[k] + TICK, True, O[k] + TICK, k
        elif pend == "sell":
            sell(k, O[k] - TICK, "꺾임")
            pos = False
        pend = None
        if pos:
            line = bp * (1 - stop * vol5 / 100)
            if Lo[k] <= line:
                sell(k, min(line, O[k]) - TICK, "손절")
                pos = False
                continue
            hi = max(hi, H[k])
            if k < NB - 1 and _leave(g, fe, k, ex, hi, vol5):
                pend = "sell"
        elif k < NB - last and len(out) < max_tr and _enter(fe, k, ent, f, v):
            pend = "buy"
    if pos:
        sell(NB, close, "장 끝")
    return out


def ride_ticks(rows, g, fe, vol5, t0, ent=70, f=0.6, v=2.5, ex="close", stop=0.5, k0=3, max_tr=8, last=20, tick=TICK):
    """신호는 1분봉으로 보고 체결은 실제 틱으로 한다. rows: [(HHMMSS, 가격, 수량)], t0: 그날 첫 1분봉의 시작 초.
    사는 값 = 신호가 난 다음 분의 첫 체결가 + 한 칸, 파는 값 = 그때의 체결가 − 한 칸. 장 끝 = 마지막 체결가 − 한 칸.
    → [{"buy_t", "buy", "sell_t", "sell", "pct", "why"}]"""
    out, pos, hi, pend, cur = [], None, 0, None, -1
    for t, p, _ in rows[:-1]:
        s = t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100
        k = (s - t0) // 60
        if k != cur:                                              # 새 1분이 시작됐다: 앞 분(cur)의 봉으로 판단한다
            j = cur
            if k0 <= j < NB:
                if pos is not None:
                    hi = max(hi, g[1][j])
                    if j < NB - 1 and _leave(g, fe, j, ex, hi, vol5):
                        pend = "sell"
                elif j < NB - last and len(out) < max_tr and _enter(fe, j, ent, f, v):
                    pend = "buy"
            cur = k
            if pend == "buy":
                pos, hi = (t, p + tick), p + tick
            elif pend == "sell":
                out.append({"buy_t": pos[0], "buy": pos[1], "sell_t": t, "sell": p - tick, "pct": (p - tick) / pos[1] * 100 - 100 - FEE2, "why": "꺾임"})
                pos = None
            pend = None
        if pos is not None and p <= pos[1] * (1 - stop * vol5 / 100):
            out.append({"buy_t": pos[0], "buy": pos[1], "sell_t": t, "sell": p - tick, "pct": (p - tick) / pos[1] * 100 - 100 - FEE2, "why": "손절"})
            pos = None
    if pos is not None:
        t, p, _ = rows[-1]
        out.append({"buy_t": pos[0], "buy": pos[1], "sell_t": t, "sell": p - tick, "pct": (p - tick) / pos[1] * 100 - 100 - FEE2, "why": "장 끝"})
    return out


def naver_daily(code, end="99999999"):
    req = urllib.request.Request("https://api.stock.naver.com/chart/domestic/item/%s/day?startDateTime=200001010000&endDateTime=209912312359" % code, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        d = json.loads(r.read().decode())
    return {x["localDate"]: (float(x["openPrice"]), float(x["highPrice"]), float(x["lowPrice"]), float(x["closePrice"])) for x in d if x.get("openPrice") and x["localDate"] < end}


def load(code="233740", data="collect/data", table="collect/data/daytab.json"):
    """날짜별 표(study_window table)의 날과 특징, 1분봉 칸, 신호 특징."""
    tab = json.load(open(table, encoding="utf-8"))
    tv = L.load_bars_tv("%s/kiwoom_min_%s.csv" % (data, code))
    days = [d for d in tab["days"] if d in tv]
    G = {d: grid(tv[d]) for d in days}
    return tab, days, tv, G, features(days, G)


def _t(x):
    return statistics.mean(x) / (statistics.stdev(x) / len(x) ** 0.5) if len(x) > 2 and statistics.stdev(x) > 0 else 0.0


def main():
    ap = argparse.ArgumentParser(description="RSI와 수급이 같이 들어올 때 사서 방향을 탄다")
    ap.add_argument("--code", default="233740")
    ap.add_argument("--ticks", action="store_true")
    ap.add_argument("--start", default="20261101", help="맞춘 기간의 첫날(그 앞과 나눠 찍는다)")
    a = ap.parse_args()
    tab, days, tv, G, FE = load(a.code)
    F, key = tab["F"], "B" if a.code == "233740" else "A"
    ix = {d: i for i, d in enumerate(tab["days"])}
    vol5 = {d: F[key + "_vol5"][ix[d]] for d in days}
    pup = {d: F[key + "_pup2"][ix[d]] for d in days}
    gd = {d: F["gap_diff"][ix[d]] for d in days}
    if a.ticks:
        raw = T.load_days("collect/data", a.code)
        tot = n = 0
        print("실제 틱이 있는 날(%s) — RSI %d 위로 + 수급 %.1f + 거래량 %.1f배, 장 끝까지. 오를 확률 0.434 이상인 날만" % ((a.code,) + tuple(DEFAULT[k] for k in ("ent", "f", "v"))))
        for d in days:
            if d not in raw or T.broken(raw[d][1]):
                continue
            rows = raw[d][1]
            ret = (rows[-1][1] / rows[0][1] - 1) * 100
            if pup[d] < 0.434:
                print("  %s 그날 %+6.2f%% | 쉼(확률 %.2f)" % (d, ret, pup[d]))
                continue
            tr = ride_ticks(rows, G[d], FE[d], vol5[d], tv[d][0][0], **DEFAULT)
            tot += sum(x["pct"] for x in tr)
            n += len(tr)
            print("  %s 그날 %+6.2f%% | %s" % (d, ret, "신호 없음" if not tr else "%+6.2f%% | " % sum(x["pct"] for x in tr) + " / ".join(
                "%06d %d → %06d %d %+.2f%% (%s)" % (x["buy_t"], x["buy"], x["sell_t"], x["sell"], x["pct"], x["why"]) for x in tr)))
        print("  합 %+.2f%%, 거래 %d번" % (tot, n))
        return
    DLY = naver_daily(a.code)
    W = {d: d >= a.start for d in days}

    def run(scope, **kw):
        p = dict(DEFAULT, **kw)
        return {d: ride_bars(G[d], FE[d], DLY[d][3], vol5[d], **p) for d in scope}

    def line(name, tr):
        w = [sum(x["pct"] for x in tr[d]) for d in tr if W[d] and tr[d]]
        o = [sum(x["pct"] for x in tr[d]) for d in tr if not W[d] and tr[d]]
        allp = [x["pct"] for d in tr for x in tr[d]]
        if not w or not o:
            return
        print("  %-42s | 맞춘 기간 %+6.1f%% (%2d일, 최악 %+5.1f) | 그 앞 %+6.1f%% (%3d일, 최악 %+5.1f) | 거래 %3d번, 한 번 평균 %+.3f%% (t=%+.1f), 이익 %.0f%%" % (
            name, sum(w), len(w), min(w), sum(o), len(o), min(o), len(allp), statistics.mean(allp), _t(allp), sum(x > 0 for x in allp) / len(allp) * 100))

    scopes = [("모든 날", days), ("오를 확률 0.434 이상인 날", [d for d in days if pup[d] >= 0.434])]
    if a.code == "233740":
        scopes += [("고른 날(확률 + 밤사이 간격의 차이)", [d for d in days if pup[d] >= 0.434 and gd[d] >= -0.132]),
                   ("그 밖의 날 중 확률 0.434 이상", [d for d in days if pup[d] >= 0.434 and gd[d] < -0.132]),
                   ("확률 0.434 미만인 날", [d for d in days if pup[d] < 0.434])]
    print("%s, 1분봉 %d일 (%s ~ %s). 기본: RSI %d 위로 + 수급 %.1f + 거래량 %.1f배, 장 끝까지, 손절 하루 폭의 %.1f배" % (
        a.code, len(days), days[0], days[-1], DEFAULT["ent"], DEFAULT["f"], DEFAULT["v"], DEFAULT["stop"]))
    for name, sc in scopes:
        line(name, run(sc))
    print("\n모든 날, 조건을 하나씩 바꾸면")
    for name, kw in (("수급 · 거래량 안 봄(RSI만)", {"f": -1.0, "v": 0.0}), ("거래량만(수급 안 봄)", {"f": -1.0}), ("수급만(거래량 안 봄)", {"v": 0.0}),
                     ("RSI 65", {"ent": 65}), ("RSI 75", {"ent": 75}), ("거래량 2배", {"v": 2.0}), ("거래량 3배", {"v": 3.0}),
                     ("고점에서 밀리면 정리", {"ex": "trail"}), ("RSI 50 아래면 정리", {"ex": "r50"}), ("RSI 50 위로(초입에 사기)", {"ent": 50}), ("RSI 30 위로(눌린 뒤 반등)", {"ent": 30})):
        line(name, run(days, **kw))


if __name__ == "__main__":
    main()
