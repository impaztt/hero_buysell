#!/usr/bin/env python3
"""사팔사팔: 물린 묶음을 '살 때' 알아챌 수 있는가(§4-43). 꼭대기 근처를 의심할 만한 값(보조지표)을 찾는다.

  python -m sim.sapal_top                  국내 레버리지 · 인버스(실제 틱), 처음 규칙(신호 3칸 · 익절 5칸 · 100묶음 · 보수적)
  python -m sim.sapal_top --code 233740

1) 처음 규칙으로 모든 묶음을 익절됨 / 물림(손절 · 장 끝 정리)으로 나눈다.
2) 산 순간에 알 수 있는 값만 센다(그 뒤의 체결은 쓰지 않는다).
     rsi5 · rsi14   1분봉 RSI(끝난 분의 종가 + 지금 값, 와일더 평균)
     hi_gap         그날 지금까지의 고점에서 몇 % 아래인가(0 = 새 고점)
     rng_pos        그날 지금까지의 범위(저점 0 ~ 고점 1)의 어디쯤인가
     from_open      시가 대비 %       vwap   그날 지금까지의 평균가(VWAP) 대비 %
     ret1 · ret5 · ret15 · ret30   직전 1 · 5 · 15 · 30분 등락 %
     vol1 · vol5    직전 1분 · 5분 거래량 ÷ 그 앞 20분 · 30분 평균(급증)
     flow           직전 60초 체결의 쏠림(값이 오른 체결 − 내린 체결의 거래량 ÷ 전체, 틱 규칙)
     inv            이미 들고 있는 묶음 수        vola   직전 10분 평균 1분 폭 %        tod   장 시작 뒤 몇 분
3) 값마다 물린 묶음을 가르는 힘(AUC: 0.5 = 동전, 1 = 완벽)을 날마다 따로 잰다.
4) "이 값이면 사지 않는다"를 계산기에 넣어(run_skip) 손익을 다시 센다. 기준은 앞쪽 날들로 고르고 뒤쪽 날들로 채점한다(그 반대도).
"""
import argparse
import bisect
import math
import statistics as stt

from sim import sapal as SP
from sim import signal_sim as SS
from sim import ticks as T

FEATS = ["rsi5", "rsi14", "hi_gap", "rng_pos", "from_open", "vwap", "ret1", "ret5", "ret15", "ret30", "vol1", "vol5", "flow", "inv", "vola", "tod"]


def run_skip(day, up, g, nl=100, stop=0, fill="through", fee=SP.KR_FEE, skip=None, log=None):
    """signal_sim.run 하루(장 끝 정리)와 같고, 매수 신호가 났을 때 skip(i, t, p, 들고 있는 묶음 수)이 참이면 사지 않는다(기준 저점은 똑같이 옮긴다).
    → (손익 %(묶음 수 × 첫 값 대비), 매수, 익절, 손절, 장 끝 정리)"""
    secs, lv, hi, lo, _ = day
    cons = fill == "through"
    th = 1 if cons else 0
    lots, born = {}, {}
    pnl = 0.0
    buys = wins = stops = 0
    min_b = max_b = 0
    low = lv[0]
    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        if lots:
            if p - th >= min_b + g:
                for b in [b for b, a in lots.items() if b + g <= p - th and a <= t]:
                    del lots[b]
                    pnl += g - (b + g) * fee
                    wins += 1
                    if log is not None:
                        log.append(born[b] + (b, t, b + g, "win"))
                min_b, max_b = (min(lots), max(lots)) if lots else (0, 0)
            if stop and lots and max_b - p >= stop:
                for b in [b for b, a in lots.items() if b - p >= stop and a <= t]:
                    s = min(p - 1, lo[i]) if cons else p
                    del lots[b]
                    pnl += (s - b) - s * fee
                    stops += 1
                    if log is not None:
                        log.append(born[b] + (b, t, s, "stop"))
                min_b, max_b = (min(lots), max(lots)) if lots else (0, 0)
        if p - low >= up:
            b = max(p + 1, hi[i]) if cons else p
            if b not in lots and len(lots) < nl and not (skip and skip(i, t, p, len(lots))):
                born[b] = (t, len(lots))                 # 산 시각, 그때 이미 들고 있던 묶음 수
                lots[b] = t + 2 if cons else t
                pnl -= b * fee
                buys += 1
                min_b, max_b = min(lots), max(lots)
            low = p
        elif p < low:
            low = p
    last = lv[-1]
    pnl += sum((last - 1 - b) - (last - 1) * fee for b in lots)
    if log is not None:
        log.extend(born[b] + (b, secs[-1], last - 1, "eod") for b in lots)
    return pnl / (nl * lv[0]) * 100, buys, wins, stops, len(lots)


