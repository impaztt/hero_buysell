"""k2 후보 1(2026-12-22): '사는 날'의 장 시작 눌림 뒤 첫 양전환에 한 번 사고 +g_pct%에 판다(1분봉 시험대용).

  ① 그날 거르기: ETF 매매 대시보드의 '산다'(코스닥150레버리지로 낸 새 기본 판정, sim.rethink · collect/data/pup_233740.json,
     9시 시가가 찍힌 뒤에 정해지므로 9:01부터). 세 종목 모두 같은 판정을 쓴다.
  ② 모양: 장 시작 뒤 첫 몇 분이 거의 다 내렸고(1분 RSI14 ≤ rsi_max, m_base와 같은 와일더 식이라 첫 분들에 민감하다)
     지금 분 종가가 앞 분보다 오름 → 그 분 종가 + 1칸에 size묶음 산다. t0 ~ t1 사이, 하루 한 번.
  ③ 팔기: 산 값 × (1 + g_pct%)를 칸에 올린 값에 지정가. T분이 지나면 시장가(그 분 종가 − 1칸). 장 끝에 남으면 시험대가 정리.
매개변수(rsi_max 10 · t1 9:10 · +0.8% · 10분)는 같은 틀의 90가지 가운데 2025-12 ~ 2026-03 세 종목 평균 묶음 손익으로만 골랐다
(9:01에 사서 종가까지 든 것 다음 2등. 1등은 2026-04 ~ 06에 무너졌다). rsi_max 10 ~ 30은 거의 같다.
나머지는 sim/sapal_strats/k2_shape.py(sig "shape", shape ["up"])와 같다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import k2_shape  # noqa: E402

PARAMS = dict(k2_shape.PARAMS, **{"sig": "shape", "shape": ["up"], "rsi_max": 10.0, "vola_min": 0.0, "gate": "go",
                                  "t0": 901, "t1": 910, "once": True, "g_pct": 0.8, "T": 10, "size": 1})


def make(p):
    return k2_shape.S(dict(PARAMS, **p))
