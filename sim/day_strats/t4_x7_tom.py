"""x7(기관 · 프로그램매매식) 후보 1: 지금 추천 구성 + 월말 창(코스닥의 월말 · 월초 효과).

월말 창: 그달의 끝에서 세 번째 거래일(월말-2) 장 끝에 사서 다음 달 둘째 거래일 종가 단일가에 판다(4거래일, 한 달에 한 번).
까닭: 기관 · 연기금의 월말 현금 마련(끝에서 세 번째 날의 매매가 월말에 결제된다, T+2)으로 그 앞이 눌리고, 월말 · 월초에 새 돈이 들어온다
  (turn of the month / dash for cash). 코스닥 지수 1998 ~ 2024년 27년 중 26년이 플러스였다(지수 종가 → 종가, 비용 앞).
달력만 쓴다(휴장일은 KRX가 미리 알린다. 다음 거래일은 자료의 달력에서 날짜만 읽는다, 값은 보지 않는다).
돈이 겹치지 않게: 창 안에서 낮 층 · 밤 층이 사려고 하면 이미 든 만큼을 뺀 나머지만 산다(합 = 둘 가운데 큰 쪽).

잰 것(잠근 기간 앞, 9시 1분 비용): 기준선이 해마다 고른 값을 그대로 두고 창만 더하면 2022-01 ~ 2025-06 +177% -> +191%, 줄어든 폭 -5.8 -> -10.2%.
  네 해 가운데 2023년만 도움이 됐다(차이의 t 0.4). --wf 의 +180 -> +254%는 대부분 2022년의 밤 층 값이 바뀐 덕이지 창의 덕이 아니다.

  tom_a   월말-a 종가에 산다(0 = 마지막 거래일, 99 = 안 함)
  tom_b   다음 달 b번째 거래일 종가에 판다
  tom_frac 넣는 비율(× 출렁임 비율 tom_vt)
  tom_code 살 종목(None이면 낮 층과 같은 종목)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e4_common as C
from sim.day_eval import Buy

PARAMS = dict(C.BASE, code="233740", frac=1.0, nb_k=0.8, nb_code="233740", nb_src="KOSDAQ", nb_vix=20.0, nb_frac=0.5,
              tom_a=2, tom_b=2, tom_frac=0.5, tom_vt=True, tom_code=None, tom_add=False, tom_ma=0)
# 창은 (2, 2) · 절반으로 묶어 둔다. 창까지 해마다 고르게 하면 앞의 2 ~ 3년(ETF 자료)만으로 가장 큰 것(b=3, 전부)을 골라 2024-08-05에 -19%를 맞는다
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.5, 0.8, 1.2, 99.0], "nb_vix": [0.0, 20.0, 25.0]}


class S(C.S):
    def held(self, V, tag=None):
        E = V.equity()
        s = 0.0
        for q in V.positions():
            if q["tag"] in ("tom", "nb") and (tag is None or q["tag"] == tag):
                p = V.book.pos[q["id"]]
                s += p["qty"] * V.book._q(p, V.i, V.phase) / E
        return s

    def is_entry(self, V):
        a = self.p["tom_a"]
        if a >= 50 or self.p["tom_frac"] <= 0:
            return False
        ds, i = V.D.days, V.i
        # 오늘이 월말-a: a거래일 뒤가 같은 달이고 a+1거래일 뒤가 다음 달
        if i + a + 1 >= len(ds):
            return False
        m = V.day[:6]
        return ds[i + a][:6] == m and ds[i + a + 1][:6] != m

    def at_open(self, day, V):
        out = super().at_open(day, V)
        h = 0.0 if self.p["tom_add"] else self.held(V)
        for b in out:
            if isinstance(b, Buy) and b.tag == "cal2" and h > 0:
                b.w = b.w - h
        return [b for b in out if not (isinstance(b, Buy) and b.w <= 0.005)]

    def at_close(self, day, V):
        out = super().at_close(day, V)
        h = self.held(V, "tom")
        for b in out:
            if isinstance(b, Buy) and b.tag == "nb" and h > 0:
                b.w = b.w - h
        out = [b for b in out if not (isinstance(b, Buy) and b.w <= 0.005)]
        if self.is_entry(V):
            c = self.p["tom_code"] or self.p["code"]
            ok = True
            if self.p["tom_ma"]:
                x = [q for q in V.hist(c, self.p["tom_ma"]) if q is not None]
                ok = bool(x) and V.close(c) is not None and V.close(c) >= sum(x) / len(x)
            if ok:
                w = self.p["tom_frac"] * (V.vw(c) if self.p["tom_vt"] else 1.0)
                if V.account == "pen":
                    w = min(w, 0.7)
                nb = sum(b.w for b in out if isinstance(b, Buy) and b.tag == "nb")
                # 밤 층과 같은 날이면 월말 창 몫으로 합친다(큰 쪽)
                out = [b for b in out if not (isinstance(b, Buy) and b.tag == "nb")]
                w = max(w, nb)
                out.append(Buy(c, w, ("close", self.p["tom_a"] + self.p["tom_b"]), tag="tom"))
        return out


def make(p):
    return S(dict(PARAMS, **p))
