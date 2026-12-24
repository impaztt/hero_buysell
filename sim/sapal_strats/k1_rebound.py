"""k1(2026-12-22): 사용자의 사는 자리(m_base · h6_user의 1분봉 판)는 그대로 두고, 파는 법을 정답지(과거에 그 자리 뒤에 실제로 어떻게 움직였나)로 정한다.

사기(m_base와 같음): 그 분 저가까지의 저점에서 종가가 up칸 이상 올라온 분(그 뒤 저점은 그 종가로 다시 잡음)에,
  RSI(rsi_n, 와일더, 그날 첫 분부터, 지금 분 포함) ≤ rsi_max 이고 직전 10분(지금 분 뺌) (고 − 저) ÷ 종가 평균 ≥ vola_min %이며
  같은 값(종가 + 1칸)에 들고 있는 묶음이 없으면 한 묶음(size). 9:01 ~ t1분(9:00부터 센 분, 기본 370 = 15:10)에만 산다.
팔기:
  exit = "fixed": 산 값 × (1 + g_pct%)를 칸으로 반올림한 값에 지정가, K분(분 번호) 뒤 시장가, 손절 stop_pct%(0이면 없음, 종가 기준 시장가).
  exit = "table": 그 종목의 그날 앞의 날들(시험대가 주는 ctx.past)에서 같은 사는 자리를 다시 찾고, 나가기 후보(g · K · s)마다
         실제로 어떻게 끝났을지(시험대와 같은 체결)를 모아 묶음 하나 평균이 가장 큰 후보를 그날 쓴다.
         앞의 날들의 사는 자리가 min_n개 미만이면 그날은 안 산다. 정답지는 날마다 새로(오늘 뒤의 자료는 쓰지 않음).
day_p > 0이면 그날 오를 가능성(collect/data/pup_<122630 | 233740>.json의 pup2, 9시 시가 뒤에 정해짐)이 이 값 이상인 날만 산다(시험용).
"""
import json
import os

_PUP = {}


def _pup2(code, d):
    k = "122630" if code == "122630" else "233740"
    if k not in _PUP:
        f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "collect", "data", "pup_%s.json" % k)
        _PUP[k] = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
    return (_PUP[k].get(d) or {}).get("pup2")
PARAMS = {"up": 3, "rsi_n": 14, "rsi_max": 30.0, "vola_min": 0.6, "t1": 370, "size": 1.0,
          "exit": "fixed", "g_pct": 1.2, "K": 20, "stop_pct": 0.0,
          "cand_g": [0.1, 0.2, 0.3, 0.5, 0.8, 1.2], "cand_K": [5, 10, 20], "cand_s": [0.0, 0.5, 1.0, 2.0], "min_n": 30, "past_n": 999,
          "day_p": 0.0}

FEE = 0.00015
_CACHE = {}          # (code, day, 사기 매개변수) → 그날 사는 자리마다 후보별 손익 목록


def _tick(p):
    return 5 if p >= 2000 else 1


def entries(bars, p):
    """그날 1분봉으로 사는 분 목록(분 번호, 산 값). m_base와 같은 순서 · 같은 값(같은 값 들고 있음은 따로)."""
    t = _tick(bars[0][1])
    low, ag, al, prev, rg = None, None, None, None, []
    n = p["rsi_n"]
    out = []
    for m, (hm, o, h, l, c, v) in enumerate(bars):
        if prev is not None:
            ch = c - prev
            if ag is None:
                x, y = max(ch, 0), max(-ch, 0)
            else:
                x, y = (ag * (n - 1) + max(ch, 0)) / n, (al * (n - 1) + max(-ch, 0)) / n
            rsi = 100.0 if y == 0 else 100 - 100 / (1 + x / y)
        else:
            rsi = 50.0
        vola = sum(rg[-10:]) / len(rg[-10:]) if rg else 0.0
        low = l if low is None else min(low, l)
        tod = (int(hm[:2]) - 9) * 60 + int(hm[2:])
        if c - low >= p["up"] * t and m >= 1:
            if rsi <= p["rsi_max"] and vola >= p["vola_min"] and tod <= p["t1"]:
                out.append((m, c + t))
            low = c
        if prev is not None:
            ch = c - prev
            if ag is None:
                ag, al = max(ch, 0), max(-ch, 0)
            else:
                ag, al = (ag * (n - 1) + max(ch, 0)) / n, (al * (n - 1) + max(-ch, 0)) / n
        prev = c
        rg.append((h - l) / c * 100)
    return out


