#!/usr/bin/env python3
"""거꾸로 맞추기: '맞추는 날'의 손익이 가장 좋아지는 예외 규칙을 후보 가운데서 하나씩 골라 붙인다.

사용(저장소 맨 위 폴더에서)
  python -m sim.fit_rules                              전체 규칙만 있는 rules/v0.json에서 시작, 결과를 rules/auto.json에 쓴다
  python -m sim.fit_rules --start rules/v1.json --out rules/v2.json --steps 8
  python -m sim.fit_rules --fit 202612                 맞추는 날(기본 2026년 12월)

한 단계마다 후보를 전부 넣어 보고, 맞추는 날의 보수적 합이 가장 많이 좋아지는 것 하나를 붙인다.
붙일 때마다 '처음 보는 날'의 성적도 같이 찍는다. 그 숫자는 고르는 데 쓰지 않는다.
맞추는 날의 성적은 단계마다 좋아지게 되어 있다. 처음 보는 날이 따라오지 않으면 그 규칙은 그날들에만 맞은 것이다.
"""
import argparse
import copy
import json
import os

from . import rules as R

DOWN = [("거래량 실린 5분 하락", "vr >= 2 and r5 <= -0.3"), ("거래량 실린 30분 하락", "r30 <= -0.5 and vr >= 1.5"), ("30분 저가 이탈", "low30"),
        ("그날 평균가 아래", "vwap < 0"), ("시가보다 1% 아래", "day_ret <= -1"), ("시가보다 2% 아래", "day_ret <= -2"),
        ("그날 고가에서 1% 아래", "from_high >= 1"), ("그날 고가에서 2% 아래", "from_high >= 2"), ("30분에 1% 넘게 내림", "r30 <= -1"),
        ("5분에 0.5% 넘게 내림", "r5 <= -0.5"), ("5분봉 RSI 30 아래", "rsi5 <= 30"), ("30분 출렁임 1.5% 넘음", "range30 >= 1.5"),
        ("밤사이 2% 넘게 내려 시작", "gap <= -2"), ("직전 5일 출렁임 8% 넘음", "vol5 >= 8"), ("장 시작 10분", "t <= 10"), ("장 시작 30분", "t <= 30"),
        ("14시 30분 이후", "t >= 330")]
RISK = [("80주 넘게 들고 있음", "held >= 80"), ("50주 넘게 들고 있음", "held >= 50"), ("평균 1% 넘게 물림", "under >= 1"), ("평균 2% 넘게 물림", "under >= 2"),
        ("가장 깊은 것이 160칸 넘게 물림", "deep >= 160"), ("오늘 손익 −1% 아래", "pnl <= -1"), ("오늘 손익 −2% 아래", "pnl <= -2"), ("오늘 손익 +0.5% 위", "pnl >= 0.5")]
UP = [("시가보다 1% 위", "day_ret >= 1"), ("시가보다 2% 위", "day_ret >= 2"), ("30분에 1% 넘게 오름", "r30 >= 1"), ("30분 고가 돌파", "high30"),
      ("그날 평균가보다 1% 위", "vwap >= 1")]
ACT_DOWN = [("30분 쉼", {"rest": 30}), ("60분 쉼", {"rest": 60}), ("120분 쉼", {"rest": 120}), ("오늘 중단", {"stop_day": True}),
            ("최대 30주로 줄임", {"lots": 30})]
ACT_RISK = [("전부 정리하고 60분 쉼", {"cut_all": True, "rest": 60}), ("전부 정리하고 오늘 중단", {"cut_all": True, "stop_day": True}),
            ("80칸 넘게 물린 것 정리하고 60분 쉼", {"cut_depth": 80, "rest": 60}), ("60분 쉼", {"rest": 60}), ("오늘 중단", {"stop_day": True})]
ACT_UP = [("익절 20칸", {"g": 20}), ("익절 50칸", {"g": 50}), ("익절 80칸", {"g": 80})]


