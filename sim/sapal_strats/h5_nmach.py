"""r5 후보(2026-12-22): '하루 N% 이상 아니면 안 함'에 가장 가까운 모양. 사팔사팔이 아니라 하루 한 번 사고파는 것이다.
  그날 할지: ETF 매매 대시보드의 새 기본 판정(sim.rethink.go_b, 코스닥150레버리지로 낸 pup2 · gap · vol5, 9시 시가 뒤에 정해짐). 아니면 안 함(0).
  하는 날: 첫 체결 1분 뒤 100묶음(계좌 전부)을 시장가로 사서, 그날 손익(지금 값 − 1칸에 판다고 친 값, 수수료 뺌)이 N% 이상이 되면 모두 판다.
           닿지 않으면 장 끝(시험대의 마지막 값 − 1칸)까지 든다. 손실 한도는 없다(넣으면 1분봉 어림에서 모두 나빠졌다).
계산은 h5_fit(entry "open", gate "b")과 같다. N은 0.3(어림수, 0.33으로 올리면 KODEX 레버리지 찾는 날 하루가 +0.3 언저리 → −4.8%로 뒤집힌다).
기댓값은 0 근처다: 닿을 확률이 본전에 필요한 확률(약 90%)과 비슷하다(1분봉 어림 2025-12 ~ 2026-06, r5 보고 참고)."""
import importlib.util
import os

_spec = importlib.util.spec_from_file_location("h5_fit", os.path.join(os.path.dirname(os.path.abspath(__file__)), "h5_fit.py"))
_fit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fit)

PARAMS = dict(_fit.PARAMS, gate="b", entry="open", t0=1, n=100, N=0.3, L=None)


def make(prm):
    return _fit.make(dict(PARAMS, **prm))