def target(b, g_pct, t):
    return b + max(1, round(b * g_pct / 100 / t)) * t


def outcome(bars, m0, b, g_pct, K, s_pct):
    """m0분에 b에 산 묶음 하나의 손익(묶음 대비 비율). 시험대 순서: 지정가 확인 → 손절 · 시간 시장가 → 장 끝."""
    t = _tick(bars[0][1])
    p = target(b, g_pct, t)
    last = len(bars) - 1
    for m in range(m0 + 1, len(bars)):
        h, c = bars[m][2], bars[m][4]
        if h >= p + t:
            s = p
            break
        if (s_pct and c <= b * (1 - s_pct / 100)) or m - m0 >= K:
            s = c - t
            break
    else:
        s = bars[last][4] - t
    return (s - b - (b + s) * FEE) / b


def day_table(code, d, bars, p):
    key = (code, d, p["up"], p["rsi_n"], p["rsi_max"], p["vola_min"], p["t1"])
    if key not in _CACHE:
        cands = [(g, k, s) for g in p["cand_g"] for k in p["cand_K"] for s in p["cand_s"]]
        _CACHE[key] = [[outcome(bars, m0, b, g, k, s) for (g, k, s) in cands] for (m0, b) in entries(bars, p)]
    return _CACHE[key]


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.low, self.ag, self.al, self.prev, self.rg = None, None, None, None, []
        self.ex = None
        self.code, self.d = day.code, day.d
        pp = _pup2(day.code, day.d) if self.p["day_p"] > 0 else None
        self.gate_off = self.p["day_p"] > 0 and (pp is None or pp < self.p["day_p"])

    def choose(self, ctx):
        p = self.p
        cands = [(g, k, s) for g in p["cand_g"] for k in p["cand_K"] for s in p["cand_s"]]
        tot = [0.0] * len(cands)
        n = 0
        for d, bars in ctx.past(p["past_n"]):
            for row in day_table(self.code, d, bars, p):
                n += 1
                for i, r in enumerate(row):
                    tot[i] += r
        if n < p["min_n"]:
            return "off"
        i = max(range(len(cands)), key=lambda j: tot[j])
        return cands[i]

    def on_bar(self, ctx):
        p = self.p
        m, (hm, o, h, l, c, v) = ctx.m, ctx.bar
        t = ctx.day.tick
        if self.ex is None:
            self.ex = (p["g_pct"], p["K"], p["stop_pct"]) if p["exit"] == "fixed" else self.choose(ctx)
            if self.gate_off:
                self.ex = "off"
        if self.ex != "off":
            g, K, s = self.ex
            for L in ctx.lots():
                if (s and c <= L["buy"] * (1 - s / 100)) or m - L["m"] >= K:
                    ctx.sell(L["id"])
        n = p["rsi_n"]
        if self.prev is not None:
            ch = c - self.prev
            if self.ag is None:
                x, y = max(ch, 0), max(-ch, 0)
            else:
                x, y = (self.ag * (n - 1) + max(ch, 0)) / n, (self.al * (n - 1) + max(-ch, 0)) / n
            rsi = 100.0 if y == 0 else 100 - 100 / (1 + x / y)
        else:
            rsi = 50.0
        vola = sum(self.rg[-10:]) / len(self.rg[-10:]) if self.rg else 0.0
        self.low = l if self.low is None else min(self.low, l)
        tod = (int(hm[:2]) - 9) * 60 + int(hm[2:])
        if c - self.low >= p["up"] * t and m >= 1:
            if self.ex != "off" and rsi <= p["rsi_max"] and vola >= p["vola_min"] and tod <= p["t1"]:
                held = {L["buy"] for L in ctx.lots()}
                if (c + t) not in held:
                    lid = ctx.buy(p["size"])
                    if lid is not None:
                        ctx.limit_sell(lid, target(c + t, self.ex[0], t))
            self.low = c
        if self.prev is not None:
            ch = c - self.prev
            if self.ag is None:
                self.ag, self.al = max(ch, 0), max(-ch, 0)
            else:
                self.ag, self.al = (self.ag * (n - 1) + max(ch, 0)) / n, (self.al * (n - 1) + max(-ch, 0)) / n
        self.prev = c
        self.rg.append((h - l) / c * 100)


def make(p):
    return S(dict(PARAMS, **p))
