#!/usr/bin/env python3
"""1분봉 사팔사팔 시험대(§4-52). 틱은 종목마다 약 22일뿐이라, 키움 1분봉(2025-12-01 ~, 약 260일)으로 길게 잰다.

  python -m sim.sapal_min <전략.py> [--params '{...}'] [--codes 233740] [--from 20251201] [--to 20260630]

자료: collect/data/kiwoom_min_<종목>.csv(tm = YYYYMMDDHHMMSS, o h l c v). 종목은 레버리지 셋만: 122630 · 233740 · 233160.
잠금: 환경 변수 SAPAL_MIN_LOCK=YYYYMMDD가 있으면 그 날짜 뒤는 읽지 않는다(찾는 사람용).

전략 파일: PARAMS(기본값), make(params) → 객체. 객체는
  start(day)   하루 시작(day.code, day.d, day.tick 한 칸 원, day.bars = [(hhmm, o, h, l, c, v)] — 오늘 것은 ctx로만 읽는다)
  on_bar(ctx)  1분봉이 끝날 때마다(그 분의 o h l c v까지 안다). 여기서 주문을 낸다.
ctx: ctx.m(분 번호), ctx.bar(지금 분), ctx.closes(n)(지금 분까지 n개 종가), ctx.bars_so_far(지금 분까지 전부),
     ctx.lots()(들고 있는 묶음: id, buy, m, size, limit), ctx.state(dict), ctx.day, ctx.past(n)(앞의 n거래일 1분봉 [(날, bars)], 오늘 앞만)
     ctx.buy(size=1)          지금 분 종가 + 1칸에 산다(판단 뒤 바로 시장가, 보수적) → 묶음 id
     ctx.limit_sell(lid, p)   p원에 지정가 매도(다음 분부터, 그 분 고가가 p + 1칸 이상이면 p에 팔린 것으로 본다)
     ctx.sell(lid)            지금 분 종가 − 1칸에 판다(시장가)
  장 끝에 남은 묶음은 마지막 분 종가 − 1칸에 판다. 수수료 각 0.015%.
  묶음 하나 = 계좌의 1 / MAX_LOTS(기본 100묶음 = 1%) × size. 들고 있는 묶음의 size 합은 MAX_LOTS를 넘지 못한다.
하루 손익 = 묶음마다 (판 값 − 산 값 − 수수료) ÷ 산 값 × 묶음 비중의 합(계좌 대비 %, 복리 아님).
그날 판단에 쓸 수 있는 밖의 값: collect/data/pup_233740.json · pup_122630.json(그날 시가 뒤에 정해짐 → ctx.m ≥ 1부터), 앞날까지의 일봉.
틱 시험대(sim/sapal_eval.py)보다 낙관 · 비관으로 어긋날 수 있다(분 안의 순서를 모름). 마지막 판정은 틱으로도 한다.
"""
import argparse
import csv
import importlib.util
import json
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "collect", "data")
CODES = ["122630", "233740", "233160"]
FEE = 0.00015
MAX_LOTS = 100
_CACHE = {}


def tick(p):
    return 5 if p >= 2000 else 1


def load_code(code):
    if code not in _CACHE:
        D = {}
        with open(os.path.join(DATA, "kiwoom_min_%s.csv" % code), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                D.setdefault(r["tm"][:8], []).append((r["tm"][8:12], float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])))
        _CACHE[code] = {d: b for d, b in D.items() if len(b) > 300}
    return _CACHE[code]


class Day:
    def __init__(self, code, d, bars):
        self.code, self.d, self.bars, self.tick = code, d, bars, tick(bars[0][1])


