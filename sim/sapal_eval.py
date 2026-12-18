#!/usr/bin/env python3
"""사팔사팔 전략 시험대(§4-45). 모든 전략을 같은 자료 · 같은 체결 가정 · 같은 수수료 · 같은 채점으로 잰다.

  python -m sim.sapal_eval sim/sapal_strats/base.py                  찾는 날(앞 60%)로 채점
  python -m sim.sapal_eval sim/sapal_strats/base.py --split test     채점 날(뒤 40%) — 전략을 다 고른 뒤에만 쓴다
  python -m sim.sapal_eval sim/sapal_strats/base.py --params '{"up": 3}' --codes 233740,122630
  python -m sim.sapal_eval sim/sapal_strats/f4_brk2.py --after 20261218        이 날짜 뒤의 날만(전략을 고른 뒤 새로 쌓인 날로 지켜보기, §4-45)

자료: 국내 레버리지 · 인버스의 키움 실제 틱(종목마다 지난 약 20거래일). 종목마다 날을 날짜순으로 앞 60%(train) · 뒤 40%(test)로 나눈다.
전략 파일: make(params) → 전략 객체, PARAMS(기본값 dict). 전략 객체는
    start(day)      하루가 시작될 때(day.d 날짜, day.tick 한 칸의 원, day.code)
    on(ctx)         체결마다(값이 바뀐 체결, sim.signal_sim.prepare). ctx로 지금까지의 값을 읽고 주문을 낸다.
  ctx.i ctx.t(초) ctx.p(칸) ctx.won(원)  ctx.hist(n)(지난 n개 값, 칸)  ctx.feats()(sim.sapal.Feats.at — 그 순간에 알 수 있는 지표)
  ctx.lots(들고 있는 묶음 목록: id, buy(칸), t, limit)  ctx.orders(걸어 둔 지정가 매수)  ctx.day(날의 정보)  ctx.state(전략이 마음대로 쓰는 dict)
  ctx.buy()                     시장가로 한 묶음 산다 → 묶음 id(못 사면 None)
  ctx.limit_buy(price)          지정가 매수를 건다(price 칸) → 주문 id
  ctx.cancel_buy(oid)           걸어 둔 지정가 매수를 거둔다
  ctx.limit_sell(lid, price)    묶음에 지정가 매도를 건다(다시 걸면 바꾼다, None이면 거둔다)
  ctx.sell(lid)                 시장가로 판다       ctx.sell_all()
체결 가정(보수적, signal_sim과 같다)
  시장가 매수: 그 체결 뒤 1초 동안의 가장 높은 값(적어도 지금 값 + 1칸). 시장가 매도: 그 뒤 1초 동안의 가장 낮은 값(많아야 지금 값 − 1칸).
  지정가(매수 · 매도)는 건 뒤 2초부터 살아 있고, 매도는 주문가보다 높은 체결, 매수는 주문가보다 낮은 체결이 찍혀야 그 값에 체결된다.
  장 끝에 남은 묶음은 마지막 값 − 1칸에 판다. 한 묶음 = 1주, 손익은 '최대 묶음 수 × 그날 첫 값' 대비 %(signal_sim과 같다).
  수수료는 사고팔 때 각 0.015%. 묶음은 MAX_LOTS(기본 100)까지. 같은 체결에서 산 것은 그 체결에서 팔 수 없다.
미래를 보지 않는다: ctx로는 지금(i)까지의 값만 읽는다. 하루의 끝 값 · 그날 고저 같은 것을 미리 읽지 않는다.
"""
import argparse
import importlib.util
import json
import statistics as stt

from sim import sapal as SP
from sim import ticks as T
from sim import signal_sim as SS

CODES = ["122630", "233740", "233160", "114800", "251340", "252670"]
TRAIN_FRAC = 0.6
FEE = SP.KR_FEE


