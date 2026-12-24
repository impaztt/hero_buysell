#!/usr/bin/env python3
"""팀 5 · i1(수급 따라가기) 후보 — 노는 돈 30%로 '외국인이 사 모으면서 오르는 테마' 세 묶음을 늘 든다. 주문 없음.

규칙
  1. 국내 주식형 1배 ETF를 이름 낱말로 묶는다(GROUPS, 21묶음. '기타' · '그룹주'는 뺌). 상장 60거래일이 지나고 직전 20일 하루 평균 거래대금 10억 원 이상인 종목만.
  2. 날마다 장 뒤에 묶음마다 두 값을 낸다: ① 외국인 보유 비율의 20거래일 변화(%p, 묶음 안 평균) ② 20거래일 등락(묶음 안 평균). 묶음끼리 순위(0 ~ 1)를 매겨 더한다.
  3. 점수 위 3묶음, 묶음마다 거래대금이 가장 큰 ETF 하나씩 → 다음 거래일 시가 단일가에 산다. 날마다 1/10씩 갈아타서 10거래일씩 겹쳐 든다(손익은 '10거래일마다 갈아타기'를 시작 날 열 가지로 평균한 것과 같다).
  4. 돈: 계좌의 30%(SLEEVE). 돈이 겹치지 않게 지금 추천의 낮 층은 일반 70%까지(vw가 0.7을 넘으면 0.7로), 퇴직연금은 40%까지로 줄인다(주식형 70% 한도 안: 테마 30 + 낮 층 40, 나머지 30은 CD 그대로).
비용: 갈아탈 때 한쪽마다 반 칸 + 0.05% + 수수료 0.015%. cost=2면 두 배.
손익 날짜: 그날 시가 → 다음 거래일 시가를 그날의 손익으로 적는다(밤이 들어 있다). 시장 위험을 그대로 진다 — 견줄 것은 excess()(묶음 평균과의 차이)다.
점수를 매길 묶음이 8개가 안 되는 날(옛날)은 쉰다.

  python3 sim/day_strats/t5_i1_theme.py                                         보이는 기간
  T5_ROLE=verify python3 sim/day_strats/t5_i1_theme.py 20250701 99999999        처음 보는 기간(뒤)
  T5_ROLE=verify python3 sim/day_strats/t5_i1_theme.py 20060101 20191031        처음 보는 기간(앞)
함수: theme(cost, look, hold, top) → {날: 테마만 %}, excess(…) → {날: 테마 − 묶음 평균 %}, daily(kind, cost) → {날: 지금 추천에 더할 계좌 %}(t5lib.add에 그대로)
"""
import json
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sim import t5lib as T  # noqa: E402

LOOK, HOLD, TOP, SLEEVE, MINV, MING = 20, 10, 3, 0.30, 1e9, 8
CAP = {"gen": (0.70, 1.0), "pen": (0.40, 0.7)}      # 낮 층이 쓸 수 있는 몫, 낮 층의 원래 비율
GROUPS = [("2차전지", ["2차전지", "이차전지", "배터리", "리튬"]), ("반도체", ["반도체", "HBM", "AI메모리"]), ("방산", ["방산", "우주"]), ("조선", ["조선"]), ("바이오", ["바이오", "헬스케어", "제약", "의료"]),
          ("자동차", ["자동차", "현대차", "모빌리티"]), ("은행", ["은행", "금융"]), ("증권", ["증권"]), ("보험", ["보험"]), ("건설", ["건설"]), ("철강", ["철강", "소재"]), ("에너지화학", ["에너지화학", "정유"]),
          ("전력원전", ["원자력", "원전", "전력", "SMR"]), ("로봇", ["로봇", "휴머노이드"]), ("인터넷게임", ["인터넷", "게임", "소프트웨어", "플랫폼", "BBIG", "메타버스"]), ("미디어", ["미디어", "엔터", "콘텐츠", "K-POP", "K팝", "웹툰"]),
          ("소비", ["화장품", "뷰티", "소비", "여행", "푸드", "음식료"]), ("친환경", ["신재생", "수소", "태양광", "친환경", "기후", "탄소"]), ("그룹주", ["그룹", "삼성", "LG"]), ("배당", ["배당", "밸류업", "지주"]),
          ("코스닥150", ["코스닥150", "코스닥"]), ("코스피200", ["200", "코스피", "KRX300", "KRX 300"])]
