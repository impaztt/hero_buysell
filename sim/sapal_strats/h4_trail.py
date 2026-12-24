"""h4_trail — 후보(역할 r4): 처음 규칙으로 사되 익절 지정가를 걸지 않고, 묶음마다 산 뒤 가장 높았던 값에서 4% 내려오면 판다(이긴 것을 길게 들기).
그날 고점에서 0.5% 넘게 내려와 있으면 사지 않고(§4-51 g1_trend 'hi_gap'), 그날 평가 손익이 −0.3%가 되면 모두 팔고 그날 멈춘다.
계산은 h4_manage와 같다(매개변수만 고정). 모양: 많은 날 −0.3% 안팎, 추세가 강한 날 몇 번 크게(복권 모양)."""
from sim.sapal_strats import h4_manage as M

PARAMS = dict(M.PARAMS, nb_hg=0.5, g=0, tr=4.0, dstop=0.3)


def make(prm):
    return M.Manage(dict(PARAMS, **prm))
