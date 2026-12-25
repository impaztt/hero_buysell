"""팀 9 · exit — 종가에 팔지 않고 넘기기(X2 · X3)를 시험대(sim/day_eval.py)에서 따로 돌려 보는 전략. 주문 없음.
찾는 기간(2021-01 ~ 2025-06)의 결과는 '안 됨'이다(collect/data/team9/exit/registry.md, sim/t9/exit_carry.py). 이 파일은 그 계산을 시험대로 맞대 보려고 둔다.

rule
  "none"    지금 규칙 그대로(base_cal2와 같은 값이 나와야 한다)
  "always"  산 날마다 종가에 팔지 않고 넘긴다. 다음 날 판정이 산다면 그대로 들고(모자란 만큼만 9시 1분에 더 산다), 쉰다면 9시 1분에 판다
  "pup"     오늘 pup2 ≥ a + da인 날만 넘긴다        "gap"  '크게 오른 시작' 다리(간격 ≥ g × 하루 폭)로 산 날만        "prev"  어제도 산 날만
  "loss"    손실로 끝난 산 날(종가 < 산 값)은 다음 날 시가 단일가까지 든다. "clv" 종가 위치 ≤ 0.25, "deep" 그날 손익 ≤ −0.5 × vol5
시험대의 한계 때문에 sim/t9/exit_carry.py와 다른 점(모두 이 후보에 불리한 쪽)
  · 넘긴 것이 오늘 넣을 돈보다 많아도 줄여 팔지 않는다(시험대의 Sell은 통째로만 판다).
  · 밤 B와 겹친 밤을 빼지 않는다(장 끝에 조건을 보고 '종가 단일가 그대로' 파는 길이 시험대에 없다: at_close의 Sell은 반 칸 + 0.05%를 문다).
  · "loss" · "clv" · "deep"은 종가에 팔고 장 끝에 다시 사는 것으로 친다(사는 값의 불리함 + 수수료 두 번을 더 문다). 실제로는 팔지 않고 들면 되므로 아래쪽 어림이다.
  · 넘긴 다음 날이 '산다'인데 그날은 넘기는 조건이 아니면, 장 끝에 at_close의 Sell(반 칸 + 0.05% 불리)로 판다.

  DAY_EVAL_LOCK=20250630 python3 -m sim.day_eval sim/day_strats/t9_exit_carry.py --from 20210101 --params '{"rule":"always"}'
"""
from sim.day_eval import Buy, Sell

PARAMS = {"code": "233740", "frac": 1.0, "a": None, "g": None, "rule": "always", "da": 0.03}
GRID = {}
TAG = "t9carry"


class S:
    def __init__(self, p):
        self.p = p
        self.last_go = False          # 어제 산 날이었나
        self.today = None             # 오늘 산 것 (산 값, 넣은 비율)

    def judge(self, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return False, None, None, None
        plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        if a is None:
            return False, None, None, None
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        lp, lg = P["pup2"] >= a, gz >= g
        return (lp or lg), ("PG" if lp and lg else "P" if lp else "G" if lg else None), P["pup2"], a

    def at_open(self, day, V):
        code, rule = self.p["code"], self.p["rule"]
        go, leg, pup2, a = self.judge(V)
        held = [q for q in V.positions() if q["tag"] == TAG]
        prev, self.last_go, self.today = self.last_go, go, None
        if not go:
            return [Sell(q["id"]) for q in held]
        o = V.open(code)
        if o is None:
            return []
        E = V.equity()
        H = sum(V.book.pos[q["id"]]["qty"] * o for q in held) / E if E > 0 else 0.0
        w = self.p["frac"] * V.vw(code)
        carry = (rule == "always" or (rule == "pup" and pup2 >= a + self.p["da"]) or (rule == "gap" and leg in ("G", "PG")) or (rule == "prev" and prev))
        self.carry = carry
        v5 = V.vol5(code) or 3.0
        from sim.day_eval import SLIP_K, half_tick
        self.today = (o * (1 + (SLIP_K * v5 + half_tick(o)) / 100), w, v5)
        if w - H > 1e-9:
            return [Buy(code, w - H, None if carry else "close", tag=TAG if carry else "cal2")]
        return []

    def at_close(self, day, V):
        code, rule = self.p["code"], self.p["rule"]
        out = []
        if self.today is None:
            return out
        if rule in ("none", "always", "pup", "gap", "prev") and not getattr(self, "carry", False):
            out += [Sell(q["id"]) for q in V.positions() if q["tag"] == TAG]      # 넘겨 온 것인데 오늘은 넘기는 조건이 아님
        if rule in ("loss", "clv", "deep"):
            px, w, v5 = self.today
            b = V.bar(code, 0)
            if b and b[3]:
                o, h, l, c = b[0], b[1], b[2], b[3]
                pnl = (c / px - 1) * 100
                pos = (c - l) / (h - l) if h > l else 0.5
                if (rule == "loss" and pnl < 0) or (rule == "clv" and pos <= 0.25) or (rule == "deep" and pnl <= -0.5 * v5):
                    out.append(Buy(code, w, ("open", 1), tag="t9night"))
        return out


def make(p):
    return S(p)