BAD = ["레버리지", "인버스", "2X", "커버드콜", "채권", "혼합", "프리미엄", "단일종목", "위클리", "타겟", "선물", "미국", "글로벌", "차이나", "중국", "일본", "필라델피아", "나스닥", "인도", "유럽", "항셍", "합성"]
_C = {}


def group(x):
    if x["tab"] not in (1, 2) or any(b in x["name"] for b in BAD):
        return None
    g = next((g for g, ws in GROUPS if any(w in x["name"] for w in ws)), None)
    return None if g == "그룹주" else g


def load():
    """달력(069500이 거래된 날)과 종목마다 {달력 자리: (시가, 종가, 외국인 %, 거래대금 20일 평균, 살 수 있나)}"""
    if "P" in _C:
        return _C["P"]
    ds = [x[0] for x in T.etfday("069500")]
    at, P = {d: i for i, d in enumerate(ds)}, {}
    for x in json.load(open(os.path.join(T.DATA, "etf", "list.json"), encoding="utf-8")):
        g = group(x)
        if not g or not os.path.exists(os.path.join(T.NEW, "etfday", x["code"] + ".csv")):
            continue
        R, val, age = {}, {}, 0
        for r in T.etfday(x["code"]):
            i = at.get(r[0])
            if i is None:
                continue
            age += 1
            val[i] = r[5] * r[4]
            v = sum(val.get(j, 0.0) for j in range(i - 19, i + 1)) / 20
            R[i] = (r[1], r[4], r[6], v, age > 60 and v > MINV and i >= 19)
        P[x["code"]] = (g, R)
    _C["P"] = (ds, P)
    return _C["P"]


def _rank(d):
    k = sorted(d, key=lambda g: d[g])
    return {g: j / (len(k) - 1) for j, g in enumerate(k)}


def picks(look=LOOK, top=TOP):
    """{달력 자리: ([고른 종목], {묶음: 대표 종목})} — 그날 장 뒤에 아는 값으로만"""
    if ("K", look, top) in _C:
        return _C["K", look, top]
    ds, P = load()
    O = {}
    for i in range(look, len(ds)):
        F, M, big = {}, {}, {}
        for c, (g, R) in P.items():
            a, b = R.get(i), R.get(i - look)
            if not a or not a[4]:
                continue
            if g not in big or a[3] > big[g][0]:
                big[g] = (a[3], c)
            if b:
                M.setdefault(g, []).append(a[1] / b[1] - 1)
                if a[2] == a[2] and b[2] == b[2]:
                    F.setdefault(g, []).append(a[2] - b[2])
        ok = [g for g in F if g in M]
        sel = []
        if len(ok) >= MING:
            f, m = _rank({g: st.mean(F[g]) for g in ok}), _rank({g: st.mean(M[g]) for g in ok})
            sel = [big[g][1] for g in sorted(ok, key=lambda g: -(f[g] + m[g]))[:top]]
        O[i] = (sel, {g: v[1] for g, v in big.items()})
    _C["K", look, top] = O
    return O


def _ret(R, i):
    a, b = R.get(i), R.get(i + 1)
    r = (b[0] / a[0] - 1) * 100 if a and b else None
    return r if r is None or abs(r) < 31 else None      # 분할 · 병합 흔적은 버림


def theme(cost=1, look=LOOK, hold=HOLD, top=TOP, with_avg=False):
    ds, P = load()
    K, out, w0 = picks(look, top), {}, {}
    for i in range(look + 1, len(ds) - 1):
        w = {}
        for h in range(hold):
            for c in K.get(i - 1 - h, ([],))[0]:
                w[c] = w.get(c, 0.0) + 1 / top / hold
        w = {c: x for c, x in w.items() if P[c][1].get(i)}
        g = sum(x * (_ret(P[c][1], i) or 0.0) for c, x in w.items())
        fee = 0.0
        for c in set(w) | set(w0):
            p = (P[c][1].get(i) or P[c][1].get(i - 1) or (None,))[0]
            if p:
                fee += abs(w.get(c, 0.0) - w0.get(c, 0.0)) * (T.tick(p) / 2 / p + 0.0005 + 0.00015) * 100 * cost
        w0 = w
        if sum(w.values()) > 0.9:
            av = [r for r in (_ret(P[c][1], i) for c in K.get(i - 1, ([], {}))[1].values()) if r is not None]
            out[ds[i]] = (g - fee, st.mean(av) if av else 0.0)
    return out if with_avg else {d: v[0] for d, v in out.items()}


