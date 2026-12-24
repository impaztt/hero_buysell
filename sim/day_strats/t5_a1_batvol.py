"""팀 5 a1 — 2차전지 오후 이어가기에 거래대금 문을 단 것(쉬는 날 장중에 다시 사기).

까닭: 32업종 1시간봉(2025-06 ~ 2026-09)에서 오전 움직임이 오후로 이어지는 것은 '그날 거래가 평소보다 많을 때'뿐이었다(12시 기울기 t 4.1 대 1.3, 2차전지 빼고).
비용을 넘을 만큼 큰 업종은 2차전지 하나다. 지난 팀의 2차전지 오후 자리(t4_x1_sector.py)는 2024년에 이익이 없었는데, 거래대금 문이 그 켜짐 · 꺼짐을 미리 알려 주는지가 이 파일의 물음이다.

규칙(배우는 것 없음)
  1. 신호: 305720 · 305540 · 364980의 z = (그 시각 값 ÷ 전날 15:00 값 − 1) ÷ 직전 5일 평균 하루 폭((15시까지 고가 − 저가) ÷ 전날 15:00 값). 가운데 값 ≥ thr
  2. 거래대금 문: 세 종목의 10:00 ~ 그 시각 거래대금 합 ÷ 같은 시각까지의 직전 20거래일 평균 ≥ rv (9시 봉은 야후 거래량이 0인 날이 많아 뺀다)
  3. 12:00 · 13:00에 둘 다 맞으면 buy를 돈의 frac ÷ 시각 수만큼 산다(1시간봉 시가 + max(한 칸, 0.05%)). 종가 단일가에 판다(수수료 왕복 0.03%). exit="15"면 15:00에 판다
  4. 지금 추천이 사는 날(낮 층)은 쉰다. 밤 층 몫 절반을 비워 두므로 frac 0.5
자료: 1시간봉(sim/t5lib.py). 종가는 키움 1분봉 → 일봉(close_raw) → 없으면 15:00 값(탐색 기간 2025-07 ~ 11은 일봉이 잠겨 있어 이것)

  python3 sim/day_strats/t5_a1_batvol.py                        탐색 기간(T5_ROLE=explore)
  T5_ROLE=verify python3 sim/day_strats/t5_a1_batvol.py --from 20231221 --to 20250531
  … --params '{"buy":"305720","frac":0.7,"kind":"pen"}'         퇴직연금(1배, 70%)
"""
import csv, json, os, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim import t5lib as T

PARAMS = dict(sig=["305720", "305540", "364980"], buy="462330", thr=0.3, rv=1.0, slots=["1200", "1300"], frac=0.5, exit="close", rest_only=True, kind="gen", cost=1, fail=False)
HRS = ["0900", "1000", "1100", "1200", "1300", "1400"]
tk = lambda p: 1.0 if p < 2000 else 5.0


def value(code):
    """{날: {시각: 그 1시간의 거래대금(거래량 × 봉의 끝 값)}}"""
    o = {}
    for r in csv.DictReader(open(os.path.join(T.NEW, "hour", code + ".csv"), encoding="utf-8")):
        if r["time"] in HRS and T._see("hour", r["date"]):
            o.setdefault(r["date"], {})[r["time"]] = float(r["volume"] or 0) * float(r["close"])
    return o


