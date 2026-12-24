"""h4_trail_hm — 후보(역할 r4): h4_trail과 같이 팔되(따라 올라가는 손절 4%, 그날 고점에서 0.5% 넘게 아래면 안 삼), 그날 −0.2%면 멈추고,
들고 있을 수 있는 묶음을 '10 + 그날 평가 이익 0.05%마다 1'로 묶는다(번 돈으로만 늘리기). 계산은 h4_manage와 같다."""
from sim.sapal_strats import h4_manage as M

PARAMS = dict(M.PARAMS, nb_hg=0.5, g=0, tr=4.0, dstop=0.2, hm_n0=10, hm_step=0.05)


def make(prm):
    return M.Manage(dict(PARAMS, **prm))