def excess(cost=1, **k):
    return {d: a - b for d, (a, b) in theme(cost, with_avg=True, **k).items()}


def vw(code):
    """넣는 돈의 비율(sim.rethink.vol_weights와 같은 셈)"""
    D = T.etfday(code)
    v5 = {D[j][0]: st.mean((x[2] - x[3]) / x[1] for x in D[j - 5:j]) for j in range(5, len(D))}
    ref, o = {}, {}
    for d in v5:
        y = d[:4]
        if y not in ref:
            v = [x for q, x in v5.items() if str(int(y) - 2) <= q[:4] < y]
            ref[y] = st.median(v) if len(v) >= 60 else None
        o[d] = min(1.0, ref[y] / v5[d]) if ref[y] and v5[d] else 1.0
    return o


def daily(kind="gen", cost=1, sleeve=SLEEVE, sub=None):
    """{날: 지금 추천에 더할 계좌 %} = 테마 몫 + (자리를 비켜 주느라 낮 층이 줄어든 몫)"""
    B, G = T.base(kind), T.base("gen_day")
    cap, full = CAP[kind]
    W = vw("233740" if kind == "gen" else "229200")
    cd = st.median(B[d] for d in B if not G.get(d)) if kind == "pen" else 0.0
    o = {}
    for d, r in (sub or theme(cost)).items():      # sub: 테마 대신 넣을 {날: %}(견줌용)
        o[d] = sleeve * r
        if G.get(d) and d in W:
            u = full * W[d]
            day = G[d] if kind == "gen" else B[d] - cd
            o[d] -= day * (1 - min(1.0, cap / u))
    return o


def show(X, name):
    v = [X[d] for d in sorted(X)]
    if len(v) < 30:
        return print(name, "자료 적음", len(v))
    sd, ys = st.pstdev(v), sorted({d[:4] for d in X})
    e = p = 1.0
    m = 0.0
    for r in v:
        e *= 1 + r / 100; p = max(p, e); m = min(m, e / p - 1)
    print("%-26s %d일 하루 %+.3f%% t %.1f 합 %+.1f 좋은 3일 빼면 %+.1f 복리 1년 %+.1f%% 폭 %.1f%% | %s" % (
        name, len(v), st.mean(v), st.mean(v) / sd * math.sqrt(len(v)), sum(v), sum(sorted(v)[:-3]), (e ** (245 / len(v)) - 1) * 100, m * 100, " ".join("%s:%+.0f" % (y[2:], sum(X[d] for d in X if d[:4] == y)) for y in ys)))


if __name__ == "__main__":
    a, b = (sys.argv[1:3] + ["00000000", "99999999"])[:2] if len(sys.argv) > 2 else ("00000000", "99999999")
    cut = lambda X: {d: v for d, v in X.items() if a <= d <= b}
    Z = theme(with_avg=True)
    show(cut({d: v[0] for d, v in Z.items()}), "테마 3묶음(비용 뒤)")
    show(cut({d: v[1] for d, v in Z.items()}), "묶음 평균(비용 없음)")
    k = {x[0]: x[1] for x in T.etfday("069500")}
    q = sorted(k)
    k2 = {q[i]: (k[q[i + 1]] / k[q[i]] - 1) * 100 for i in range(len(q) - 1) if q[i] in Z}
    show(cut(k2), "코스피200(같은 날)")
    show(cut(excess()), "테마 − 평균")
    show(cut(excess(2)), "테마 − 평균, 비용 두 배")
    for L, H in ((15, 10), (30, 10), (20, 5), (20, 20)):
        show(cut(excess(look=L, hold=H)), "  이웃 %d일 · %d일 들기" % (L, H))
    show(cut(excess(top=5)), "  이웃 위 5묶음")
    a2, b2 = max(a, "20220101"), min(b, max(Z))
    if b2 >= a2:
        av = {d: v[1] for d, v in Z.items()}
        for kind in ("gen", "pen"):
            B = T.base(kind)
            for nm, X in (("지금 추천", {}), ("+ 테마 30%", daily(kind)), ("+ 테마 30%, 비용 두 배", daily(kind, 2)), ("견줌: 코스피200 30%", daily(kind, sub=k2)), ("견줌: 묶음 평균 30%", daily(kind, sub=av))):
                show({d: B[d] + X.get(d, 0.0) for d in B if a2 <= d <= b2}, kind + " " + nm)
