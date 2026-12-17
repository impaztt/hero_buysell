#!/usr/bin/env python3
"""규칙 찾기를 되풀이하고, 찾는 방법 자체를 처음 보는 날로 채점한다(교차 검증).

사용(저장소 맨 위 폴더에서)
  python -m sim.search_rules --bases "3,5,100;3,20,100" --out rules/search_122630.json
  python -m sim.search_rules --code 233740 --queue 100000 --before 20261217 --bases "1,1,10;2,3,10"

하는 일
  1. 날짜를 순서대로 K묶음으로 나눈다(기본 4).
  2. 한 묶음을 빼고 나머지 날에 거꾸로 맞춘다: 후보 예외 규칙(조건 × 행동, 수백 개)을 하나씩 넣어 보고 점수가 가장 많이 오르는 것을 붙인다.
     점수 = 날짜별 손익 합 + 손실 가중 × (손실 난 날의 손실 합). 손실 난 날을 없애는 규칙을 더 높이 친다. 아무것도 안 하면 0점.
  3. 그렇게 고른 규칙을 빼 둔 묶음에 대입한다. K번 되풀이하면 모든 날이 한 번씩 '처음 보는 날'이 된다.
  4. 마지막으로 전체 날에 맞춘 규칙을 만든다. 이 규칙의 성적으로 믿을 값은 3의 처음 보는 날 합이다(전체에 맞춘 합이 아니다).

읽는 법: '맞춘 날' 성적은 규칙을 붙일수록 좋아지게 되어 있다. '처음 보는 날' 성적이 0보다 높아야 찾은 것이다.
"""
import argparse
import copy
import json
import os
import time
from multiprocessing import Pool

from . import rules as R

_B = None


def _init(code, before, extra=None):
    global _B
    _B = R.Book(code=code, before=before, extra=extra)


def _eval(args):
    spec, idx, kw = args
    r = R.compile_rules(spec)
    return [R.run_day(_B.days[i], _B.tv[i], _B.feats[i], r, **kw)["pct"] for i in idx]


