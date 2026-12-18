#!/usr/bin/env python3
"""장부: 정해 둔 규칙을, 그 규칙을 만든 뒤에 받은 날(진짜 처음 보는 날)에만 대입해 성적을 쌓는다.

사용(저장소 맨 위 폴더에서)
  python -m sim.ledger                  rules/ledger.json에 적힌 규칙들의 성적
  python -m sim.ledger --from 20261217  그 날짜부터만

rules/ledger.json
  {"entries": [{"file": "rules/v2.json", "code": "122630", "queue": 0, "fit_until": "20261216", "note": "…"}]}
  daily_json(선택): {날짜: {이름: 값}} 파일. 규칙이 pup(오를 확률) 같은 값을 쓰면 적는다(sim/study_dayup.py가 만든다).
  들고 가기 항목: {"type": "hold", "code": "233740", "p": "pup2", "th": 0.55, "stop": 5, "daily_json": "…", "fit_until": "…"}
    그날 아침의 확률(p)이 th 이상인 날만 시가에 사서 종가까지 든다(시가보다 stop% 빠지면 손절, 0이면 손절 없음). sim/hold.py.
    when(선택): 하는 날의 조건식. daily_json의 값(pup2, gap, gap_other, gap_diff, vol5 …)으로 쓴다. 있으면 p·th 대신 이것을 본다.
    stop_vol(선택): 손절선을 직전 5일 평균 하루 폭(vol5)의 그 배수로 둔다. after(선택): 장이 열리고 그만큼(분) 뒤에 산다.
    vexit(선택): [분, x] — 장 시작 뒤 그 분부터 1분봉 종가가 그날 평균가보다 x% 넘게 아래면 정리한다. reent: 평균가 위로 올라오면 다시 사는 횟수.
      after_s: 시가가 찍히고 그만큼(초) 뒤에 산다. 이 셋 중 하나라도 있으면 hold.plan_day로 계산하고 날마다 산 횟수 · 판 횟수 · 이익 · 손실을 같이 찍는다(§4-17).
    tiers(선택): [{"when": 조건식, "w": 넣는 돈의 비율}, …] — 위에서부터 처음 맞는 줄의 비율로 넣는다(하나도 안 맞으면 쉰다). 있으면 when · p · th 대신 이것을 본다(§4-25).
    stop_cap(선택): stop_vol로 정한 손절 폭이 이 값(%)을 넘지 않게 한다(하루 손실 한도).
    size(선택): 넣는 돈을 출렁임에 맞춘다. 직전 5일의 하루 평균 고저 폭이 size%보다 크면 그 비율만큼 줄인다(예 size 3, 폭 9% → 가진 돈의 1/3).
  신호 타기 항목: {"type": "ride", "code": "233740", "when": "pup2 >= 0.434", "ent": 70, "f": 0.6, "v": 2.5, "ex": "close", "stop": 0.5, "daily_json": "…", "fit_until": "…"}
    1분봉 RSI가 ent를 위로 넘고 거래량·수급이 실릴 때 사서 방향을 탄다(sim/ride.py, §4-18). 신호는 1분봉 파일로 보고 체결은 틱으로 한다.
    그날이 1분봉 파일(kiwoom_min_<종목>.csv)에 있어야 한다. when은 하는 날의 조건식(없으면 모든 날).
  과매도 분할매매 항목: {"type": "dip", "code": "233740", "set": {"regime": "m60", "stop": 0.5, "stop_ref": "first", "enter": "open"}, "daily_json": "…", "fit_until": "…"}
    1분봉 RSI가 25 아래일 때 나눠 사고 반등에 나눠 판다(sim/rsi_dip.py, §4-21). set은 rsi_dip.dip_day에 넘기는 설정(비우면 원안). 그날이 1분봉 파일에 있어야 한다.
  fit_until: 이 규칙을 고르거나 고칠 때 마지막으로 본 날(그 규칙이 쓴 자료의 마지막 날). 그 뒤의 날만 성적에 넣는다. 규칙을 고치면 fit_until도 그날로 옮긴다.

날마다 장이 끝난 뒤
  uvx --from kwcli python collect/kiwoom_tick_test.py 122630 2      # 오늘 틱(종목마다)
  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/study_dayup.py collect/data   # 오를 확률(pup)을 쓰는 규칙이 있으면
  python -m sim.ledger
돈을 넣기 전에 여기서 적어도 20거래일은 쌓아 본다. 여기 성적이 0보다 높지 않으면 그 규칙은 쓰지 않는다.
"""
import argparse
import json

