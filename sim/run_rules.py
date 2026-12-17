#!/usr/bin/env python3
"""규칙 파일을 과거 체결에 대입해 날짜별 손익을 본다.

사용(저장소 맨 위 폴더에서)
  python -m sim.run_rules rules/v1.json                  맞추는 날 = 2026년 12월, 처음 보는 날 = 그 밖의 날
  python -m sim.run_rules rules/v1.json --fit 20261      맞추는 날을 바꿔서(날짜의 앞부분)
  python -m sim.run_rules rules/v1.json --ablate         예외 규칙을 하나씩 뺐을 때 얼마나 달라지는지
  python -m sim.run_rules rules/k1.json --code 233740 --queue 100000 --before 20261217
                                                         다른 종목, 줄 서기 체결(내 매도 주문 앞에 10만 주), 그 날짜 앞까지만

읽는 법
  규칙을 고칠 때는 '맞추는 날'만 보고 고친다. '처음 보는 날'의 성적이 그 규칙의 실제 성적이다.
  규칙을 더할수록 맞추는 날의 성적은 거의 언제나 좋아진다. 처음 보는 날도 같이 좋아지는 규칙만 남긴다.
  손익은 최대 투입 금액(lots주) 대비 %. 보수적 / 낙관적 체결 사이에 실제가 있다.
"""
import argparse
import copy

from . import rules as R


def total(rs):
    return sum(r["pct"] for _, r in rs)


def fills(queue):
    """(이름, Book.run에 넘길 인자) — 줄 서기 체결을 쓰면 보수적과 낙관적 사이에 넣는다."""
    out = [("보수적", {"cons": True})]
    if queue:
        out.append(("줄 서기", {"queue": queue}))
    return out + [("낙관적", {"cons": False})]


def main():
    ap = argparse.ArgumentParser(description="규칙 파일을 과거 체결에 대입")
    ap.add_argument("file")
    ap.add_argument("--fit", default="202612", help="맞추는 날: 날짜가 이것으로 시작하는 날")
    ap.add_argument("--ablate", action="store_true", help="예외 규칙을 하나씩 빼 본다")
    ap.add_argument("--code", default="122630")
    ap.add_argument("--queue", type=int, default=0, help="줄 서기 체결: 내 매도 주문 앞에 서 있는 수량(주). 한 칸이 큰 종목에서 쓴다")
    ap.add_argument("--before", default=None, help="이 날짜(YYYYMMDD)보다 앞선 날만 쓴다")
    ap.add_argument("--daily-json", default=None, help="{날짜: {이름: 값}} 파일. 규칙이 pup(오를 확률) 같은 값을 쓰면 준다")
    a = ap.parse_args()

    import json
    book = R.Book(code=a.code, before=a.before, extra=json.load(open(a.daily_json, encoding="utf-8")) if a.daily_json else None)
    rules = R.load_rules(a.file)
    fit, test = book.split(a.fit)
    report(book, rules, fit, test, a.queue)
    if a.ablate and rules["exc"]:
        ablate(book, rules, fit, test, a.queue)


def report(book, rules, fit, test, queue=0):
    print("규칙 '%s' — 전체 규칙 %s, 예외 %d개" % (rules["name"], {k: v for k, v in rules["base"].items() if v}, len(rules["exc"])))
    fl = fills(queue)
    res = [dict(book.run(rules, None, **kw)) for _, kw in fl]
    main_ = res[1] if queue else res[0]                      # 매수 수 등은 대표 체결 가정으로
    names = " / ".join(n for n, _ in fl)
    print("\n날짜      구분        그날 등락 | 손익(%s) | 매수   익절   정리  남은 것" % names)
    for i, n in enumerate(book.names):
        m = main_[n]
        print("%s  %-9s  %+6.2f%% |  %s   | %5d  %5d  %4d  %4d" % (
            n, "맞추는 날" if i in fit else "처음 보는 날", book.ret[i], " / ".join("%+6.2f%%" % r[n]["pct"] for r in res), m["buys"], m["wins"], m["cuts"], m["left"]))
    for lab, idx in (("맞추는 날", fit), ("처음 보는 날", test)):
        if not idx:
            continue
        vs = [[r[book.names[i]]["pct"] for i in idx] for r in res]
        print("%-9s %2d일: 합 %s · 이익 난 날 %s · 가장 나쁜 날 %+.2f%%" % (
            lab, len(idx), " / ".join("%+7.2f%%" % sum(v) for v in vs), " / ".join("%d" % sum(x > 0 for x in v) for v in vs), min(vs[0])))
    if rules["exc"]:
        print("\n예외 규칙이 선 횟수(분 단위, %s)" % ("줄 서기" if queue else "보수적"))
        for name, _, do in rules["exc"]:
            print("  %-40s %6d분  → %s" % (name, sum(main_[n]["fired"][name] for n in book.names), do))
    return res


def ablate(book, rules, fit, test, queue=0):
    print("\n예외 규칙을 하나씩 뺐을 때(%s 합 %%. 빼서 나빠지면 그 규칙이 도움이 되고 있다는 뜻)" % ("줄 서기" if queue else "보수적"))
    kw = {"queue": queue} if queue else {}
    base_fit, base_test = total(book.run(rules, fit, **kw)), total(book.run(rules, test, **kw))
    print("  %-40s 맞추는 날 %+7.2f%%   처음 보는 날 %+7.2f%%" % ("(전부 넣었을 때)", base_fit, base_test))
    for k, ex in enumerate(rules["spec"]["exceptions"]):
        spec = copy.deepcopy(rules["spec"])
        del spec["exceptions"][k]
        r2 = R.compile_rules(spec)
        f, t = total(book.run(r2, fit, **kw)), total(book.run(r2, test, **kw))
        print("  − %-38s 맞추는 날 %+7.2f%% (%+.2f)   처음 보는 날 %+7.2f%% (%+.2f)" % (ex["name"], f, f - base_fit, t, t - base_test))


if __name__ == "__main__":
    main()