def candidates(base, big):
    """base: 전체 규칙, big: 한 칸이 큰 종목인가(물린 깊이·익절 칸 수의 눈금이 다르다)."""
    lots, g = base["lots"], base["g"]
    down = [("그날 평균가 아래", "vwap < 0"), ("그날 평균가보다 0.2% 아래", "vwap < -0.2"), ("그날 평균가보다 0.5% 아래", "vwap < -0.5"),
            ("시가 아래", "day_ret < 0"), ("시가보다 0.5% 아래", "day_ret <= -0.5"), ("시가보다 1% 아래", "day_ret <= -1"), ("시가보다 2% 아래", "day_ret <= -2"),
            ("그날 고가에서 0.5% 아래", "from_high >= 0.5"), ("그날 고가에서 1% 아래", "from_high >= 1"), ("그날 고가에서 2% 아래", "from_high >= 2"),
            ("30분 저가 이탈", "low30"), ("30분에 0.5% 넘게 내림", "r30 <= -0.5"), ("30분에 1% 넘게 내림", "r30 <= -1"), ("15분에 0.5% 넘게 내림", "r15 <= -0.5"),
            ("5분에 0.3% 넘게 내림", "r5 <= -0.3"), ("5분에 0.5% 넘게 내림", "r5 <= -0.5"),
            ("거래량 실린 5분 하락", "vr >= 2 and r5 <= -0.3"), ("거래량 실린 30분 하락", "r30 <= -0.5 and vr >= 1.5"),
            ("5분봉 RSI 30 아래", "rsi5 <= 30"), ("1분봉 RSI 20 아래", "rsi1 <= 20"),
            ("30분 출렁임 1% 넘음", "range30 >= 1"), ("30분 출렁임 1.5% 넘음", "range30 >= 1.5"), ("30분 출렁임 2% 넘음", "range30 >= 2"),
            ("10분 뒤부터 평균가 아래", "t >= 10 and vwap < 0"), ("30분 뒤부터 시가 아래", "t >= 30 and day_ret < 0"),
            ("평균가 아래 + 시가 아래", "vwap < 0 and day_ret < 0"), ("평균가 아래 + 30분 저가 이탈", "vwap < 0 and low30"),
            ("장 시작 5분", "t <= 5"), ("장 시작 10분", "t <= 10"), ("장 시작 30분", "t <= 30"), ("1시간 지남", "t >= 60"), ("2시간 지남", "t >= 120"),
            ("4시간 지남", "t >= 240"), ("14시 30분 이후", "t >= 330"), ("15시 이후", "t >= 360")]
    dayc = [("밤사이 1% 넘게 내려 시작", "gap <= -1"), ("밤사이 2% 넘게 내려 시작", "gap <= -2"), ("밤사이 1% 넘게 올라 시작", "gap >= 1"), ("밤사이 2% 넘게 올라 시작", "gap >= 2"),
            ("전날 낮 2% 넘게 내림", "prev_ret <= -2"), ("전날 낮 2% 넘게 오름", "prev_ret >= 2"), ("직전 5일 출렁임 6% 넘음", "vol5 >= 6"), ("직전 5일 출렁임 8% 넘음", "vol5 >= 8"),
            ("20일 평균 아래", "ma20 < 0"), ("20일 평균 위", "ma20 >= 0"), ("5일에 5% 넘게 내림", "ret5 <= -5"), ("5일에 5% 넘게 오름", "ret5 >= 5")]
    deep = (4, 8, 16) if big else (40, 80, 160)
    risk = [("최대의 절반 넘게 들고 있음", "held >= %d" % max(1, lots // 2)), ("최대의 80% 넘게 들고 있음", "held >= %d" % max(1, lots * 4 // 5)),
            ("평균 0.5% 넘게 물림", "under >= 0.5"), ("평균 1% 넘게 물림", "under >= 1"), ("평균 2% 넘게 물림", "under >= 2")] + \
           [("가장 깊은 것이 %d칸 넘게 물림" % d, "deep >= %d" % d) for d in deep] + \
           [("오늘 손익 −0.5% 아래", "pnl <= -0.5"), ("오늘 손익 −1% 아래", "pnl <= -1"), ("오늘 손익 −2% 아래", "pnl <= -2"),
            ("오늘 손익 +0.3% 위", "pnl >= 0.3"), ("오늘 손익 +0.5% 위", "pnl >= 0.5"), ("오늘 손익 +1% 위", "pnl >= 1")]
    up = [("시가보다 1% 위", "day_ret >= 1"), ("시가보다 2% 위", "day_ret >= 2"), ("30분에 1% 넘게 오름", "r30 >= 1"), ("30분 고가 돌파", "high30"),
          ("그날 평균가보다 0.5% 위", "vwap >= 0.5"), ("그날 평균가보다 1% 위", "vwap >= 1")]
    a_down = [("30분 쉼", {"rest": 30}), ("60분 쉼", {"rest": 60}), ("120분 쉼", {"rest": 120}), ("오늘 중단", {"stop_day": True}),
              ("전부 정리하고 60분 쉼", {"cut_all": True, "rest": 60}), ("전부 정리하고 오늘 중단", {"cut_all": True, "stop_day": True}),
              ("최대를 30%로 줄임", {"lots": max(1, lots * 3 // 10)})]
    a_day = [("오늘 중단", {"stop_day": True}), ("최대를 30%로 줄임", {"lots": max(1, lots * 3 // 10)})]
    a_risk = [("전부 정리하고 60분 쉼", {"cut_all": True, "rest": 60}), ("전부 정리하고 오늘 중단", {"cut_all": True, "stop_day": True}),
              ("%d칸 넘게 물린 것 정리하고 60분 쉼" % deep[1], {"cut_depth": deep[1], "rest": 60}), ("60분 쉼", {"rest": 60}), ("오늘 중단", {"stop_day": True})]
    a_up = [("익절 %d칸" % x, {"g": x}) for x in sorted({g * 2, g * 4, g * 10})]
    a_age = [("산 지 %d분 넘은 것 정리" % m, {"cut_age": m}) for m in (30, 60, 120)]
    # 브레이크: 손절(정리) 횟수, 익절이 끊긴 시간
    brk = [("오늘 정리 %d번 넘음" % k, "cuts >= %d" % k) for k in (1, 2, 3, 5, 10)] + \
          [("들고 있는데 익절이 %d분째 없음" % m, "held >= 1 and since_win >= %d" % m) for m in (5, 10, 20, 30, 60)] + \
          [("매수 %d번 넘었는데 손익이 마이너스" % k, "buys >= %d and pnl < 0" % k) for k in (10, 30)]
    a_brk = [("오늘 중단", {"stop_day": True}), ("전부 정리하고 오늘 중단", {"cut_all": True, "stop_day": True}), ("전부 정리하고 60분 쉼", {"cut_all": True, "rest": 60}), ("60분 쉼", {"rest": 60})]
    # 장 시작 전에 계산한 '오늘 오를 확률'(없으면 조건이 늘 거짓)
    pupc = [("오를 확률 0.60 미만", "pup < 0.6"), ("오를 확률 0.55 미만", "pup < 0.55"), ("오를 확률 0.50 미만", "pup < 0.5"), ("오를 확률 0.45 이하", "pup <= 0.45")]
    if base.get("cap_lots"):                               # 작게 시작하는 규칙: 오르는 상태에서 최대를 늘린다
        a_up = a_up + [("최대를 %d주로 늘림" % base["cap_lots"], {"lots": base["cap_lots"]})]
        up = up + [("시가보다 0.5% 위 + 평균가 위", "day_ret >= 0.5 and vwap >= 0"), ("시가보다 2% 위 + 평균가 위", "day_ret >= 2 and vwap >= 0"), ("오를 확률 0.60 이상", "pup >= 0.6")]
    out = []
    for conds, acts in ((down, a_down), (dayc, a_day), (risk, a_risk), (up, a_up), ([("들고 있으면", "held >= 1")], a_age), (brk, a_brk), (pupc, a_day)):
        for cn, cw in conds:
            for an, ad in acts:
                out.append({"name": "%s → %s" % (cn, an), "when": cw, "do": ad})
    return out


def score(v, lam):
    return sum(v) + lam * sum(x for x in v if x < 0)


def stat(v):
    return {"sum": round(sum(v), 3), "win": sum(x > 0 for x in v), "lose": sum(x < 0 for x in v), "worst": round(min(v), 3), "n": len(v)}


def greedy(pool, base, cands, idx, kw, lam, steps, min_gain, log=None, seed=None):
    """seed: 처음부터 넣어 두고 시작할 예외 규칙들(없으면 전체 규칙만으로 시작)."""
    spec = {"base": base, "exceptions": list(seed or [])}
    cur = score(pool.apply(_eval, ((spec, idx, kw),)), lam)
    hist = [round(cur, 3)]
    for _ in range(steps):
        trials = [c for c in cands if not any(e["when"] == c["when"] and e["do"] == c["do"] for e in spec["exceptions"])]
        tasks = [({"base": base, "exceptions": spec["exceptions"] + [c]}, idx, kw) for c in trials]
        res = pool.map(_eval, tasks, chunksize=max(1, len(tasks) // 64))
        k = max(range(len(trials)), key=lambda j: score(res[j], lam))
        s = score(res[k], lam)
        if s - cur < min_gain:
            break
        spec["exceptions"].append(trials[k])
        cur = s
        hist.append(round(cur, 3))
        if log:
            log("      + %-46s 점수 %+7.2f" % (trials[k]["name"][:46], cur))
    return spec, hist


def main():
    ap = argparse.ArgumentParser(description="규칙 찾기를 되풀이하고 처음 보는 날로 채점한다")
    ap.add_argument("--code", default="122630")
    ap.add_argument("--queue", type=int, default=0)
    ap.add_argument("--before", default=None)
    ap.add_argument("--bases", default="3,5,100", help="전체 규칙들: 신호,익절,최대[,손절[,늘렸을 때 최대]] 을 ;로 이어서")
    ap.add_argument("--daily-json", default=None, help="{날짜: {이름: 값}} 파일. 그날 장 시작 전에 아는 값을 조건식에 더한다(예: pup)")
    ap.add_argument("--folds", type=int, default=4)
    ap.add_argument("--steps", type=int, default=5)
    ap.add_argument("--lam", type=float, default=1.0, help="손실 가중: 손실 난 날의 손실을 이만큼 더 센다")
    ap.add_argument("--min-gain", type=float, default=0.2)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    kw = {"queue": a.queue} if a.queue else {"cons": True}
    extra = json.load(open(a.daily_json, encoding="utf-8")) if a.daily_json else None
    book = R.Book(code=a.code, before=a.before, extra=extra)
    n = len(book.names)
    K = a.folds
    blocks = [list(range(n * k // K, n * (k + 1) // K)) for k in range(K)]
    everything = list(range(n))
    out = {"code": a.code, "queue": a.queue, "days": book.names, "ret": [round(x, 3) for x in book.ret], "lam": a.lam, "folds": K, "runs": []}
    t0 = time.time()
    with Pool(a.jobs, initializer=_init, initargs=(a.code, a.before, extra)) as pool:
        for b in a.bases.split(";"):
            v = [int(x) for x in b.split(",")]
            up, g, lots = v[:3]
            base = {"up": up, "g": g, "lots": lots}
            if len(v) > 3 and v[3]:
                base["stop"] = v[3]                      # 넷째 값: 산 값에서 이만큼(칸) 빠지면 바로 손절
            if len(v) > 4 and v[4]:
                base["cap_lots"] = v[4]                  # 다섯째 값: 작게 시작(lots)해서 예외로 이만큼까지 늘린다. 손익 %의 분모
            cands = candidates(base, bool(a.queue))
            print("\n전체 규칙 신호 %d · 익절 %d · 최대 %d%s%s — 후보 %d개, %d일을 %d묶음으로" % (up, g, lots, " · 손절 %d칸" % base["stop"] if base.get("stop") else "",
                  " · 늘리면 %d" % base["cap_lots"] if base.get("cap_lots") else "", len(cands), n, K), flush=True)
            plain = pool.apply(_eval, (({"base": base, "exceptions": []}, everything, kw),))
            held, held_opt, folds = [None] * n, [None] * n, []
            for k, test in enumerate(blocks):
                train = [i for i in everything if i not in test]
                print("  묶음 %d: %s ~ %s을 빼고 맞춤" % (k + 1, book.names[test[0]], book.names[test[-1]]), flush=True)
                spec, hist = greedy(pool, base, cands, train, kw, a.lam, a.steps, a.min_gain, lambda s: print(s, flush=True))
                tr = pool.apply(_eval, ((spec, train, kw),))
                te = pool.apply(_eval, ((spec, test, kw),))
                teo = pool.apply(_eval, ((spec, test, {"cons": False}),))
                for i, x, y in zip(test, te, teo):
                    held[i], held_opt[i] = round(x, 3), round(y, 3)
                folds.append({"test": test, "rules": [e["name"] for e in spec["exceptions"]], "train": stat(tr), "held": stat(te)})
                print("    맞춘 날 합 %+7.2f%% (이익 %d / %d일, 최악 %+.2f%%) → 빼 둔 날 합 %+7.2f%% (이익 %d / %d일, 최악 %+.2f%%)" % (
                    sum(tr), sum(x > 0 for x in tr), len(tr), min(tr), sum(te), sum(x > 0 for x in te), len(te), min(te)), flush=True)
            print("  전체 %d일에 맞춤" % n, flush=True)
            spec, hist = greedy(pool, base, cands, everything, kw, a.lam, a.steps, a.min_gain, lambda s: print(s, flush=True))
            full = pool.apply(_eval, ((spec, everything, kw),))
            fullo = pool.apply(_eval, ((spec, everything, {"cons": False}),))
            run = {"base": base, "plain": [round(x, 3) for x in plain], "held": held, "held_opt": held_opt, "folds": folds,
                   "full": [round(x, 3) for x in full], "full_opt": [round(x, 3) for x in fullo], "spec": spec, "hist": hist}
            out["runs"].append(run)
            print("  ▶ 예외 없이 %+7.2f%% | 전체에 맞춘 합 %+7.2f%% (이익 %d / %d일, 최악 %+.2f%%) | 처음 보는 날 합 %+7.2f%% (이익 %d / %d일, 손실 %d일, 최악 %+.2f%%) | %.0f초" % (
                sum(plain), sum(full), sum(x > 0 for x in full), n, min(full), sum(held), sum(x > 0 for x in held), n, sum(x < 0 for x in held), min(held), time.time() - t0), flush=True)
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print("저장:", a.out)


if __name__ == "__main__":
    main()
