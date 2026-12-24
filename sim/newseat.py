#!/usr/bin/env python3
"""새 자리 지켜보기(§4-54 · §4-55, 팀 4 · 팀 5에서 남은 것) — 주문 없음. 장 뒤에 받아 둔 자료로 새 날만 센다.

  밤 B   코스닥 지수가 직전 5일 하루 폭의 0.8배 넘게 빠지고 앞선 미국 VIX ≥ 20 → 장 끝에 사서 다음 날 시가에(지금 추천에 들어 있음)
  밤 U   B가 아닌 밤, 미국 S&P500 · 나스닥100 가운데 하나라도 RSI(2) < 20이고 코스피가 그날 범위의 아래쪽 20%에서 끝남 → 같은 방법
         2003 ~ 2021년 KODEX 200 실제 일봉에서는 144번 평균 -0.02%로 효과가 없었다. 최근(2022 ~)에만 통했다.
  오후   12 · 13 · 14 · 15시에 2차전지 셋(305720 · 305540 · 364980)의 전일비 ÷ 직전 5일 하루 폭의 가운데 값 ≥ 0.3 → 462330을 사서 종가 단일가에
         분봉이 2025년부터라 최근 두 해만 확인했다. 1시간봉으로 다시 보니 2024년에는 이익이 없었다(§4-55).
  장 끝 20분   호가 간격이 좁은 테마 ETF 일곱을 15:10에 사서 종가 단일가에(§4-55 j1). 비용 = 0.35 × 간격 + 0.03%
  연말 창   폐장 이틀 앞 종가 → 새해 둘째 거래일 종가(§4-55 g1). 1년에 한 번, 이번은 2026-12-28 → 2027-01-05로 예상

판정은 15:19의 지수 값(실제로 살 수 있는 때)과 종가 값을 둘 다 낸다. 산 값: 밤 = 종가 단일가(가상 장부 live/book.py와 같은 체결. 15:19에 판정해 단일가에 주문),
오후 = 그 시각 바로 앞 1분봉 종가 + max(한 칸, 0.05%). 밤은 시험대 비용(종가 + 반 칸 + 0.05%, sim/day_eval.py)으로 샀을 때의 값도 같이 내고, '그만두는 선'은 그 값으로 본다.
단일가 앞 접속매매 값(15:18 봉 + 한 칸)과 그림자 매매 원본(collect/data/shadow/live_record_<날>.jsonl)의 그때 매도호가는 견주는 값으로만 남긴다. 수수료 각 0.015%.
늦게 닫는 날(수능일 16:30 마감)은 한 시간 늦춰 16:19에 판정한다. 5일 폭은 (고가 − 저가) ÷ 그날 시가(시험대 · 장부와 같음).
2026-12-23(첫 새 날의 장이 끝나기 전)에 산 값을 15:18 봉 + 한 칸에서 종가 단일가로 바꿨다(§4-59). 그 앞에 센 새 날은 없다.

  python3 -m sim.newseat                     2026-12-22 뒤의 새 날
  python3 -m sim.newseat --after 20260930 --brief    지난 날로 계산이 맞는지 보기(새 날이 아님)
"""
import argparse
import bisect
import csv
import datetime as dt
import json
import os
import statistics as st

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "collect", "data")
FIT_UNTIL = "20261222"
BAT, BUY_BAT, HOURS, Z = ("305720", "305540", "364980"), "462330", ("1200", "1300", "1400", "1500"), 0.3
FEE = 0.00015
BENCH_EXTRA = 0.0005                                       # 시험대가 종가 매수에 더 얹는 비용(반 칸과 함께, sim/day_eval.py의 CLOSE_EXTRA)
EOD = {"091160": .034, "139260": .042, "395160": .038, "396500": .031, "487240": .050, "498400": .042, "445290": .057}     # 장 끝 20분: 종목별 호가 간격 %(2026-12-21 실측)
NEED = {"B": (33, 0.42), "오후": (46, 0.18)}               # 판단에 필요한 수와 그만두는 선(한 번 평균 %, §4-55). 이 수가 쌓이기 전에는 좋아도 나빠도 판단하지 않는다


def tick(p):
    return 1 if p < 2000 else 5


def daily(name):
    with open(os.path.join(DATA, "long", name + ".csv"), encoding="utf-8") as f:
        return {r["date"]: tuple(float(r[k] or 0) for k in "ohlc") for r in csv.DictReader(f)}


def bars(name, start):
    """1분봉 {날: [(hhmm, 시, 고, 저, 종)]}. 15:35(장 뒤 종가 거래)는 뺀다."""
    out = {}
    with open(os.path.join(DATA, "kiwoom_%s.csv" % name), encoding="utf-8") as f:
        next(f)
        for l in f:
            if l[:8] < start:
                continue
            p = l.rstrip().split(",")
            out.setdefault(p[0][:8], []).append((p[0][8:12],) + tuple(float(x) for x in p[1:5]))
    return out


