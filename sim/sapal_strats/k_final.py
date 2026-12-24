"""사팔사팔 팀 3 마지막 정리(2026-12-22): 살아남은 규칙은 없다. 이 파일은 '새 날로만 지켜볼' 한 가지다.

상태: 잠근 기간(2026-10-01 ~ 12-21)의 마지막 검증자 둘(f1 통계 · f2 실행과 틱)이 모두 weak로 판정했다. survives는 0개다.
      233160(TIGER 코스닥150 레버리지)이 잠근 기간에 마이너스였다. 이 파일은 그 넷 가운데 잠근 기간에 가장 덜 잃은 것이다.
      원래 파일은 k2_r2_basket.py(계산 k2_r2_flush.py · k2_lib.py · k3_feat.py)이고, 쓰는 값만 남겨 한 파일로 옮겼다.
      2025-12-01 ~ 2026-12-21의 날마다 손익 · 매매가 원래 파일과 끝자리까지 같다.
      매개변수는 원래 파일의 기본값 그대로다. 잠근 기간을 본 뒤에는 고치지 않았다. 고치면 맞춘 결과가 된다.

규칙(1분봉 시험대 sim/sapal_min.py, 1분봉이 끝날 때마다 그 분까지의 값만 쓴다):
  신호   그날 지금까지의 저점에서 up_pct%(칸 올림, 적어도 1칸) 반등한 분(m ≥ 1). 신호가 나면 저점을 그 분 종가로 다시 잡는다.
  산다   신호 분에 다음을 모두 만족하면 그 분 종가 + 1칸에 size묶음(1묶음 = 계좌 1%)을 산다.
         · RSI14(와일더, 그날 첫 분부터 셈) ≤ rsi_max
         · 직전 10분(지금 분 뺌) 1분봉 폭 (고 − 저) ÷ 종가 평균 ≥ vola_min%. 장 시작 뒤 vola_from분 안에는 이 조건을 보지 않는다.
         · 깊이: 30분 고점(지금 분 포함 30개 봉)에서 내려온 폭 ≥ dd30_z × vol5
           vol5 = 이 종목의 직전 5거래일 하루 폭((그날 고가 − 저가) ÷ 첫 분 시가, %) 평균.
           앞날이 5일이 안 되면 pup 파일의 그날 vol5를 쓰고, 그것도 없으면 5.0을 쓴다.
         · 같은 값(산 값)에 들고 있는 묶음이 없을 것
  판다   들고 있는 것이 없을 때 산 묶음: 산 값 + g_pct%(칸 올림)에 지정가(다음 분부터, 고가 ≥ 매도가 + 1칸이면 팔림).
         들고 있는 것이 있을 때 새로 사면 바구니로 판다. 들고 있는 것 모두와 새 묶음을
         평균 산 값 × (1 + basket_g%)(칸 올림)에 한꺼번에 지정가로 다시 건다(깊어지는 털림에서 물을 타서 한꺼번에 탈출).
         못 팔면 장 끝 종가 − 1칸. 손절은 없다.

정답지(분석가 10명 × 2바퀴, 변형 약 14,500가지, 2025-12 ~ 2026-06으로 찾음. 숫자는 묶음 하나의 평균 손익이다):
  공통   반등을 가른 것은 RSI 숫자가 아니었다. 그 종목의 하루 폭으로 잰 깊이 z(= 30분 낙폭 ÷ 직전 5일 하루 폭)였다.
         · 떨어지는 칼: RSI만 낮고 z < 0.2인 때. 주로 장 시작 몇 분 뒤, RSI가 몇 분치로만 계산된 때다.
         · '10봉 안 반등' 확률은 59 ~ 86%로 높다. 그러나 10분 안에 팔면 04 ~ 06에 세 종목 모두 마이너스였다.
           +0.5%가 올 때까지 들고 있어야 남았다.
         · 같은 날 같은 높이에서 줄줄이 산 묶음이 물렸다. 더 깊이 산 묶음은 반등에 팔렸다. 그래서 바구니로 판다.
         · 날마다 앞의 날로 칸 · 문턱을 다시 고르는 표, 학습 모형, 종목별 분위 기준은 모두 처음 보는 날에
           고정 규칙보다 못했다. 141일로는 칸이 우연을 고른다.
  122630 z ≥ 0.4: +0.5%에 닿은 비율 98 ~ 100%, +0.28 ~ +0.47%. z < 0.2: 04 ~ 06 −0.45%.
         한 칸이 수수료보다 작아 칸이 아니라 %로 목표를 잡아야 한다.
  233740 z < 0.2: 12 ~ 03 −0.52%. z ≥ 0.4: 12 ~ 03 +0.48%. 04 ~ 06은 z 0.4 ~ 0.6 +0.01%, z ≥ 0.6 +0.32%. 셋 가운데 가장 약하다.
  233160 z < 0.2: −0.41%. z ≥ 0.4: +0.5%에 닿은 비율 88 ~ 100%, +0.24 ~ +0.49%.

세 기간 성적(묶음 1%, 1분봉 보수적 체결, 수수료 각 0.015%, 계좌 대비 합 %, 122630 / 233740 / 233160):
  앞 반년    2025-12 ~ 2026-06(찾은 기간, 두 반쪽 다 설계에 씀): +0.633 / +0.721 / +0.840
  7 ~ 9월    2026-07 ~ 09(검증 2바퀴, k3_deep 줄기에는 깨끗한 첫 대보기가 아님): +0.490 / +0.766 / +0.503
             07-29 V자 반등에서 바구니가 번 몫이 큰 부분이다.
  잠근 기간  2026-10-01 ~ 12-21(56일, 처음 대 봄): +0.100 / +0.271 / −0.026
             · 매매한 날 6 / 13 / 11, 마이너스인 날 0 / 1 / 1
             · 수수료 두 배: +0.093 / +0.252 / −0.040
             · 다음 분 시가에 사면: +0.101 / +0.259 / +0.290
             · 좋은 3일을 빼면: +0.033 / +0.104 / −0.161
  틱         2026-11-19 ~ 12-21, 판단은 1분봉 · 체결만 틱. 엄한 쪽(f1) 값이다.
             1분봉 +0.076 / +0.100 / +0.015 → 틱 +0.069 / +0.101 / +0.015. 팔림 판정이 바뀐 것은 0이다.
             이 구간에 진 날은 없었고, 진 날(10-15 · 11-16)에는 틱이 없다.
  전체 실행  python3 -m sim.sapal_min sim/sapal_strats/k_final.py --from 20251201 --to 20261221
             · 122630: 259일 합 +1.22%, 최악 +0.00%, 마이너스 0일, 안 함 209일, 매매 227, 이김 81.9%, 묶음 하나 +0.539%
             · 233740: 259일 +1.76%, 최악 −0.16%, 마이너스 4일, 안 함 179일, 매매 428, 이김 79.4%, 묶음 +0.411%
             · 233160: 256일 +1.32%, 최악 −0.24%, 마이너스 4일, 안 함 194일, 매매 383, 이김 78.1%, 묶음 +0.344%
             (세 기간 합과 같다. 이 합의 대부분은 찾고 검증하며 본 기간에서 났다.)
  하루 +0.3% 넘은 날은 세 기간 모두 0일이다. 목표('날마다 N% 이상 아니면 0')와는 멀다.

알려진 약점:
  · 233160 10-15 −0.238%: 9:12 ~ 9:22에 RSI 13 ~ 22로 사서 장 끝까지 물렸다. 같은 분 233740은 RSI 31 ~ 36이라 사지 않았다.
    RSI를 그날 첫 분부터 다시 세어, 장 초반에는 첫 등락 한두 번이 값을 정하기 때문이다. 고정 RSI ≤ 25가 남긴 흠이다.
  · 반등 없이 저점에서 끝나는 급락일에는 바구니 전체가 물린다. 07-29가 저점에서 끝났다면 122630은 계좌 −2.8%였다(묶음 18개).
  · 묶음을 20%로 키우면 100묶음 한도 때문에 동시에 5묶음까지만 들 수 있다. 그러면 물타기가 막혀 결과가 달라진다(07-29 122630 −5.6%).
  · 233740과 233160은 같은 지수 2배라 서로 따로 확인된 것이 아니다.
  · 122630은 묶음 1%가 계좌 1천만 원에 약 2주다.

지켜보기: python3 -m sim.sapal_min sim/sapal_strats/k_final.py --from 20261222   (2026-12-22 뒤의 새 날만 판정에 쓴다)
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "collect", "data")

PARAMS = {"rsi_max": 25.0, "vola_min": 0.6, "vola_from": 30, "dd30_z": 0.4, "up_pct": 0.1, "g_pct": 0.5, "basket_g": 0.5, "size": 1.0}

_PUP = {}


def _pup_vol5(code, d):
    k = "122630" if code == "122630" else "233740"
    if k not in _PUP:
        p = os.path.join(DATA, "pup_%s.json" % k)
        _PUP[k] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return (_PUP[k].get(d) or {}).get("vol5", 0.0) or 0.0


class S:
    def __init__(self, p):
        self.p = p

    def start(self, day):
        self.ag = self.al = None
        self.prev = None
        self.rng = []
        self.low = None
        self.vol5 = None

    def _vol5(self, ctx):
        past = ctx.past(5)
        rg = [(max(x[2] for x in b) - min(x[3] for x in b)) / b[0][1] * 100 for _, b in past]
        if len(rg) == 5:
            return sum(rg) / len(rg)
        return _pup_vol5(ctx.day.code, ctx.day.d) or 5.0

    def on_bar(self, ctx):
        p = self.p
        m, (hm, o, h, l, c, v) = ctx.m, ctx.bar
        t = ctx.day.tick
        # RSI14(와일더, 그날 첫 분부터) · 직전 10분 폭(지금 분 뺌)
        if self.prev is None:
            r14 = 50.0
        else:
            ch = c - self.prev
            if self.ag is None:
                self.ag, self.al = max(ch, 0), max(-ch, 0)
            else:
                self.ag, self.al = (self.ag * 13 + max(ch, 0)) / 14, (self.al * 13 + max(-ch, 0)) / 14
            r14 = 100.0 if self.al == 0 else 100 - 100 / (1 + self.ag / self.al)
        self.prev = c
        vola = sum(self.rng[-10:]) / len(self.rng[-10:]) if self.rng else 0.0
        self.rng.append((h - l) / c * 100)
        lots = ctx.lots()
        # 신호: 저점에서 up_pct% 반등
        self.low = l if self.low is None else min(self.low, l)
        need = max(t, -(-c * p["up_pct"] / 100 // t) * t)
        if not (c - self.low >= need and m >= 1):
            return
        self.low = c
        if not (r14 <= p["rsi_max"] and (vola >= p["vola_min"] or m < p["vola_from"])):
            return
        bars = ctx.bars_so_far()
        hi30 = max(x[2] for x in bars[max(0, m - 29):m + 1])
        dd30 = (c / hi30 - 1) * 100
        if self.vol5 is None:
            self.vol5 = self._vol5(ctx)
        if not dd30 <= -p["dd30_z"] * self.vol5:
            return
        b = c + t
        if any(L["buy"] == b for L in lots):
            return
        sz = p["size"]
        lid = ctx.buy(sz)
        if lid is None:
            return
        if p["basket_g"] > 0 and lots:
            tot = sum(L["size"] for L in lots) + sz
            avg = (sum(L["buy"] * L["size"] for L in lots) + b * sz) / tot
            lim = -(-avg * (1 + p["basket_g"] / 100) // t) * t
            for L in lots:
                ctx.limit_sell(L["id"], lim)
            ctx.limit_sell(lid, lim)
        else:
            ctx.limit_sell(lid, b + (-(-b * p["g_pct"] / 100 // t)) * t)


def make(p):
    return S(dict(PARAMS, **p))
