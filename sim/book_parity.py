#!/usr/bin/env python3
"""가상 계좌 장부(live/book.py)가 백테스트(sim/day_strats/t5_final.py)와 같은 규칙으로 도는지 지난 날 전부로 맞댄다(팀 8, 2026-12-23).
주문 없음 · 키움에 붙지 않음 · 인터넷 없음 · numpy 없이 약 30초. 장부나 추천 구성을 고친 뒤에 돌린다.

  python3 -m sim.book_parity                         요약 + 검사(어긋나면 끝낼 때 1)
  python3 -m sim.book_parity --cap 1000000           처음 돈을 바꿔서(주 단위의 영향)
  python3 -m sim.book_parity --stop-days 20260304    그날 장중에 끊김(새 매수 금지)이 있었다고 보고(그날 내내 막힘 = 지금 코드의 끊김 · 값 튐 · STOP)
  python3 -m sim.book_parity --stop-days 20260304 --until 1230   끊김이 12:30에 풀린다고 보고(장부가 stop_buys(까닭, 시각)을 받을 때만)
  python3 -m sim.book_parity --days                  백테스트와 0.05%p 넘게 다른 날의 목록과 까닭

하는 일
  ① 날마다 장부에 일봉을 흘려 넣는다(feed_day: 실시간 프로그램 live/shadow.py가 장부를 부르는 순서 그대로, 시각은 꾸민 것).
     전날 종가 · 넣는 돈의 비율은 실시간과 같은 파일 · 같은 식(collect/data/long, RT.vol_weights(live_open=1.0)), 밤 판정 재료는 book.night_inputs,
     판정은 백테스트의 판정(t5_final.judge), 낮에 사는 값은 백테스트가 가정한 9시 1분 값(units의 px), 15:19의 지수 · 값은 일봉 종가로 대신한다.
  ② 장부의 규칙을 '주 단위 없이 비율로' 다시 짠 계산(model)을 두고, 스위치 다섯을 하나씩 백테스트 쪽으로 돌린다.
       T 때    밤에 산 것을 그날 끝에 든 돈(산 값 + 비용)으로 잡는다 — 백테스트는 밤의 사는 비용이 판 날의 손익에 잡힌다. 장부는 종가로 잡고 수수료는 산 날 빠진다
       S 값    밤 매수 값 = 종가 × (1 + 호가 반 칸 + 0.05%)(시험대 비용). 장부는 종가 단일가 그대로
       R 겹침  낮과 밤이 겹친 날 낮 몫을 다 팔고 밤 몫을 다시 산다. 장부는 밤 몫만큼 팔지 않고 든다
       B 크기  밤에 넣는 돈 = 비율 × 다 판 뒤의 계좌. 장부는 비율 × 15:19의 평가(팔기 전) ÷ 15:19의 값으로 수량을 정한다
       C CD    퇴직연금의 30%가 CD금리 ETF의 값대로 움직인다. 장부는 30%를 그대로 둔다(이자 0)
  검사(--check가 기본)
     가) 스위치를 모두 돌린 model = t5_final.daily(끝자리까지)            → 차이의 목록이 빠짐없다
     나) 장부(아주 큰 돈) = model(장부 방식)                               → 장부에 목록 밖의 규칙이 없다(설명되지 않는 차이 0)
     다) 낮에 산 날 · 밤 · 넣는 돈의 비율이 날마다 백테스트와 같다
"""
import argparse
import bisect
import csv
import itertools
import json
import os
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "sim", "day_strats")]
from live import book as BOOK          # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
KINDS = {"gen": dict(nf=0.5), "pen": dict(rest=False)}               # 백테스트의 바탕: daily("gen", nf=0.5) · daily("pen", rest=False)
SW = {"T": "때(밤 비용을 판 날에)", "S": "밤 매수 값(+ 반 칸 + 0.05%)", "R": "겹친 날 팔고 다시 삼", "B": "밤 크기의 바탕", "C": "CD 30%의 이자"}
HUGE = 10_000_000_000_000                                             # 주 단위가 보이지 않는 처음 돈


def sec(h, m, s=0):
    return h * 3600 + m * 60 + s


def tick(p):
    return 1.0 if p < 2000 else 5.0


def half(p):
    return 0.5 * tick(p) / p * 100