from . import hold as H
from . import rules as R
from . import ticks as T


def hold_entry(e, since):
    """들고 가기 항목: 틱 파일의 첫 체결가에 사서 마지막 체결가(또는 손절선)에 판다."""
    import os
    from . import lab
    code = e.get("code", "233740")
    raw = T.load_days(os.path.join(lab.ROOT, "collect", "data"), code)
    P = json.load(open(e["daily_json"], encoding="utf-8"))
    key, th, stop, size = e.get("p", "pup2"), e.get("th", 0), e.get("stop", 0), e.get("size", 0)
    when = compile(e["when"], "<when>", "eval") if e.get("when") else None
    plan = any(k in e for k in ("vexit", "reent", "after_s"))
    tiers = [(compile(t["when"], "<tier>", "eval"), float(t["w"])) for t in e.get("tiers", [])]
    rng = {d: (max(r[1] for r in rows) - min(r[1] for r in rows)) / rows[0][1] * 100 for d, (_, rows) in raw.items()}      # 연속매매 구간의 하루 폭
    order = sorted(raw)
    print("\n들고 가기 (%s) — %s, 손절 %s, 넣는 돈 %s%s. %s까지 보고 정함. %s" % (
        code, "확신에 따라 넣는 돈(%s)" % ", ".join("%s → %g" % (t["when"], t["w"]) for t in e["tiers"]) if tiers else "조건 [%s]인 날만" % e["when"] if when else "확률 %s %.2f 이상인 날만" % (key, th),
        ("하루 폭의 %g배" % e["stop_vol"] if e.get("stop_vol") else ("−%g%%" % stop if stop else "없음")) + (", 최대 −%g%%" % e["stop_cap"] if e.get("stop_cap") else ""), "출렁임에 맞춤(기준 %g%%)" % size if size else "늘 전부",
        (", 장 시작 %d분 뒤에 삼" % e["after"] if e.get("after") else "") + (", 시가 %d초 뒤에 삼" % e["after_s"] if e.get("after_s") else "")
        + (", %d분 뒤부터 평균가보다 %g%% 아래면 정리하고 위로 오면 다시 삼(%d번까지)" % (e["vexit"][0], e["vexit"][1], e.get("reent", 0)) if e.get("vexit") else ""),
        e["fit_until"], e.get("note", "")))
    days = [d for d, (_, rows) in raw.items() if d > e["fit_until"] and (not since or d >= since) and not T.broken(rows)]
    if not days:
        print("  아직 그 뒤에 받은 날이 없다.")
        return
    tot, n, cnt = 0.0, 0, [0, 0, 0]
    print("  날짜      그날 등락 | 확률  | 판정 | 손익")
    for d in days:
        rows = raw[d][1]
        vals = {k: v for k, v in (P.get(d) or {}).items() if v is not None}
        p = vals.get(key)
        ret = (rows[-1][1] / rows[0][1] - 1) * 100
        tw = 1.0
        if tiers:
            tw = 0.0
            for cond, wt in tiers:
                try:
                    if eval(cond, {"__builtins__": {}}, vals):
                        tw = wt
                        break
                except (NameError, TypeError):
                    pass
            go = tw > 0
        elif when is not None:
            try:
                go = bool(eval(when, {"__builtins__": {}}, vals))
            except (NameError, TypeError):
                go = False
        else:
            go = p is not None and p >= th
        if not go:
            print("  %s  %+6.2f%% | %s | 쉼   |" % (d, ret, "%.2f" % p if p is not None else " —  "))
            continue
        st_ = e["stop_vol"] * vals["vol5"] if e.get("stop_vol") and "vol5" in vals else stop
        if e.get("stop_cap") and st_:
            st_ = min(st_, e["stop_cap"])
        if plan:
            v5 = vals.get("vol5", 0.0)
            if e.get("stop_cap") and e.get("stop_vol") and v5:
                v5 = min(e["stop_vol"] * v5, e["stop_cap"]) / e["stop_vol"]                # 손절 폭이 한도를 넘지 않게
            v, tr = H.plan_day(rows, v5, after=e.get("after_s", 0), stop_k=e.get("stop_vol", 0),
                               vexit=tuple(e["vexit"]) if e.get("vexit") else None, reent=e.get("reent", 0))
            how = "stop" if any(x["why"] == "손절" for x in tr) else "close"
            c = [len(tr), sum(x["pct"] > 0 for x in tr), sum(x["pct"] < 0 for x in tr)]
        else:
            v, how = H.hold_day(rows, st_, after=e.get("after", 0))
            c = [1, int(v > 0), int(v < 0)]
        cnt = [a_ + b_ for a_, b_ in zip(cnt, c)]
        prev = order[max(0, order.index(d) - 5):order.index(d)]
        w = (min(1.0, size / (sum(rng[x] for x in prev) / len(prev))) if size and len(prev) == 5 else 1.0) * tw
        tot += v * w
        n += 1
        print("  %s  %+6.2f%% | %s | 함   | %+6.2f%%%s%s | 매수 %d · 매도 %d (이익 %d · 손실 %d)" % (
            d, ret, "%.2f" % p if p is not None else " —  ", v * w, " (손절)" if how == "stop" else "", " · 가진 돈의 %.0f%%만" % (w * 100) if w < 1 else "", c[0], c[0], c[1], c[2]))
    print("  처음 보는 날 %d일 중 %d일 거래: 합 %+.2f%% | 매수 %d번 · 매도 %d번 (이익 %d · 손실 %d)" % (len(days), n, tot, cnt[0], cnt[0], cnt[1], cnt[2]))