class Day:
    def __init__(self, code, d, rows, mins):
        self.code, self.d, self.tick = code, d, SP.kr_tick(rows[0][1])
        self.secs, self.lv, self.hi, self.lo, _ = SS.prepare(rows, self.tick)
        self.mins = mins
        self._F = None

    @property
    def F(self):
        if self._F is None:
            self._F = SP.Feats((self.secs, self.lv, self.hi, self.lo, 0), self.mins)
        return self._F


def load(codes=None, split="train", after=None):
    """{종목: [Day]} — split은 train(앞 60%) · test(뒤 40%) · all. after(YYYYMMDD)를 주면 그 날짜 뒤의 날만(split은 무시)."""
    out = {}
    for c in codes or CODES:
        raw = [(d, rows) for d, (_, rows) in T.load_days(SP.DATA, c).items() if rows and not T.broken(rows)]
        if len(raw) < 5:
            continue
        mins = SP.kr_minutes(c)
        k = round(len(raw) * TRAIN_FRAC)
        sel = [x for x in raw if x[0] > after] if after else raw[:k] if split == "train" else raw[k:] if split == "test" else raw
        if not sel:
            continue
        out[c] = [Day(c, d, rows, mins[d]) for d, rows in sel]
    return out


class Ctx:
    def __init__(self, day, max_lots, cons):
        self.day, self.max_lots, self.cons = day, max_lots, cons
        self.i = 0
        self._lots = {}            # id → [산 칸, 산 초, 지정가 or None, 지정가가 살아나는 초, 산 체결 번호]
        self._orders = {}          # id → [가격, 살아나는 초]
        self._nid = 0
        self.state = {}
        self.pnl = 0.0
        self.trades = []           # (산 초, 산 칸, 판 초, 판 칸, 까닭)
        self._fc = {}

    # 읽기
    @property
    def t(self):
        return self.day.secs[self.i]

    @property
    def p(self):
        return self.day.lv[self.i]

    @property
    def won(self):
        return self.day.lv[self.i] * self.day.tick

    def hist(self, n):
        a = max(0, self.i - n + 1)
        return self.day.lv[a:self.i + 1]

    def feats(self):
        if self.i not in self._fc:
            self._fc[self.i] = self.day.F.at(self.i)
        return self._fc[self.i]

    def lots(self):
        return [{"id": k, "buy": v[0], "t": v[1], "limit": v[2]} for k, v in self._lots.items()]

    def orders(self):
        return [{"id": k, "price": v[0]} for k, v in self._orders.items()]

    # 주문
    def _open(self, b, t):
        self._nid += 1
        self._lots[self._nid] = [b, t, None, 0, self.i]
        self.pnl -= b * FEE
        return self._nid

    def buy(self):
        if len(self._lots) >= self.max_lots:
            return None
        b = max(self.p + 1, self.day.hi[self.i]) if self.cons else self.p
        return self._open(b, self.t)

    def limit_buy(self, price):
        self._nid += 1
        self._orders[self._nid] = [int(price), self.t + (2 if self.cons else 0)]
        return self._nid

    def cancel_buy(self, oid):
        self._orders.pop(oid, None)

    def limit_sell(self, lid, price):
        if lid in self._lots:
            L = self._lots[lid]
            L[2] = None if price is None else int(price)
            L[3] = self.t + (2 if self.cons else 0)

    def _close(self, lid, s, why):
        b, tb = self._lots.pop(lid)[:2]
        self.pnl += (s - b) - s * FEE
        self.trades.append((tb, b, self.t, s, why))

    def sell(self, lid):
        if lid in self._lots and self._lots[lid][4] != self.i:
            s = min(self.p - 1, self.day.lo[self.i]) if self.cons else self.p
            self._close(lid, s, "market")

    def sell_all(self):
        for lid in list(self._lots):
            self.sell(lid)


