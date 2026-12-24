"""e1 검사용: 달력 대신 같은 수의 무작위 날(장 시작 전에 정함)에 시가 단일가로 산다. 씨앗은 환경 변수 E1_SEED."""
import os, random
from sim.day_strats.e1_core import S as _S, BASE, BASE_GRID
from sim.day_eval import Buy

PARAMS = {"prob": 0.063}
GRID = dict(BASE_GRID)


class P(_S):
    def at_preopen(self, day, V):
        self.cal_today = None
        r = random.Random("%s-%s" % (os.environ.get("E1_SEED", "0"), day)).random()
        if r < self.p["prob"]:
            self.cal_today = "rnd"
            return [Buy(self.p["code"], self.w(V, self.p["code"]), "close", tag="rnd")]
        return []


def make(p):
    return P(dict(BASE, **p))
