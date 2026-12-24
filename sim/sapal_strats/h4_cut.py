"""h4_cut — 후보(역할 r4, 덜 잃기 쪽): 처음 규칙(신호 3칸 · 익절 5칸) + 그날 고점에서 0.5% 넘게 아래면 안 삼 + 산 뒤 2분 안에 안 팔린 묶음은 시장가로 정리하고 1시간 쉼.
물린 묶음은 거의 없어지지만 익절 비율도 무너진다(코스닥 쪽 50 ~ 60%). 계산은 h4_manage와 같다."""
from sim.sapal_strats import h4_manage as M

PARAMS = dict(M.PARAMS, nb_hg=0.5, cut_t=120, cool=3600)


def make(prm):
    return M.Manage(dict(PARAMS, **prm))
