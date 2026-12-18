#!/usr/bin/env python3
"""사팔사팔의 '사지 않는 조건'을 무엇을 기본으로 켤지 시뮬레이션으로 고른다(§4-44).

  python -m sim.sapal_pick            → 표 + collect/data/sapal_pick.json (여러 코어로 몇 분)

처음 규칙(신호 3칸 · 익절 5칸 · 100묶음 · 보수적, 수수료 각 0.015%)에, 조건(sim.sapal.NOBUY의 이름 × 기준값 GRID)을 하나씩 더해 간다(앞으로 고르기).
  목표: 종목들(CODES)의 '기간 합 %'의 평균. 가장 많이 늘리는 조건을 더하고, 0.1%p 넘게 늘지 않으면 멈춘다(최대 6개). 같은 이름은 한 번만.
  채점: 날을 종목마다 앞 · 뒤 절반으로 나눠, 앞 절반으로 고른 것을 뒤 절반에(가), 뒤 절반으로 고른 것을 앞 절반에(나) 대 본다. 전체 날로도 고른다(다).
  기본으로 켤 것 = (가)와 (나)에서 모두 뽑힌 이름. 기준값은 (다)에서 고른 값.
매수 신호가 나는 자리는 산 묶음과 상관없이 값의 움직임만으로 정해진다(신호가 나면 기준 저점을 옮긴다). 그래서 신호 자리의 값을 미리 한 번 세어 둔다.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor

from sim import sapal as SP
from sim import sapal_top as ST

CODES = ["233740", "233160", "122630", "114800", "251340", "252670"]
GRID = {"vwap_hi": [0.0, 0.25, 0.5, 1.0], "vwap_lo": [-1.0, -2.0, -3.0], "open_hi": [0.5, 1.0, 2.0, 3.0], "rng_hi": [0.6, 0.7, 0.8, 0.9],
        "quiet": [0.2, 0.3, 0.4, 0.5], "rsi5": [60.0, 70.0, 80.0], "rsi14": [60.0, 70.0], "drop30": [-1.0, -2.0], "volx": [2.0, 3.0], "late": [240.0, 300.0, 330.0],
        "ema_hi": [0.0, 0.3, 0.6], "bb_hi": [0.8, 1.0], "macd_dn": [0.0, -0.02], "stoch_hi": [80.0, 90.0], "near_hi": [0.05, 0.1, 0.2], "jump5": [0.5, 1.0]}
UP, G, NL = 3, 5, 100
DATA = None


def signals(lv, up):
    """매수 신호가 나는 체결 번호들(signal_sim.run의 기준 저점 규칙과 같다)."""
    out, low = [], lv[0]
    for i in range(1, len(lv)):
        p = lv[i]
        if p - low >= up:
            out.append(i)
            low = p
        elif p < low:
            low = p
    return out


def load():
    """{종목: [(날짜, prepare 결과, {신호 번호: 값들})]} — 자료가 6일 안 되는 종목은 뺀다."""
    out = {}
    for c in CODES:
        days, mins = SP.kr_days(c), SP.kr_minutes(c)
        if len(days) < 6:
            continue
        rows = []
        for d, tk, day in days:
            F = SP.Feats(day, mins[d])
            rows.append((d, day, {i: F.at(i) for i in signals(day[1], UP)}))
        out[c] = rows
    return out


def _init():
    global DATA
    DATA = load()


def blocked(sig, conds):
    return {i for i, f in sig.items() if any((f[SP.NOBUY[k][0]] >= x) if SP.NOBUY[k][1] == ">=" else (f[SP.NOBUY[k][0]] <= x) for k, x in conds)}


def evaluate(conds):
    """조건 묶음 → {종목: [날마다 손익 %]}"""
    out = {}
    for c, rows in DATA.items():
        v = []
        for d, day, sig in rows:
            bl = blocked(sig, conds) if conds else set()
            v.append(ST.run_skip(day, UP, G, NL, 0, "through", SP.KR_FEE, (lambda i, t, p, inv, bl=bl: i in bl) if bl else None)[0])
        out[c] = v
    return out


def score(res, part):
    """part: 'all' · 'a'(앞 절반) · 'b'(뒤 절반) → 종목들의 그 날들의 합의 평균, 종목마다의 합"""
    per = {}
    for c, v in res.items():
        h = len(v) // 2
        per[c] = sum(v if part == "all" else v[:h] if part == "a" else v[h:])
    return sum(per.values()) / len(per), per


def greedy(pool, train, log):
    chosen, cache = [], {}
    def run(cs):
        key = tuple(sorted(cs))
        if key not in cache:
            cache[key] = pool.submit(evaluate, list(cs))
        return cache[key]
    base = run([]).result()
    cur = score(base, train)[0]
    steps = [{"conds": [], "train": cur, "res": base}]
    while len(chosen) < 6:
        used = {k for k, _ in chosen}
        cands = [(k, x) for k, xs in GRID.items() if k not in used for x in xs]
        futs = {kx: run(chosen + [kx]) for kx in cands}
        best = max(cands, key=lambda kx: score(futs[kx].result(), train)[0])
        s = score(futs[best].result(), train)[0]
        log("   + %-9s %-6s → 고른 날 평균 %+.3f%%(%+.3f)" % (best[0], best[1], s, s - cur))
        if s - cur < 0.1:
            break
        chosen.append(best)
        cur = s
        steps.append({"conds": list(chosen), "train": s, "res": futs[best].result()})
    return chosen, steps


def main():
    print("자료를 불러오고 신호 자리의 값을 셉니다…")
    D = load()
    print("종목 %d개: %s" % (len(D), " · ".join("%s %d일" % (SP.KR[c][0], len(r)) for c, r in D.items())))
    out = {"codes": list(D), "rule": [UP, G, NL], "grid": GRID, "folds": {}}
    with ProcessPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) - 1), initializer=_init) as pool:
        for name, train, test in (("가 앞 절반으로 고름 → 뒤 절반", "a", "b"), ("나 뒤 절반으로 고름 → 앞 절반", "b", "a"), ("다 전체 날로 고름", "all", "all")):
            print("\n" + name)
            chosen, steps = greedy(pool, train, print)
            for st in steps:
                tr, _ = score(st["res"], train)
                te, per = score(st["res"], test)
                print("   %-60s 고른 날 %+7.3f%% · 채점 날 %+7.3f%% | %s" % (" + ".join("%s %s" % kx for kx in st["conds"]) or "조건 없음", tr, te, " ".join("%s %+.2f" % (c, v) for c, v in per.items())))
            out["folds"][train] = {"chosen": chosen, "steps": [{"conds": s["conds"], "train": score(s["res"], train)[0], "test": score(s["res"], test)[0], "per_test": score(s["res"], test)[1]} for s in steps]}
    ka = {k for k, _ in out["folds"]["a"]["chosen"]}
    kb = {k for k, _ in out["folds"]["b"]["chosen"]}
    both = [kx for kx in out["folds"]["all"]["chosen"] if kx[0] in ka and kx[0] in kb]
    out["default"] = both
    print("\n두 절반에서 모두 뽑힌 조건(기본으로 켬, 기준값은 전체 날로 고른 값): %s" % (" · ".join("%s %s" % kx for kx in both) or "없음"))
    json.dump(out, open(os.path.join(SP.DATA, "sapal_pick.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("→ " + os.path.join(SP.DATA, "sapal_pick.json"))


if __name__ == "__main__":
    main()