class MemBook(BOOK.Book):
    """장부 그대로. 파일 대신 글(JSON)로 상태를 넘긴다 — 날마다 새 Book을 만들어 '다시 읽는' 길을 그대로 지난다."""
    STORE = {}

    def _load(self):
        s = MemBook.STORE.get(self.path)
        return json.loads(s) if s else None

    def save(self):
        pass                                                          # 하루 끝에 한 번 keep()으로 남긴다(장부는 하루 안에서 파일을 다시 읽지 않는다)

    def keep(self):
        MemBook.STORE[self.path] = json.dumps(self.s, ensure_ascii=False)


def feed_day(bk, q, go, kq_close, low=True, stop=None, until=None):
    """하루치 사건을 장부에 넣는다. q: {종목: (시가, 저가, 종가, 9시 1분에 사는 값)}, kq_close: 15:19의 코스닥 지수(없으면 None), stop: 장중에 stop_buys를 부를 까닭, until: 그 금지가 풀리는 시각(초)"""
    bk.on_clock(sec(8, 50))                                           # 밤에 산 것의 시가 단일가 매도 주문
    for c, (o, lo, cl, px) in q.items():
        bk.on_open(c, sec(9, 0), o, True)
        bk.on_tick(c, sec(9, 0), o, px, None)
    bk.on_clock(sec(9, 0, 30))
    bk.on_decision(bool(go), "book_parity", sec(9, 0, 59), sec(9, 0))
    for c, (o, lo, cl, px) in q.items():
        bk.on_tick(c, sec(9, 1), px, px, None)                        # 낮 매수 체결
    bk.on_clock(sec(9, 1))
    if low:
        for c, (o, lo, cl, px) in q.items():
            bk.on_tick(c, sec(12, 0), lo, None, None)                 # 하루 손실 한도 검사(저가가 산 뒤에 났다고 보는 보수적 가정)
        bk.on_clock(sec(12, 0))
    if stop:
        bk.stop_buys(stop, until) if until else bk.stop_buys(stop)
    if kq_close:
        bk.on_index("kq", sec(15, 19), kq_close)
    for c, (o, lo, cl, px) in q.items():
        bk.on_tick(c, sec(15, 19), cl, None, None)
    bk.on_clock(sec(15, 19))                                          # 밤 B 판정
    bk.on_clock(sec(15, 20))                                          # 낮 몫의 종가 단일가 매도 주문
    for c, (o, lo, cl, px) in q.items():
        bk.on_close(c, sec(15, 30), cl)
    bk.on_clock(sec(15, 40))
    return bk.finish()


def model(kind, days, U, B, M, sw=""):
    """장부의 규칙을 비율로(처음 돈 1). U[날] = {go, nb, vw, px}, B[날] = (시, 고, 저, 종), M[날] = CD의 (전날 종가 → 시가, 시가 → 종가). sw: 백테스트 쪽으로 돌릴 스위치 글자들"""
    c, f = BOOK.SETUPS[kind], BOOK.FEE
    cash, keep, nq, E0, out = 1 - c["keep"], c["keep"], 0.0, 1.0, {}
    for n, d in enumerate(days):
        u, (O, _, _, Cl) = U[d], B[d]
        m1, m2 = M.get(d, (0.0, 0.0)) if "C" in sw else (0.0, 0.0)
        keep *= 1 + m1
        if n == 0 and "C" in sw and c["keep"]:
            keep = c["keep"] * (1 - f)
        cash += nq * O * (1 - f)                                      # 밤에 산 것을 시가 단일가에 판다
        nq = ncost = q = 0.0
        if u["go"]:                                                   # 낮: 넣는 돈 = min(비율, 한도) × (현금 + 따로 둔 30%), 현금을 넘지 않게
            z = min(min(c["cap"], c["day"] * u["vw"]) * (cash + keep), cash)
            q = z / (u["px"] * (1 + f))
            cash -= z
        keep *= 1 + m2
        if u["nb"]:
            wn = min(c["cap"], c["night"] * u["vw"])
            Cb = Cl * (1 + (half(Cl) + 0.05) / 100) if "S" in sw else Cl
            want = wn * (cash + keep + q * Cl * (1 - f)) / (Cb * (1 + f)) if "B" in sw else wn * (cash + keep + q * Cl) / (Cl * (1 + f))
            kq = 0.0 if "R" in sw else min(want, q)
            cash += (q - kq) * Cl * (1 - f)
            buy = min(want - kq, cash / (Cb * (1 + f)))
            cash -= buy * Cb * (1 + f)
            nq, ncost = kq + buy, kq * Cl + buy * Cb * (1 + f)
        else:
            cash += q * Cl * (1 - f)
        E = cash + keep + (ncost if "T" in sw else nq * Cl)
        out[d] = (E / E0 - 1) * 100
        E0 = E
    return out