def candidates():
    out = []
    for conds, acts in ((DOWN, ACT_DOWN), (RISK, ACT_RISK), (UP, ACT_UP)):
        for cn, cw in conds:
            for an, ad in acts:
                out.append({"name": "%s → %s" % (cn, an), "when": cw, "do": ad})
    return out


def score(book, spec, idx, cons=True, queue=0):
    rs = book.run(R.compile_rules(spec), idx, cons, queue=queue)
    v = [r["pct"] for _, r in rs]
    return sum(v), min(v), sum(x > 0 for x in v)


def main():
    ap = argparse.ArgumentParser(description="맞추는 날에 거꾸로 맞춰 예외 규칙을 고른다")
    ap.add_argument("--start", default=os.path.join("rules", "v0.json"))
    ap.add_argument("--out", default=os.path.join("rules", "auto.json"))
    ap.add_argument("--fit", default="202612")
    ap.add_argument("--steps", type=int, default=6)
    ap.add_argument("--min-gain", type=float, default=0.3, help="맞추는 날 합이 이만큼(%%p)도 안 좋아지면 멈춘다")
    ap.add_argument("--code", default="122630")
    ap.add_argument("--queue", type=int, default=0, help="줄 서기 체결로 맞춘다: 내 매도 주문 앞에 서 있는 수량(주)")
    ap.add_argument("--before", default=None, help="이 날짜(YYYYMMDD)보다 앞선 날만 쓴다")
    a = ap.parse_args()

    book = R.Book(code=a.code, before=a.before)
    Q = a.queue
    fit, test = book.split(a.fit)
    spec = json.load(open(a.start, encoding="utf-8"))
    spec.setdefault("exceptions", [])
    cands = candidates()
    history = []

    def show(step, added):
        f, t = score(book, spec, fit, queue=Q), score(book, spec, test, queue=Q)      # 줄 서기를 쓰면 앞의 값이 줄 서기, 아니면 보수적
        fo, to = score(book, spec, fit, False), score(book, spec, test, False)
        history.append({"step": step, "added": added, "fit": [f[0], fo[0], f[1], f[2]], "test": [t[0], to[0], t[1], t[2]]})
        print("%d단계 %-52s | 맞추는 날 %+7.2f%% / %+7.2f%% (이익 %2d/%d일, 최악 %+.2f%%) | 처음 보는 날 %+7.2f%% / %+7.2f%% (이익 %d/%d일, 최악 %+.2f%%)" % (
            step, added[:52], f[0], fo[0], f[2], len(fit), f[1], t[0], to[0], t[2], len(test), t[1]))
        return f[0]

    print("맞추는 날 %d일(%s…), 처음 보는 날 %d일. 후보 %d개. 값: 합(%s / 낙관적)" % (len(fit), a.fit, len(test), len(cands), "줄 서기" if Q else "보수적"))
    cur = show(0, "(시작: %s)" % a.start)
    for step in range(1, a.steps + 1):
        best = None
        for c in cands:
            if any(e["when"] == c["when"] and e["do"] == c["do"] for e in spec["exceptions"]):
                continue
            trial = copy.deepcopy(spec)
            trial["exceptions"].append(c)
            s = score(book, trial, fit, queue=Q)[0]
            if best is None or s > best[0]:
                best = (s, c)
        if best is None or best[0] - cur < a.min_gain:
            print("더 붙여도 맞추는 날이 %.1f%%p 넘게 좋아지지 않아 멈춤" % a.min_gain)
            break
        spec["exceptions"].append(best[1])
        cur = show(step, "+ " + best[1]["name"])
    spec["name"] = os.path.splitext(os.path.basename(a.out))[0]
    spec["note"] = "sim.fit_rules가 %s… 날짜에 거꾸로 맞춰 고른 규칙. 처음 보는 날의 성적으로 판단할 것." % a.fit
    spec["history"] = history
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    print("저장:", a.out)


if __name__ == "__main__":
    main()