def signal(p):
    """→ {(날, 시각): (z, 거래대금 비율)}. 그 시각까지 끝난 봉만 쓴다."""
    H = {c: T.hour(c) for c in p["sig"]}; V = {c: value(c) for c in p["sig"]}; days = sorted(set.intersection(*[set(H[c]) for c in H])); S = {}
    last = {c: [H[c][d]["1400"][3] if "1400" in H[c][d] else None for d in days] for c in H}
    rng = {c: [None] + [(max(b[1] for b in H[c][days[i]].values()) - min(b[2] for b in H[c][days[i]].values())) / last[c][i - 1] if last[c][i - 1] else None for i in range(1, len(days))] for c in H}
    for t in p["slots"]:
        hs = [h for h in HRS if "1000" <= h < t]; pre = [sum(V[c].get(d, {}).get(h, 0) for c in V for h in hs) for d in days]
        for i in range(21, len(days)):
            z = []
            for c in H:
                b, pc, r5 = H[c][days[i]].get(t), last[c][i - 1], [x for x in rng[c][i - 5:i] if x]
                if b and pc and len(r5) == 5 and abs(b[0] / pc - 1) < 0.35:
                    z.append((b[0] / pc - 1) / st.mean(r5))
            m = st.mean(pre[i - 20:i])
            if z and m > 0:
                S[(days[i], t)] = (st.median(z), pre[i] / m)
    return S


def closes(code):
    """{날: 종가}: 키움 1분봉(탐색자는 2026-09-30까지) → 일봉"""
    o, H, D = {}, T.hour(code), {r[0]: r for r in T.etfday(code)}
    for d in H:
        q = T.close_raw(H, D, d) if d in D else None
        if q: o[d] = q
    f = os.path.join(T.DATA, "kiwoom_min_%s.csv" % code)
    if os.path.exists(f):
        for r in csv.DictReader(open(f)):
            d = r["tm"][:8]
            if T._see("hour", d) and d in H: o[d] = float(r["c"])
    return o


def trades(params=None):
    """→ [(날, 시각, 한 번의 %, z, 거래대금 비율)] 비용 뺌"""
    p = dict(PARAMS, **(params or {})); S = signal(p); H = T.hour(p["buy"]); C = closes(p["buy"]); B = T.base("gen_day") if p["kind"] == "gen" else T.base("pen"); L = []
    for (d, t), (z, r) in sorted(S.items()):
        b = H.get(d, {}).get(t)
        if not b or z < p["thr"] or (r >= p["rv"]) == p["fail"] or (p["rest_only"] and T.base("gen_day").get(d, 0) != 0): continue
        q15 = H[d]["1400"][3] if "1400" in H[d] else None; q = C.get(d) if p["exit"] == "close" else None
        buy = b[0] + p["cost"] * max(tk(b[0]), b[0] * 0.0005)
        if q: r1 = (q / buy - 1) * 100 - 0.03 * p["cost"]
        elif q15: r1 = ((q15 - p["cost"] * max(tk(q15), q15 * 0.0005)) / buy - 1) * 100 - 0.03 * p["cost"]
        else: continue
        L.append((d, t, r1, z, r))
    return L


def daily(params=None):
    """{날: 계좌에 더한 %}"""
    p = dict(PARAMS, **(params or {})); o = {}
    for d, _, r, *_ in trades(p): o[d] = o.get(d, 0) + r * p["frac"] / len(p["slots"])
    return o


if __name__ == "__main__":
    A = sys.argv[1:]; g = lambda k, v: A[A.index(k) + 1] if k in A else v
    P = json.loads(g("--params", "{}")); a, b = g("--from", "20250601"), g("--to", "20261231")
    kind = dict(PARAMS, **P)["kind"]
    for nm, q in (("문 통과", {}), ("비용 두 배", {"cost": 2}), ("문 탈락(사지 않는 것)", {"fail": True})):
        L = [x for x in trades(dict(P, **q)) if a <= x[0] <= b]; T.score([(x[0], x[2]) for x in L], nm)
    d = {k: v for k, v in daily(P).items() if a <= k <= b}
    if d:
        T.add(kind, d, max(a, "20220101"), min(b, max(T.hour("069500"))), name="더하면"); d2 = {k: v for k, v in daily(dict(P, cost=2)).items() if a <= k <= b}
        T.add(kind, d2, max(a, "20220101"), min(b, max(T.hour("069500"))), name="더하면(비용 두 배)")
        m = {}
        for k, v in d.items(): m[k[:6]] = m.get(k[:6], 0) + v
        print("달마다 더한 %:", " ".join("%s %+.1f" % x for x in sorted(m.items())))