class Ctx:
    def __init__(self, day, alldays):
        self.day, self.m, self.state = day, 0, {}
        self._lots, self._nid, self.pnl, self.trades, self._used = {}, 0, 0.0, [], 0.0
        self._all = alldays

    @property
    def bar(self):
        return self.day.bars[self.m]

    def bars_so_far(self):
        return self.day.bars[:self.m + 1]

    def closes(self, n):
        a = max(0, self.m + 1 - n)
        return [b[4] for b in self.day.bars[a:self.m + 1]]

    def past(self, n):
        ds = [d for d in self._all if d < self.day.d]
        return [(d, self._all[d]) for d in ds[-n:]]

    def lots(self):
        return [{"id": k, "buy": v[0], "m": v[1], "size": v[2], "limit": v[3]} for k, v in self._lots.items()]

    def buy(self, size=1.0):
        if size <= 0 or self._used + size > MAX_LOTS + 1e-9:
            return None
        b = self.bar[4] + self.day.tick
        self._nid += 1
        self._lots[self._nid] = [b, self.m, size, None]
        self._used += size
        return self._nid

    def limit_sell(self, lid, p):
        if lid in self._lots:
            self._lots[lid][3] = p

    def _close(self, lid, s, why):
        b, m0, size, _ = self._lots.pop(lid)
        self._used -= size
        r = (s - b - (b + s) * FEE) / b * size / MAX_LOTS * 100
        self.pnl += r
        self.trades.append((m0, b, self.m, s, size, why, r))

    def sell(self, lid):
        if lid in self._lots and self._lots[lid][1] < self.m:
            self._close(lid, self.bar[4] - self.day.tick, "market")


def run_day(strat, day, alldays):
    C = Ctx(day, alldays)
    strat.start(day)
    t = day.tick
    for m in range(len(day.bars)):
        C.m = m
        h = day.bars[m][2]
        for lid, v in list(C._lots.items()):        # 앞 분에 건 지정가 매도
            if v[3] is not None and v[1] < m and h >= v[3] + t:
                C._close(lid, v[3], "limit")
        strat.on_bar(C)
    last = day.bars[-1][4]
    C.m = len(day.bars) - 1
    for lid in list(C._lots):
        C._close(lid, last - t, "eod")
    return C.pnl, C.trades


def evaluate(make, codes=None, a="20251201", b="99999999"):
    lock = os.environ.get("SAPAL_MIN_LOCK")
    if lock:
        b = min(b, lock)
    out = {}
    for c in codes or CODES:
        D = load_code(c)
        rows = []
        for d in sorted(D):
            if a <= d <= b:
                pnl, tr = run_day(make(), Day(c, d, D[d]), D)
                rows.append((d, pnl, tr))
        out[c] = rows
    return out


def profile(rows, ns=(0.3, 0.5, 1.0)):
    v = [r[1] for r in rows]
    tr = [t for r in rows for t in r[2]]
    s = {"days": len(v), "sum": sum(v), "mean": st.mean(v) if v else 0, "worst": min(v) if v else 0, "neg": sum(x < -1e-9 for x in v),
         "zero": sum(1 for r in rows if not r[2]), "trades": len(tr), "win": sum(t[6] > 0 for t in tr) / len(tr) * 100 if tr else 0,
         "per_trade": sum(t[6] for t in tr) / len(tr) if tr else 0,                       # 계좌 대비 %
         "per_lot": st.mean(t[6] * MAX_LOTS / t[4] for t in tr) if tr else 0}           # 묶음 하나의 손익 %(묶음 크기 대비)
    for n in ns:
        s["ge%.1f" % n] = sum(x >= n for x in v)
    return s


def load_strategy(path):
    spec = importlib.util.spec_from_file_location("strat", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("strategy")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--codes", default="")
    ap.add_argument("--from", dest="a", default="20251201")
    ap.add_argument("--to", dest="b", default="99999999")
    a = ap.parse_args()
    m = load_strategy(a.strategy)
    prm = dict(getattr(m, "PARAMS", {}), **json.loads(a.params))
    res = evaluate(lambda: m.make(prm), a.codes.split(",") if a.codes else None, a.a, a.b)
    print("%s · %s · %s ~ %s%s" % (a.strategy, json.dumps(prm, ensure_ascii=False), a.a, a.b, " · 잠금 " + os.environ["SAPAL_MIN_LOCK"] if os.environ.get("SAPAL_MIN_LOCK") else ""))
    for c, rows in res.items():
        p = profile(rows)
        print("  %s %3d일 합 %+7.2f%% · 하루 %+.3f%% · 최악 %+.2f%% · 마이너스 %d · 안 함 %d · +0.3↑ %d · +0.5↑ %d · +1.0↑ %d · 매매 %d 이김 %.1f%% 묶음 하나 %+.3f%%" % (
            c, p["days"], p["sum"], p["mean"], p["worst"], p["neg"], p["zero"], p["ge0.3"], p["ge0.5"], p["ge1.0"], p["trades"], p["win"], p["per_lot"]))


if __name__ == "__main__":
    main()