def ride_entry(e, since):
    """신호 타기 항목: 1분봉 RSI + 거래량 + 수급 신호에 사서 장 끝(또는 꺾일 때)까지."""
    import os
    from . import lab
    from . import ride as RD
    code = e.get("code", "233740")
    data = os.path.join(lab.ROOT, "collect", "data")
    raw = T.load_days(data, code)
    tv = lab.load_bars_tv(os.path.join(data, "kiwoom_min_%s.csv" % code))
    P = json.load(open(e["daily_json"], encoding="utf-8")) if e.get("daily_json") else {}
    when = compile(e["when"], "<when>", "eval") if e.get("when") else None
    kw = {k: e[k] for k in ("ent", "f", "v", "ex", "stop") if k in e}
    p = dict(RD.DEFAULT, **kw)
    print("\n신호 타기 (%s) — %s, 1분봉 RSI가 %g을 위로 넘고 거래량 %g배 · 수급 %g 이상이면 사서 %s. %s까지 보고 정함. %s" % (
        code, "조건 [%s]인 날만" % e["when"] if when else "모든 날", p["ent"], p["v"], p["f"],
        {"close": "장 끝까지", "trail": "고점에서 밀리면 정리", "r50": "RSI 50 아래면 정리", "vwap": "평균가 아래면 정리"}[p["ex"]], e["fit_until"], e.get("note", "")))
    days = [d for d, (_, rows) in raw.items() if d > e["fit_until"] and (not since or d >= since) and not T.broken(rows)]
    if not days:
        print("  아직 그 뒤에 받은 날이 없다.")
        return
    full = [d for d in sorted(tv) if len(tv[d]) >= 300]
    use = full[max(0, full.index(days[0]) - 10 if days[0] in full else len(full) - 10):]       # RSI를 이어 계산하려고 열흘 앞부터
    G = {d: RD.grid(tv[d]) for d in use}
    FE = RD.features(use, G)
    tot, n, cnt = 0.0, 0, [0, 0, 0]
    print("  날짜      그날 등락 | 판정 | 손익")
    for d in days:
        rows = raw[d][1]
        vals = {k: v for k, v in (P.get(d) or {}).items() if v is not None}
        ret = (rows[-1][1] / rows[0][1] - 1) * 100
        go = True
        if when is not None:
            try:
                go = bool(eval(when, {"__builtins__": {}}, vals))
            except (NameError, TypeError):
                go = False
        if d not in FE:
            print("  %s  %+6.2f%% | 1분봉 파일에 그날이 없다(collect/kiwoom_minute.py를 다시 돌린다)" % (d, ret))
            continue
        if not go:
            print("  %s  %+6.2f%% | 쉼   |" % (d, ret))
            continue
        tr = RD.ride_ticks(rows, G[d], FE[d], vals.get("vol5", 5.0), tv[d][0][0], **p)
        if not tr:
            print("  %s  %+6.2f%% | 신호 없음 |" % (d, ret))
            continue
        v = sum(x["pct"] for x in tr)
        c = [len(tr), sum(x["pct"] > 0 for x in tr), sum(x["pct"] < 0 for x in tr)]
        cnt = [a_ + b_ for a_, b_ in zip(cnt, c)]
        tot += v
        n += 1
        print("  %s  %+6.2f%% | 함   | %+6.2f%% | 매수 %d · 매도 %d (이익 %d · 손실 %d) %s" % (
            d, ret, v, c[0], c[0], c[1], c[2], " / ".join("%06d %d → %06d %d" % (x["buy_t"], x["buy"], x["sell_t"], x["sell"]) for x in tr)))
    print("  처음 보는 날 %d일 중 %d일 거래: 합 %+.2f%% | 매수 %d번 · 매도 %d번 (이익 %d · 손실 %d)" % (len(days), n, tot, cnt[0], cnt[0], cnt[1], cnt[2]))