class Day:
    """하루의 체결(원래 값 · 수량)과 prepare 결과, 그리고 '그 시각까지'의 값을 빨리 찾는 표."""

    def __init__(self, d, rows, tick):
        self.d, self.tick = d, tick
        self.prep = SS.prepare(rows, tick)
        self.t = [r[0] // 10000 * 3600 + r[0] // 100 % 100 * 60 + r[0] % 100 for r in rows]
        self.p = [r[1] for r in rows]
        q = [r[2] for r in rows]
        self.t0 = self.t[0] - self.t[0] % 60
        n_min = (self.t[-1] - self.t0) // 60 + 1
        cl, vol, rg = [None] * n_min, [0] * n_min, [None] * n_min
        hi_m, lo_m = [None] * n_min, [None] * n_min
        self.cmax, self.cmin, self.cpv, self.cv, self.cflow = [], [], [], [], []
        mx, mn, pv, vv, fl, prev = -1, 10 ** 12, 0.0, 0.0, 0.0, self.p[0]
        for tt, pp, qq in zip(self.t, self.p, q):
            m = (tt - self.t0) // 60
            cl[m] = pp
            vol[m] += qq
            hi_m[m] = pp if hi_m[m] is None else max(hi_m[m], pp)
            lo_m[m] = pp if lo_m[m] is None else min(lo_m[m], pp)
            mx, mn = max(mx, pp), min(mn, pp)
            pv += pp * qq
            vv += qq
            fl += qq if pp > prev else -qq if pp < prev else 0
            prev = pp
            self.cmax.append(mx)
            self.cmin.append(mn)
            self.cpv.append(pv)
            self.cv.append(vv)
            self.cflow.append(fl)
        for m in range(n_min):
            if cl[m] is None:
                cl[m] = cl[m - 1] if m else self.p[0]
                hi_m[m] = lo_m[m] = cl[m]
            rg[m] = (hi_m[m] - lo_m[m]) / cl[m] * 100
        self.cl, self.vol, self.rg = cl, vol, rg
        self.ag, self.al = {}, {}
        for n in (5, 14):                           # 와일더 평균(끝난 분까지)
            ag, al, a, b = [], [], 0.0, 0.0
            for m in range(n_min):
                ch = cl[m] - cl[m - 1] if m else 0.0
                gn, ls = max(ch, 0), max(-ch, 0)
                if m < n:
                    a, b = a + gn / n, b + ls / n
                else:
                    a, b = (a * (n - 1) + gn) / n, (b * (n - 1) + ls) / n
                ag.append(a)
                al.append(b)
            self.ag[n], self.al[n] = ag, al

    def feats(self, t, p, inv):
        """시각 t(초)에 값 p(원)로 살 때 알 수 있는 값들. inv = 이미 들고 있는 묶음 수."""
        k = bisect.bisect_right(self.t, t) - 1
        m = (t - self.t0) // 60
        f = {}
        for n in (5, 14):
            if m >= 1:
                ch = p - self.cl[m - 1]
                a = (self.ag[n][m - 1] * (n - 1) + max(ch, 0)) / n
                b = (self.al[n][m - 1] * (n - 1) + max(-ch, 0)) / n
                f["rsi%d" % n] = 100.0 if b == 0 else 100 - 100 / (1 + a / b)
            else:
                f["rsi%d" % n] = 50.0
        mx, mn = self.cmax[k], self.cmin[k]
        f["hi_gap"] = (mx - p) / p * 100
        f["rng_pos"] = (p - mn) / (mx - mn) if mx > mn else 0.5
        f["from_open"] = (p / self.p[0] - 1) * 100
        f["vwap"] = (p / (self.cpv[k] / self.cv[k]) - 1) * 100 if self.cv[k] else 0.0
        for n in (1, 5, 15, 30):
            f["ret%d" % n] = (p / self.cl[m - n] - 1) * 100 if m - n >= 0 else 0.0
        v1 = self.vol[m - 1] if m >= 1 else 0
        base = stt.mean(self.vol[max(0, m - 21):m - 1]) if m >= 3 else 0
        f["vol1"] = v1 / base if base else 1.0
        v5 = sum(self.vol[max(0, m - 5):m])
        b30 = stt.mean(self.vol[max(0, m - 35):m - 5]) * 5 if m >= 10 else 0
        f["vol5"] = v5 / b30 if b30 else 1.0
        j = bisect.bisect_right(self.t, t - 60) - 1
        dv = self.cv[k] - (self.cv[j] if j >= 0 else 0)
        f["flow"] = (self.cflow[k] - (self.cflow[j] if j >= 0 else 0)) / dv if dv else 0.0
        f["inv"] = inv
        f["vola"] = stt.mean(self.rg[max(0, m - 10):m]) if m >= 1 else self.rg[0]
        f["tod"] = (t - self.t0) / 60
        return f


def days_of(code):
    out = []
    for d, (_, rows) in T.load_days(SP.DATA, code).items():
        if rows and not T.broken(rows):
            out.append(Day(d, rows, SP.kr_tick(rows[0][1])))
    return out


def auc(pos, neg):
    """pos(물린 것)의 값이 neg(익절된 것)보다 클 확률(같으면 반)."""
    if not pos or not neg:
        return float("nan")
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    rank, i, rs = 0.0, 0, 0.0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        r = (i + j + 1) / 2
        rs += r * sum(1 for k in range(i, j) if allv[k][1])
        i = j
    return (rs - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def lots_with_feats(days, up=3, g=5, nl=100, fill="through", fee=SP.KR_FEE):
    """→ [(날짜, 물렸나, 손익(산 값 대비 %), 값들)]"""
    out = []
    for D in days:
        log = []
        run_skip(D.prep, up, g, nl, 0, fill, fee, None, log)
        for a, inv, b, c, s, why in log:
            r = ((s - b) - s * fee - b * fee) / b * 100
            out.append((D.d, why != "win", r, D.feats(a, b * D.tick, inv)))
    return out


def main():
    ap = argparse.ArgumentParser(description="사팔사팔: 물린 묶음을 살 때 알아챌 수 있는가")
    ap.add_argument("--code", default="")
    ap.add_argument("--up", type=int, default=3)
    ap.add_argument("--g", type=int, default=5)
    ap.add_argument("--lots", type=int, default=100)
    a = ap.parse_args()
    codes = [a.code] if a.code else ["122630", "233740", "233160", "251340", "114800", "252670"]
    for code in codes:
        days = days_of(code)
        if len(days) < 6:
            continue
        L = lots_with_feats(days, a.up, a.g, a.lots)
        n_st = sum(1 for x in L if x[1])
        print("\n%s — %d거래일, 묶음 %s개, 물린 것 %d개(%.2f%%), 신호 %d칸 · 익절 %d칸 · %d묶음 · 보수적" % (SP.KR[code][0], len(days), format(len(L), ","), n_st, n_st / len(L) * 100, a.up, a.g, a.lots))
        print("   값        | 물린 것이 더 크면 AUC>0.5 | 날마다 AUC 가운데 · 0.6 넘은 날 · 0.4 밑인 날 | 물린 것 평균 · 익절된 것 평균")
        res = []
        for fn in FEATS:
            pos = [x[3][fn] for x in L if x[1]]
            neg = [x[3][fn] for x in L if not x[1]]
            A = auc(pos, neg)
            per = []
            for D in days:
                pp = [x[3][fn] for x in L if x[0] == D.d and x[1]]
                nn = [x[3][fn] for x in L if x[0] == D.d and not x[1]]
                if len(pp) >= 5 and len(nn) >= 5:
                    per.append(auc(pp, nn))
            res.append((abs(A - 0.5), fn, A, per, stt.mean(pos), stt.mean(neg)))
        for _, fn, A, per, mp, mn in sorted(res, reverse=True):
            print("   %-9s | %.3f | %.3f · %2d/%d · %2d/%d | %+9.3f · %+9.3f" % (fn, A, stt.median(per) if per else float("nan"), sum(v > 0.6 for v in per), len(per), sum(v < 0.4 for v in per), len(per), mp, mn))


if __name__ == "__main__":
    main()


RULES = {"늦은 시각(장 시작 뒤 T분부터 안 삼)": ("tod", ">=", (150, 180, 210, 240, 270, 300, 330, 360)),
         "평균가(VWAP)보다 x% 넘게 위면 안 삼": ("vwap", ">=", (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0)),
         "시가보다 x% 넘게 위면 안 삼": ("from_open", ">=", (0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0)),
         "그날 범위의 위쪽(x 이상)이면 안 삼": ("rng_pos", ">=", (0.6, 0.7, 0.8, 0.9, 0.95)),
         "직전 10분이 잠잠하면(x% 이하) 안 삼": ("vola", "<=", (0.15, 0.2, 0.3, 0.4, 0.5, 0.7)),
         "1분 RSI(5)가 x 이상이면 안 삼": ("rsi5", ">=", (60, 70, 80, 90)),
         "1분 RSI(14)가 x 이상이면 안 삼": ("rsi14", ">=", (60, 70, 80)),
         "거래량이 x배 넘게 몰리면 안 삼": ("vol1", ">=", (1.5, 2.0, 3.0, 5.0))}


def eval_rules(days, up=3, g=5, nl=100, fee=SP.KR_FEE):
    """규칙마다 기준값마다 날마다의 손익(%). → (기본 날마다, {규칙: {기준: 날마다}})"""
    cache = [dict() for _ in days]
    def mk(di, fn, op, x):
        D, C = days[di], cache[di]
        def skip(i, t, p, inv):
            if i not in C:
                C[i] = D.feats(t, p * D.tick, 0)
            v = inv if fn == "inv" else C[i][fn]
            return v >= x if op == ">=" else v <= x
        return skip
    base = [run_skip(D.prep, up, g, nl, 0, "through", fee)[0] for D in days]
    out = {}
    for nm, (fn, op, xs) in RULES.items():
        out[nm] = {x: [run_skip(D.prep, up, g, nl, 0, "through", fee, mk(di, fn, op, x))[0] for di, D in enumerate(days)] for x in xs}
    return base, out


def report_rules(code, up=3, g=5, nl=100):
    days = days_of(code)
    base, out = eval_rules(days, up, g, nl)
    h = len(days) // 2
    A, B = slice(0, h), slice(h, len(days))
    sA, sB = sum(base[A]), sum(base[B])
    print("\n%s — %d거래일(앞 %d일 %s ~ %s · 뒤 %d일 %s ~ %s), 신호 %d칸 · 익절 %d칸 · %d묶음 · 보수적" % (SP.KR[code][0], len(days), h, days[0].d, days[h - 1].d, len(days) - h, days[h].d, days[-1].d, up, g, nl))
    print("   규칙 없이: 앞 %+.2f%% · 뒤 %+.2f%% · 전체 %+.2f%% (이익 난 날 %d/%d)" % (sA, sB, sA + sB, sum(v > 0 for v in base), len(base)))
    print("   규칙                                  | 기준값마다 전체 합(%%)                                  | 앞으로 고른 기준 → 뒤 | 뒤로 고른 기준 → 앞")
    for nm, d in out.items():
        bestA = max(d, key=lambda x: sum(d[x][A]))
        bestB = max(d, key=lambda x: sum(d[x][B]))
        cells = " ".join("%s:%+.1f" % (x, sum(v)) for x, v in d.items())
        print("   %-36s | %-55s | %s → %+6.2f%%(%+.2f) | %s → %+6.2f%%(%+.2f)" % (nm, cells, bestA, sum(d[bestA][B]), sum(d[bestA][B]) - sB, bestB, sum(d[bestB][A]), sum(d[bestB][A]) - sA))


def vs_random(code, picks, up=3, g=5, nl=100, seeds=5):
    """규칙(값, 방향, 기준)마다: 그 규칙의 전체 합 · 산 횟수, 같은 비율로 아무렇게나 건너뛴 것(seeds번 평균)의 합."""
    import random
    days = days_of(code)
    cache = [dict() for _ in days]
    base = [run_skip(D.prep, up, g, nl) for D in days]
    nb = sum(b[1] for b in base)
    print("\n%s — 규칙 없이 %+.2f%% · 산 횟수 %s" % (SP.KR[code][0], sum(b[0] for b in base), format(nb, ",")))
    for nm, fn, op, x in picks:
        def mk(di):
            D, C = days[di], cache[di]
            def skip(i, t, p, inv):
                if i not in C:
                    C[i] = D.feats(t, p * D.tick, 0)
                v = C[i][fn]
                return v >= x if op == ">=" else v <= x
            return skip
        r = [run_skip(D.prep, up, g, nl, 0, "through", SP.KR_FEE, mk(di)) for di, D in enumerate(days)]
        s, b = sum(z[0] for z in r), sum(z[1] for z in r)
        # 신호 가운데 같은 비율을 무작위로 건너뛴다: 규칙이 건너뛴 신호의 비율을 날마다 맞춘다
        rnd = []
        for sd in range(seeds):
            rng = random.Random(sd)
            tot = 0.0
            for di, D in enumerate(days):
                C = cache[di]
                n_sig = len(C) or 1
                frac = sum(1 for f in C.values() if (f[fn] >= x if op == ">=" else f[fn] <= x)) / n_sig
                tot += run_skip(D.prep, up, g, nl, 0, "through", SP.KR_FEE, lambda i, t, p, inv, fr=frac, rg=rng: rg.random() < fr)[0]
            rnd.append(tot)
        print("   %-34s 합 %+7.2f%% · 산 횟수 %6s(%3.0f%%) | 같은 비율을 무작위로 건너뛰면 %+7.2f%%(%+.2f ~ %+.2f) | 규칙이 무작위보다 %+.2f%%p" % (
            nm, s, format(b, ","), b / nb * 100, stt.mean(rnd), min(rnd), max(rnd), s - stt.mean(rnd)))


def combos(code, cands, up=3, g=5, nl=100):
    """조건 묶음(여러 개 가운데 하나라도 맞으면 안 삼)마다 전체 · 앞 절반 · 뒤 절반의 합."""
    days = days_of(code)
    cache = [dict() for _ in days]
    h = len(days) // 2
    base = [run_skip(D.prep, up, g, nl)[0] for D in days]
    print("\n%s — 규칙 없이 전체 %+.2f%% · 앞 %+.2f%% · 뒤 %+.2f%% · 이익 난 날 %d/%d" % (SP.KR[code][0], sum(base), sum(base[:h]), sum(base[h:]), sum(v > 0 for v in base), len(base)))
    res = []
    for nm, conds in cands:
        def mk(di):
            D, C = days[di], cache[di]
            def skip(i, t, p, inv):
                if i not in C:
                    C[i] = D.feats(t, p * D.tick, 0)
                f = C[i]
                return any((f[fn] >= x) if op == ">=" else (f[fn] <= x) for fn, op, x in conds)
            return skip
        r = [run_skip(D.prep, up, g, nl, 0, "through", SP.KR_FEE, mk(di)) for di, D in enumerate(days)]
        v = [z[0] for z in r]
        res.append((nm, sum(v), sum(v[:h]), sum(v[h:]), sum(x > 0 for x in v), sum(z[1] for z in r) / len(days), min(v)))
    for nm, s, a, b, w, nb, mn in res:
        print("   %-48s 전체 %+7.2f%% · 앞 %+6.2f%% · 뒤 %+6.2f%% · 이익 난 날 %2d/%d · 하루 %5.0f번 · 가장 나쁜 날 %+.2f%%" % (nm, s, a, b, w, len(days), nb, mn))
    return res