def rsi2(D):
    ks = sorted(D)
    out, u, d = {}, 0.0, 0.0
    for i, k in enumerate(ks):
        if i == 0:
            out[k] = 50.0
            continue
        x = D[k][3] - D[ks[i - 1]][3]
        u, d = (u + max(x, 0)) / 2, (d + max(-x, 0)) / 2
        out[k] = 100 * u / (u + d) if u + d else 50.0
    return ks, out


def before(ks, day):
    j = bisect.bisect_left(ks, day) - 1
    return ks[j] if j >= 0 else None


def asks(day, wants):
    """그림자 매매 원본에서 (종목, 시각) 뒤 60초 안의 첫 매도호가. wants = [(종목, 'HHMMSS')]"""
    p, out = os.path.join(DATA, "shadow", "live_record_%s.jsonl" % day), {}
    if not os.path.exists(p):
        return out
    codes = {c for c, _ in wants}
    with open(p, encoding="utf-8", errors="replace") as f:
        for l in f:
            if '"0B"' not in l or not any(c in l for c in codes):
                continue
            try:
                e = json.loads(l)
            except ValueError:
                continue
            for x in e.get("data") or []:
                v, c, = x.get("values") or {}, str(x.get("item") or "")[:6]
                t = str(v.get("20") or "")
                if x.get("type") != "0B" or c not in codes or not t.isdigit() or not v.get("27"):
                    continue
                for w in wants:
                    if w[0] == c and w not in out and w[1] <= t <= "%06d" % (int(w[1]) + 100):
                        out[w] = abs(float(v["27"]))
    return out


def nights(after, codes=("233740", "229200")):
    kq, ks = daily("KOSDAQ"), daily("KOSPI")
    us = [rsi2(daily(n)) for n in ("SPX", "NDX")]
    vix = daily("VIX")
    vk, kd = sorted(vix), sorted(kq)
    start = kd[max(0, bisect.bisect_right(kd, after) - 2)]
    iq, ik = bars("idxmin_101", start), bars("idxmin_001", start)
    E, M = {c: daily(c) for c in codes}, {c: bars("min_" + c, start) for c in codes}
    rows, stale = [], []
    for d in kd:
        if d <= after or d not in ks:
            continue
        j = kd.index(d)
        rng = st.mean((kq[k][1] - kq[k][2]) / kq[k][0] for k in kd[j - 5:j])                # (고가 − 저가) ÷ 그날 시가: 시험대 · 장부와 같게
        r_us = min(o[before(k, d)] for k, o in us)
        vx = vix[before(vk, d)][3]
        us_day = min([before(vk, d)] + [before(k, d) for k, _ in us])
        if (dt.date(int(d[:4]), int(d[4:6]), int(d[6:])) - dt.date(int(us_day[:4]), int(us_day[4:6]), int(us_day[6:]))).days > 5:   # 미국 자료를 못 받은 채 옛 값으로 판정하지 않는다(연휴 가장 길 때 5일)
            stale.append("%s(미국 자료가 %s까지)" % (d, us_day))
            continue

        def judge(q_last, k3):
            hi, lo, c = k3
            b = q_last / kq[kd[j - 1]][3] - 1 < -0.8 * rng and vx >= 20
            clv = (c - lo) / (hi - lo) if hi > lo else 0.5
            return "B" if b else "U" if r_us < 20 and clv < 0.2 else "", clv
        end, clv = judge(kq[d][3], (ks[d][1], ks[d][2], ks[d][3]))
        live = None                                                       # 15:19의 값(지수 분봉은 100배)
        late = any(x[0] >= "1600" for x in iq.get(d, [])[-3:])            # 늦게 닫는 날(수능일 16:30)은 한 시간 늦춘다
        cut = "1618" if late else "1518"
        a, b = [x for x in iq.get(d, []) if x[0] <= cut], [x for x in ik.get(d, []) if x[0] <= cut]
        if len(a) > 300 and len(b) > 300:
            live, _ = judge(a[-1][4] / 100, (max(x[2] for x in b) / 100, min(x[3] for x in b) / 100, b[-1][4] / 100))
        row = {"day": d, "end": end, "live": live, "us_rsi2": round(r_us, 1), "vix": round(vx, 1), "clv": round(clv, 2), "legs": {}}
        if end or live:
            nx = kd[j + 1] if j + 1 < len(kd) else None
            at = cut[:2] + "1900"
            ask = asks(d, [(c, at) for c in codes])
            for c in codes:
                m = [x for x in M[c].get(d, []) if x[0] <= cut]
                auc = [x for x in M[c].get(d, []) if x[0] == ("1630" if late else "1530")]
                p = E[c][d][3] if d in E[c] and E[c][d][3] else auc[-1][4] if auc else None      # 종가 단일가(일봉 종가, 아직 없으면 단일가 봉)
                if not p:
                    continue
                leg = {"buy": p, "pre": m[-1][4] + tick(m[-1][4]) if m else None, "ask": ask.get((c, at)), "next_open": E[c][nx][0] if nx in E[c] else None}
                if leg["next_open"]:
                    leg["ret"] = (leg["next_open"] * (1 - FEE) / (p * (1 + FEE)) - 1) * 100
                    leg["ret_b"] = (leg["next_open"] * (1 - FEE) / ((p + tick(p) / 2) * (1 + BENCH_EXTRA) * (1 + FEE)) - 1) * 100
                    if leg["pre"]:
                        leg["ret_pre"] = (leg["next_open"] * (1 - FEE) / (leg["pre"] * (1 + FEE)) - 1) * 100
                row["legs"][c] = leg
        rows.append(row)
    if stale:
        print("!! 밤 판정 못 함 — 미국 자료가 오래됨: " + ", ".join(stale))
    return rows