# ---------------------------------------------------------------- 지난 날 전부
def inputs(a, b):
    os.environ.setdefault("T5_ROLE", "verify")                        # t5lib은 이 값이 없으면 2025-06까지만 돌려준다
    from sim import rethink as RT
    from sim import t5lib as T
    from live.shadow import daily_of
    import t5_final as F
    I = {"U": {k: F.units(F.CONF[k]["code"], 1.0) for k in KINDS}, "J": F.judge(), "R": {k: F.daily(k, a, b, **o) for k, o in KINDS.items()}, "M": F.cd_moves(),
         "B": {c: {r[0]: r[1:5] for r in T.etfday(c)} for c in ("233740", "229200")}, "L": {c: daily_of(c) for c in ("233740", "229200")}, "RT": RT}
    I["Ls"] = {c: sorted(I["L"][c]) for c in I["L"]}
    for n in ("KOSDAQ", "VIX"):
        with open(os.path.join(DATA, "long", n + ".csv"), encoding="utf-8") as f:
            I[n] = {r["date"]: tuple(float(r[k]) for k in "ohlc") for r in csv.DictReader(f)}
    I["days"] = [d for d in sorted(I["R"]["gen"]) if a <= d <= b]
    assert I["days"] == [d for d in sorted(I["R"]["pen"]) if a <= d <= b], "두 계좌의 달력이 다름"
    return I


def live_weight(I, c, day):
    """실시간과 같은 식: RT.vol_weights([day], 어제까지의 일봉, live_open=1.0)[0]. 그해의 세 해 앞부터만 넘긴다(값은 같고 빠르다)."""
    ds = I["Ls"][c]
    j, i = bisect.bisect_left(ds, day), bisect.bisect_left(ds, str(int(day[:4]) - 3) + "0101")
    return (I["RT"].vol_weights([day], {q: I["L"][c][q] for q in ds[i:j]}, live_open=1.0) or [None])[0]


def run_book(I, cap, low=True, stop_days=(), tag="base", until=None):
    kqs, vxs = sorted(I["KOSDAQ"]), sorted(I["VIX"])
    path = "mem:" + tag
    MemBook.STORE.pop(path, None)
    rows, alerts, bk = [], [], None
    for d in I["days"]:
        ev = []
        w = {c: live_weight(I, c, d) for c in I["L"]}
        jk, jv = bisect.bisect_left(kqs, d), bisect.bisect_left(vxs, d)
        night = BOOK.night_inputs({q: I["KOSDAQ"][q] for q in kqs[max(0, jk - 8):jk]}, {q: I["VIX"][q] for q in vxs[max(0, jv - 3):jv]}, d, None)

        def prev_close(c, d=d):
            j = bisect.bisect_left(I["Ls"][c], d)
            return I["L"][c][I["Ls"][c][j - 1]][3] if j else None
        bk = MemBook(path, d, cap, prev_close=prev_close, weight=lambda c: w[c], night=night, note=lambda kind, t, **kw: ev.append((kind, t, kw)))
        eq0 = {k: bk.s["acc"][k]["eq0"] for k in KINDS}
        q = {BOOK.SETUPS[k]["code"]: (I["B"][BOOK.SETUPS[k]["code"]][d][0], I["B"][BOOK.SETUPS[k]["code"]][d][2], I["B"][BOOK.SETUPS[k]["code"]][d][3], I["U"][k][d]["px"]) for k in KINDS}
        feed_day(bk, q, I["J"].get(d, False), I["KOSDAQ"][d][3] if d in I["KOSDAQ"] else None, low, "체결 1800초 끊김 233740" if d in stop_days else None, until)
        bk.keep()
        row = {"d": d, "night": (bk.s["night"] or {}).get("go")}
        for k in KINDS:
            acc, c = bk.s["acc"][k], BOOK.SETUPS[k]["code"]
            od = acc["orders"]
            db, sl = od.get(d + ":day:buy"), od.get(d + ":day:sell")
            row[k] = {"ret": (bk._eq(acc) / eq0[k] - 1) * 100, "eq": bk._eq(acc), "bt": I["R"][k][d], "w": w[c], "vw": I["U"][k][d]["vw"], "bt_go": I["U"][k][d]["go"], "bt_nb": I["U"][k][d]["nb"],
                      "day_q": db.get("filled", 0) if db and db["st"] == "done" else 0, "night_q": acc["legs"].get("night", {}).get("qty", 0), "kept": (sl or {}).get("keep", 0),
                      "low": acc["low"], "halted": acc["halted"], "warned": acc["warned"]}
        rows.append(row)
        alerts += [(d, kw.get("msg")) for kind, t, kw in ev if kind == "book_alert"]
    fin = {k: {"trades": len(bk.s["acc"][k]["trades"]), "won": sum(x["won"] for x in bk.s["acc"][k]["trades"]), "eq": bk._eq(bk.s["acc"][k])} for k in KINDS}
    return {"cap": cap, "rows": rows, "alerts": alerts, "final": fin}