def dip_entry(e, since):
    """과매도 분할매매 항목: 1분봉으로 계산한다(체결은 다음 1분봉 시가에 한 칸 불리하게, 남은 것은 마지막 체결가보다 한 칸 아래)."""
    import os
    from . import lab
    from . import ride as RD
    from . import rsi_dip as DP
    code = e.get("code", "233740")
    data = os.path.join(lab.ROOT, "collect", "data")
    raw = T.load_days(data, code)
    tv = lab.load_bars_tv(os.path.join(data, "kiwoom_min_%s.csv" % code))
    P = json.load(open(e["daily_json"], encoding="utf-8")) if e.get("daily_json") else {}
    when = compile(e["when"], "<when>", "eval") if e.get("when") else None
    kw = dict(e.get("set") or {})
    print("\n과매도 분할매매 (%s) — %s, 설정 %s. %s까지 보고 정함. %s" % (code, "조건 [%s]인 날만" % e["when"] if when else "모든 날", kw or "원안", e["fit_until"], e.get("note", "")))
    days = [d for d, (_, rows) in raw.items() if d > e["fit_until"] and (not since or d >= since) and not T.broken(rows)]
    if not days:
        print("  아직 그 뒤에 받은 날이 없다.")
        return
    full = [d for d in sorted(tv) if len(tv[d]) >= 300]
    use = full[max(0, full.index(days[0]) - 10 if days[0] in full else len(full) - 10):]
    G = {d: RD.grid(tv[d]) for d in use}
    FE = RD.features(use, G)
    slow = {d: v[0] for d, v in RD.features(use, G, n=70).items()}
    tot, n, cnt = 0.0, 0, [0, 0, 0, 0]
    print("  날짜      그날 등락 | 손익")
    for d in days:
        rows = raw[d][1]
        vals = {k: v for k, v in (P.get(d) or {}).items() if v is not None}
        ret = (rows[-1][1] / rows[0][1] - 1) * 100
        if d not in FE:
            print("  %s  %+6.2f%% | 1분봉 파일에 그날이 없다(collect/kiwoom_minute.py를 다시 돌린다)" % (d, ret))
            continue
        go = True
        if when is not None:
            try:
                go = bool(eval(when, {"__builtins__": {}}, vals))
            except (NameError, TypeError):
                go = False
        if not go:
            print("  %s  %+6.2f%% | 쉼" % (d, ret))
            continue
        r = DP.dip_day(G[d], FE[d], rows[-1][1] - H.TICK, vals.get("vol5", 5.0), slow_rsi=slow[d], **kw)
        if not r["buys"]:
            print("  %s  %+6.2f%% | 과매도 없음" % (d, ret))
            continue
        tot += r["pct"]
        n += 1
        cnt = [a_ + b_ for a_, b_ in zip(cnt, (r["buys"], r["sells"], r["wins"], r["losses"]))]
        print("  %s  %+6.2f%% | %+6.2f%% | 매수 %d · 매도 %d (이익 %d · 손실 %d)%s" % (d, ret, r["pct"], r["buys"], r["sells"], r["wins"], r["losses"], " · 손절 %d번" % r["stops"] if r["stops"] else ""))
    print("  처음 보는 날 %d일 중 %d일 거래: 합 %+.2f%% | 매수 %d번 · 매도 %d번 (이익 %d · 손실 %d)" % (len(days), n, tot, cnt[0], cnt[1], cnt[2], cnt[3]))