def afternoons(after):
    lo = str(int(after[:4]) - (after[4:6] == "01")) + ("12" if after[4:6] == "01" else "%02d" % (int(after[4:6]) - 1)) + after[6:]
    M = {c: bars("min_" + c, lo) for c in BAT + (BUY_BAT,)}
    days = sorted(set.intersection(*(set(v) for v in M.values())))
    H = {c: {d: (max(x[2] for x in M[c][d] if x[0] <= "1530"), min(x[3] for x in M[c][d] if x[0] <= "1530"), [x for x in M[c][d] if x[0] <= "1530"][-1]) for d in days} for c in M}
    rows = []
    for i, d in enumerate(days):
        if d <= after or i < 6 or H[BUY_BAT][d][2][0] != "1530":         # 종가 단일가 봉이 없는 날(수능일 · 덜 받은 날)은 뺀다
            continue
        hit = []
        for hh in HOURS:
            z = []
            for c in BAT:
                rng = st.mean((H[c][days[k]][0] - H[c][days[k]][1]) / H[c][days[k - 1]][2][4] for k in range(i - 5, i))
                m = [x for x in M[c][d] if x[0] < hh]
                z.append((m[-1][4] / H[c][days[i - 1]][2][4] - 1) / rng)
            z = st.median(z)
            if z >= Z:
                hit.append((hh, z))
        ask = asks(d, [(BUY_BAT, hh + "00") for hh, _ in hit]) if hit else {}
        legs = []
        for hh, z in hit:
            p = [x for x in M[BUY_BAT][d] if x[0] < hh][-1][4]
            buy, cl = p + max(tick(p), p * 0.0005), H[BUY_BAT][d][2][4]
            legs.append({"at": hh, "z": round(z, 2), "buy": buy, "ask": ask.get((BUY_BAT, hh + "00")), "close": cl, "ret": (cl * (1 - FEE) / (buy * (1 + FEE)) - 1) * 100})
        rows.append({"day": d, "legs": legs})
    return rows


def eod20(after):
    """[(날, 일곱 종목 평균 %, 비용 두 배면)] — 15:09 봉 종가에 사서 15:30 단일가에 판다(수능일 · 덜 받은 날은 뺌)."""
    M = {c: bars("min_" + c, after) for c in EOD}
    rows = []
    for d in sorted(set.intersection(*(set(v) for v in M.values()))):
        v = []
        for c, sp in EOD.items():
            b = {x[0]: x[4] for x in M[c][d]}
            k = [t for t in b if t < "1510"]
            if d > after and "1530" in b and len(b) > 300 and k and max(b) < "1600":        # 수능일(16:30까지)은 뺀다
                v.append(((b["1530"] / b[max(k)] - 1) * 100, 0.35 * sp + 0.03))
        if len(v) == len(EOD):
            rows.append((d, st.mean(a - x for a, x in v), st.mean(a - 2 * x for a, x in v)))
    return rows


def yearend(after):
    """[(산 날, 판 날, 종목, %)] — 새해 둘째 거래일이 자료에 들어온 해만."""
    rows = []
    for c in ("233740", "229200"):
        with open(os.path.join(DATA, "etf", c + ".csv"), encoding="utf-8") as f:
            D = {r[0]: float(r[4]) for r in csv.reader(f) if r[0].isdigit()}
        ks = sorted(D)
        for y in range(int(after[:4]), int(ks[-1][:4])):
            a, b = [d for d in ks if d[:6] == "%d12" % y], [d for d in ks if d[:6] == "%d01" % (y + 1)]
            if len(a) > 2 and len(b) > 1 and a[-3] > after:
                rows.append((a[-3], b[1], c, (D[b[1]] / D[a[-3]] - 1) * 100 - (2 * FEE + 0.001) * 100))
    return rows