def comp(v):
    e = 1.0
    for r in v:
        e *= 1 + r / 100
    return (e - 1) * 100


def mdd(v):
    e = pk = 1.0
    m = 0.0
    for r in v:
        e *= 1 + r / 100
        pk = max(pk, e)
        m = min(m, e / pk - 1)
    return m * 100


def report(I, out, huge, show_days=False):
    """화면에 찍고, 검사에서 어긋난 것의 목록을 돌려준다."""
    days, bad = I["days"], []
    print("기간 %s ~ %s · %d거래일 · 처음 돈 %s원" % (days[0], days[-1], len(days), format(out["cap"], ",")))
    for k, o in KINDS.items():
        code = BOOK.SETUPS[k]["code"]
        U, B = I["U"][k], I["B"][code]
        bt = [I["R"][k][d] for d in days]
        bk, hg = [r[k]["ret"] for r in out["rows"]], [r[k]["ret"] for r in huge["rows"]]
        tot = {s: comp(model(k, days, U, B, I["M"], s).values()) for s in ("".join(x) for n in range(6) for x in itertools.combinations("TSRBC", n))}
        m0, mall = model(k, days, U, B, I["M"], ""), model(k, days, U, B, I["M"], "TSRBC")
        e1, e2 = max(abs(mall[d] - x) for d, x in zip(days, bt)), max(abs(m0[d] - x) for d, x in zip(days, hg))
        df = [x - y for x, y in zip(bk, bt)]
        ad = sorted(abs(x) for x in df)
        n = len(ad)
        rows = out["rows"]
        print("\n[%s %s] 백테스트 %+.2f%%(폭 %.2f) · 장부 %+.2f%%(폭 %.2f) · 차 %+.2f%%p · 장부 끝 돈 %s원" % (k, code, comp(bt), mdd(bt), comp(bk), mdd(bk), comp(bk) - comp(bt), format(round(rows[-1][k]["eq"]), ",")))
        print("   날마다 |장부 − 백테스트| 가운데 %.4f · 90%% %.4f · 99%% %.4f · 가장 큰 %.4f%%p · 0.05%%p 넘는 날 %d" % (ad[n // 2], ad[int(n * 0.9)], ad[int(n * 0.99)], ad[-1], sum(x > 0.05 for x in ad)))
        print("   가) 스위치를 모두 돌린 계산 − 백테스트: 가장 큰 %.2e%%p   나) 장부(아주 큰 돈) − 비율로 짠 장부 방식 = 설명되지 않는 차: 가장 큰 %.2e%%p" % (e1, e2))
        print("   주 단위: 장부(이 돈) %+.3f%% 대 장부(아주 큰 돈) %+.3f%% → %+.3f%%p" % (comp(bk), comp(hg), comp(bk) - comp(hg)))
        print("   5년 합의 차 %+.3f%%p(장부 방식 %+.3f − 백테스트 %+.3f)을 가르면:" % (tot[""] - tot["TSRBC"], tot[""], tot["TSRBC"]))
        for s in "TSRBC":
            print("      %s %-24s 장부 쪽에서 이것만 백테스트처럼 %+8.3f%%p ~ 백테스트 쪽에서 이것만 장부처럼 %+8.3f%%p" % (s, SW[s], tot[s] - tot[""], tot["TSRBC".replace(s, "")] - tot["TSRBC"]))
        dq, nq = sum(1 for r in rows if r[k]["day_q"] > 0), sum(1 for r in rows if r[k]["night_q"])
        bq, bn = sum(1 for r in rows if r[k]["bt_go"]), sum(1 for r in rows if r[k]["bt_nb"])
        wd = [r["d"] for r in rows if r[k]["w"] is None or abs(r[k]["w"] - r[k]["vw"]) > 1e-12]
        nd = [r["d"] for r in rows if bool(r[k]["night_q"]) != bool(r[k]["bt_nb"])]
        print("   다) 낮에 산 날 %d(백테스트 %d) · 밤 %d(백테스트 %d, 다른 날 %s) · 겹친 날 %d · 넣는 돈의 비율이 다른 날 %d" % (dq, bq, nq, bn, nd[:6], sum(1 for r in rows if r[k]["kept"]), len(wd)))
        print("   하루 손실 한도: 저가 기준 가장 낮았던 평가 %.2f%% · −10%% 알림 %d날 · −20%% %d날 | 거래 기록 %d건의 손익 합 − 계좌 변화 = %s원" % (
            min(r[k]["low"] for r in rows), sum(1 for r in rows if r[k]["warned"]), sum(1 for r in rows if r[k]["halted"]), out["final"][k]["trades"], format(round(out["final"][k]["won"] - (out["final"][k]["eq"] - out["cap"])), ",")))
        if e1 > 1e-7:
            bad.append("%s 가) 스위치를 모두 돌린 계산이 백테스트와 다름(%.2e%%p) — 백테스트의 규칙이 바뀌었다. model의 스위치를 고친다" % (k, e1))
        if e2 > 1e-5:
            bad.append("%s 나) 장부가 비율로 짠 장부 방식과 다름(%.2e%%p) — 장부에 목록 밖의 규칙이 생겼다" % (k, e2))
        if not out.get("stopped") and (dq != bq or nd or wd):
            bad.append("%s 다) 낮 %d/%d · 밤이 다른 날 %d · 비율이 다른 날 %d" % (k, dq, bq, len(nd), len(wd)))
        if show_days:
            seq = ["", "T", "TS", "TSR", "TSRB", "TSRBC"]
            ms = [model(k, days, U, B, I["M"], s) for s in seq]
            print("   0.05%p 넘게 다른 날(차 = 때 · 값 · 겹침 · 크기 · CD · 주 단위):")
            for i, d in enumerate(days):
                if abs(df[i]) > 0.05:
                    print("      %s 장부 %+.4f · 백테스트 %+.4f · 차 %+.4f = %s · 주 단위 %+.4f" % (d, bk[i], bt[i], df[i], " · ".join("%+.4f" % (ms[j][d] - ms[j + 1][d]) for j in range(5)), bk[i] - hg[i]))
    kinds = {}
    for d, m in out["alerts"]:
        kinds[m[:40]] = kinds.get(m[:40], 0) + 1
    print("\n장부가 낸 알림 %d건 %s" % (len(out["alerts"]), kinds or ""))
    return bad


def main():
    ap = argparse.ArgumentParser(description="장부 대 백테스트 맞대기")
    ap.add_argument("--cap", type=int, default=10_000_000)
    ap.add_argument("--a", default="20220101")
    ap.add_argument("--b", default="20261221")
    ap.add_argument("--no-low", action="store_true", help="저가를 넣지 않는다(하루 손실 한도 검사를 뺀다)")
    ap.add_argument("--stop-days", default="", help="쉼표로 나눈 날: 그날 장중에 끊김(새 매수 금지)이 있었다고 본다")
    ap.add_argument("--until", default="", help="--stop-days의 금지가 풀리는 시각 HHMM(없으면 그날 내내)")
    ap.add_argument("--days", action="store_true")
    ap.add_argument("--json", help="날마다의 값을 이 파일에")
    a = ap.parse_args()
    I = inputs(a.a, a.b)
    stop = set(x for x in a.stop_days.split(",") if x)
    until = sec(int(a.until[:2]), int(a.until[2:4])) if a.until else None
    out = run_book(I, a.cap, not a.no_low, stop, "base", until)
    out["stopped"] = bool(stop) and until is None
    huge = out if a.cap >= HUGE else run_book(I, HUGE, not a.no_low, stop, "huge", until)
    bad = report(I, out, huge, a.days)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
    print("\n검사: " + ("통과(가 · 나 · 다)" if not bad else "어긋남\n   " + "\n   ".join(bad)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