def run_day(strategy, day, max_lots=100, cons=True):
    """하루를 돌린다 → (손익 %, 사고판 기록)"""
    C = Ctx(day, max_lots, cons)
    th = 1 if cons else 0
    strategy.start(day)
    lv, secs = day.lv, day.secs
    for i in range(len(lv)):
        C.i = i
        p, t = lv[i], secs[i]
        if i:
            if C._lots:                                   # 걸어 둔 지정가 매도
                for lid, L in list(C._lots.items()):
                    if L[2] is not None and L[3] <= t and p - th >= L[2] and L[4] != i:
                        C._close(lid, L[2], "limit")
            if C._orders:                                 # 걸어 둔 지정가 매수
                for oid, (pr, at) in list(C._orders.items()):
                    if at <= t and p + th <= pr and len(C._lots) < max_lots:
                        del C._orders[oid]
                        C._open(pr, t)
        strategy.on(C)
    last = lv[-1]
    C.i = len(lv) - 1
    for lid in list(C._lots):
        C._close(lid, last - 1, "eod")
    return C.pnl / (max_lots * lv[0]) * 100, C.trades


def evaluate(strategy_factory, data, max_lots=100, cons=True):
    """{종목: {"days": [(날짜, 손익 %, 사고판 횟수)], "sum", ...}}와 종목 평균"""
    out = {}
    for c, days in data.items():
        rows = []
        for D in days:
            pct, tr = run_day(strategy_factory(), D, max_lots, cons)
            wins = sum(1 for x in tr if x[3] > x[1])
            rows.append((D.d, pct, len(tr), wins))
        v = [r[1] for r in rows]
        n = sum(r[2] for r in rows)
        out[c] = {"days": rows, "sum": sum(v), "win_days": sum(x > 0 for x in v), "n_days": len(v), "worst": min(v), "trades_per_day": n / len(v),
                  "win_rate": sum(r[3] for r in rows) / n * 100 if n else 0}
    out["_mean"] = stt.mean(o["sum"] for k, o in out.items() if not k.startswith("_")) if out else 0
    return out


def load_strategy(path):
    spec = importlib.util.spec_from_file_location("strat", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    ap = argparse.ArgumentParser(description="사팔사팔 전략 시험대")
    ap.add_argument("strategy")
    ap.add_argument("--split", default="train", choices=["train", "test", "all"])
    ap.add_argument("--params", default="{}")
    ap.add_argument("--codes", default="")
    ap.add_argument("--lots", type=int, default=100)
    ap.add_argument("--touch", action="store_true", help="낙관적 체결(비교용)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--after", default="", help="이 날짜(YYYYMMDD) 뒤의 날만 잰다")
    a = ap.parse_args()
    m = load_strategy(a.strategy)
    prm = dict(getattr(m, "PARAMS", {}), **json.loads(a.params))
    data = load(a.codes.split(",") if a.codes else None, a.split, a.after or None)
    if not data:
        print("잴 날이 없습니다(%s 뒤의 틱이 아직 없음)." % a.after if a.after else "잴 날이 없습니다.")
        return
    res = evaluate(lambda: m.make(prm), data, a.lots, not a.touch)
    if a.json:
        print(json.dumps({k: ({kk: vv for kk, vv in v.items() if kk != "days"} if isinstance(v, dict) else v) for k, v in res.items()}, ensure_ascii=False))
        return
    print("%s · %s · 매개변수 %s · 최대 %d묶음 · %s" % (a.strategy, ("%s 뒤의 새 날" % a.after) if a.after else {"train": "찾는 날(앞 60%)", "test": "채점 날(뒤 40%)", "all": "모든 날"}[a.split], json.dumps(prm, ensure_ascii=False), a.lots, "낙관적" if a.touch else "보수적"))
    for c, o in res.items():
        if c.startswith("_"):
            continue
        print("   %-26s %2d일 | 합 %+8.3f%% · 이익 난 날 %2d · 가장 나쁜 날 %+7.3f%% · 하루 %6.0f번 · 이긴 비율 %5.1f%%" % (SP.KR[c][0], o["n_days"], o["sum"], o["win_days"], o["worst"], o["trades_per_day"], o["win_rate"]))
    print("   종목 평균 합 %+.3f%%" % res["_mean"])


if __name__ == "__main__":
    main()