def main():
    ap = argparse.ArgumentParser(description="새 자리 지켜보기(주문 없음)")
    ap.add_argument("--after", default=FIT_UNTIL, help="이 날 뒤만 센다(기본: 규칙을 정한 날)")
    ap.add_argument("--brief", action="store_true", help="날마다의 줄은 빼고 합만")
    a = ap.parse_args()
    N, A = nights(a.after), afternoons(a.after)
    print("새 자리 지켜보기: %s 뒤 · 밤 %d거래일 · 오후 %d거래일(주문 없음)%s" % (a.after, len(N), len(A), "" if a.after >= FIT_UNTIL else " — 규칙을 정할 때 이미 본 날이 들어 있음"))
    if not a.brief:
        for r in N:
            print("  %s 밤 %-10s 미국 RSI2 %5.1f · VIX %4.1f · 코스피 끝난 자리 %3.0f%%%s" % (
                r["day"], {"": "사지 않음", "B": "산다(B)", "U": "산다(U)"}[r["end"]], r["us_rsi2"], r["vix"], r["clv"] * 100,
                "" if r["live"] is None or r["live"] == r["end"] else " · 15:19 판정은 %s" % (r["live"] or "사지 않음")))
            for c, x in r["legs"].items():
                print("      %s 산 값(종가 단일가) %s%s%s → 다음 날 시가 %s%s" % (
                    c, format(x["buy"], ",.0f"), "" if not x.get("pre") else " · 단일가 앞 %s" % format(x["pre"], ",.0f"), "" if not x["ask"] else " · 그때 매도호가 %s" % format(x["ask"], ",.0f"),
                    "기다리는 중" if not x["next_open"] else format(x["next_open"], ",.0f"), "" if "ret" not in x else " %+.2f%%(시험대 비용이면 %+.2f%%)" % (x["ret"], x["ret_b"])))
        for r in A:
            if r["legs"]:
                print("  %s 오후 " % r["day"] + " · ".join("%s시 %s%s→%s %+.2f%%" % (x["at"][:2], format(x["buy"], ",.0f"), "" if not x["ask"] else "(호가 %s)" % format(x["ask"], ",.0f"),
                                                                                format(x["close"], ",.0f"), x["ret"]) for x in r["legs"]))
            else:
                print("  %s 오후 신호 없음" % r["day"])
    for k in ("B", "U"):
        for c in ("233740", "229200"):
            for src in ("live", "end"):
                L = [r["legs"][c] for r in N if r[src] == k and "ret" in r["legs"].get(c, {})]
                v = [x["ret"] for x in L]
                if v:
                    pre = [x["ret_pre"] for x in L if "ret_pre" in x]
                    print("  합 밤 %s %s (%s 판정): %d번 · 이익 %d · 한 번 평균 %+.2f%%(시험대 비용이면 %+.2f%%%s) · 가장 나쁨 %+.2f%%" % (
                        k, c, "15:19" if src == "live" else "종가", len(v), sum(x > 0 for x in v), st.mean(v), st.mean(x["ret_b"] for x in L),
                        "" if not pre else ", 단일가 앞에 샀다면 %+.2f%%" % st.mean(pre), min(v)))
    v = [x["ret"] for r in A for x in r["legs"]]
    if v:
        dd = [sum(x["ret"] for x in r["legs"]) / 8 for r in A if r["legs"]]
        print("  합 오후 %s: %d일 %d번 · 이익 %d · 한 번 평균 %+.2f%% · 계좌(한 번에 1/8) %+.2f%% · 가장 나쁜 날 %+.2f%%" % (BUY_BAT, len(dd), len(v), sum(x > 0 for x in v), st.mean(v), sum(dd), min(dd)))
    E = eod20(a.after)
    if E:
        v = [x[1] for x in E]
        if not a.brief:
            print("  장 끝 20분 " + " · ".join("%s %+.2f%%" % (x[0][4:], x[1]) for x in E))
        print("  합 장 끝 20분 테마 일곱: %d일 · 이익 %d · 하루 평균 %+.3f%%(비용 두 배면 %+.3f%%) · 가장 나쁜 날 %+.2f%%" % (len(E), sum(x > 0 for x in v), st.mean(v), st.mean(x[2] for x in E), min(v)))
    for b, s, c, r in yearend(a.after):
        print("  연말 창 %s %s 종가 → %s 종가 %+.2f%%" % (c, b, s, r))
    print("  판단은 이만큼 쌓인 뒤에: 밤 B %d번(그때 시험대 비용으로 본 한 번 평균이 %+.2f%%보다 낮으면 그만), 오후 %d일(%+.2f%%)" % (NEED["B"] + NEED["오후"]))


if __name__ == "__main__":
    main()