def main():
    ap = argparse.ArgumentParser(description="규칙을 만든 뒤의 날에만 대입한 성적")
    ap.add_argument("--file", default="rules/ledger.json")
    ap.add_argument("--from", dest="since", default=None)
    a = ap.parse_args()
    led = json.load(open(a.file, encoding="utf-8"))
    books = {}
    for e in led["entries"]:
        if e.get("type") == "hold":
            hold_entry(e, a.since)
            continue
        if e.get("type") == "ride":
            ride_entry(e, a.since)
            continue
        if e.get("type") == "dip":
            dip_entry(e, a.since)
            continue
        code, q = e.get("code", "122630"), e.get("queue", 0)
        dj = e.get("daily_json")
        if (code, dj) not in books:
            books[(code, dj)] = R.Book(code=code, extra=json.load(open(dj, encoding="utf-8")) if dj else None)
        book = books[(code, dj)]
        idx = [i for i, n in enumerate(book.names) if n > e["fit_until"] and (not a.since or n >= a.since)]
        rules = R.load_rules(e["file"])
        kws = [("보수적", {"cons": True})] + ([("줄 서기", {"queue": q})] if q else []) + [("낙관적", {"cons": False})]
        print("\n%s (%s%s) — %s까지 보고 만든 규칙. %s" % (e["file"], code, ", 줄 서기 %d주" % q if q else "", e["fit_until"], e.get("note", "")))
        if not idx:
            print("  아직 그 뒤에 받은 날이 없다.")
            continue
        res = [dict(book.run(rules, idx, **kw)) for _, kw in kws]
        main_ = res[1] if q else res[0]
        print("  날짜      그날 등락 | 손익(%s) | 매수  익절  정리  남은 것" % " / ".join(n for n, _ in kws))
        for i in idx:
            n = book.names[i]
            m = main_[n]
            print("  %s  %+6.2f%% | %s | %5d %5d %4d %4d" % (n, book.ret[i], " / ".join("%+6.2f%%" % r[n]["pct"] for r in res), m["buys"], m["wins"], m["cuts"], m["left"]))
        vs = [[r[book.names[i]]["pct"] for i in idx] for r in res]
        print("  처음 보는 날 %d일: 합 %s · 이익 난 날 %s · 가장 나쁜 날 %+.2f%%" % (
            len(idx), " / ".join("%+.2f%%" % sum(v) for v in vs), " / ".join(str(sum(x > 0 for x in v)) for v in vs), min(vs[0])))


if __name__ == "__main__":
    main()
