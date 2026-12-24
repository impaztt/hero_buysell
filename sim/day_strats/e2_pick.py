"""e2: 같은 날(지금 규칙의 판정, e2_size와 같음)에 '무엇을' 살지를 그날 앞의 자료로 고른다.

후보: 이 계좌에서 오늘 살 수 있고(거래대금 ≥ amt억) 구분 tabs에 드는 종목. 퇴직연금이면 퇴직연금 가능 종목만.
점수 score
  "beta"  : 직전 n_b거래일 종가 → 종가 수익의 KODEX 코스닥150(229200) 대비 베타. 상관이 rho 미만이면 뺀다.
  "sig"   : 지난 '하는 날'들의 그 종목 9시 1분 → 종가 순수익(비용 뺌) 합 ÷ (날 수 + n0). n_min날 넘게 쌓인 것만.
            이 기록은 전략이 2020-01부터 스스로 쌓는다(그날 장 끝에 적음, 그날 판단에는 안 씀).
  "sigb"  : sig와 같은데 순수익을 그날 229200 순수익 × 베타로 뺀 나머지(종목 고유의 몫) + 베타 × 하는 날 229200 평균.
위 k개를 똑같이 나눠 산다. 넣는 돈 합 = cap × s(출렁임, 종목마다 vk, 99면 안 맞춤).
base_code가 주어지면 그 종목에 base_w만큼 먼저 넣고 나머지를 고른 종목에 나눈다.
"""
import math
from sim.day_eval import Buy, SLIP_K, half_tick, FEE

AG_WF = {"2020": (0.58, 0.8), "2021": (0.58, 0.8), "2022": (0.58, 0.8), "2023": (0.58, 0.8), "2024": (0.58, 0.5), "2025": (0.58, 0.5)}
PARAMS = {"tabs": "123", "amt": 10.0, "score": "beta", "k": 1, "n_b": 60, "rho": 0.0, "n0": 10, "n_min": 15, "cap": 1.0, "vk": 99.0,
          "base_code": "", "base_w": 0.0, "excl": "커버드콜,채권혼합"}
GRID = {"k": [1, 2, 3], "score": ["beta", "sig", "sigb"]}


def _beta(V, code, ref, n):
    a = V.hist(code, n + 1, "c")
    b = V.hist(ref, n + 1, "c")
    xs, ys = [], []
    for j in range(1, n + 1):
        if a[j] and a[j - 1] and b[j] and b[j - 1]:
            ys.append(a[j] / a[j - 1] - 1)
            xs.append(b[j] / b[j - 1] - 1)
    if len(xs) < n * 0.6:
        return None, None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 0 or vy <= 0:
        return None, None
    cv = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return cv / vx, cv / math.sqrt(vx * vy)


class S:
    def __init__(self, p):
        self.p = p
        self.tabs = set(int(x) for x in str(p["tabs"]))
        self.excl = [x for x in p["excl"].split(",") if x]
        self.rec = {}          # code -> [순수익 합, 날 수, 고유 몫 합]
        self.today = None      # (i, {code: beta})
        self.ref_sum = [0.0, 0]

    def _sig(self, V, day):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return False
        a, g = AG_WF.get(day[:4], (None, None))
        if a is None:
            plan = V.plan() or {}
            a, g = plan.get("a"), plan.get("g")
        if a is None:
            return False
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        return P["pup2"] >= a or gz >= g

    def _s(self, V, code):
        if self.p["vk"] >= 99:
            return 1.0
        ref, cur = V.D.vw_ref(code, V.day[:4]), V.vol5(code)
        return 1.0 if not ref or not cur else min(1.0, self.p["vk"] * ref / cur)

    def _universe(self, V):
        out = []
        for c in V.codes(self.p["amt"]):
            m = V.meta(c)
            if m["tab"] not in self.tabs or any(x in m["name"] for x in self.excl):
                continue
            out.append(c)
        return out

    def at_open(self, day, V):
        self.today = None
        if not self._sig(V, day):
            return []
        U = self._universe(V)
        betas = {}
        for c in U:
            b, r = _beta(V, c, "229200", self.p["n_b"])
            if b is not None:
                betas[c] = (b, r)
        self.today = (day, U, betas)
        sc = self.p["score"]
        cand = []
        rm = self.ref_sum[0] / self.ref_sum[1] if self.ref_sum[1] else 0.0
        for c, (b, r) in betas.items():
            if r < self.p["rho"]:
                continue
            if sc == "beta":
                cand.append((b, c))
            else:
                R = self.rec.get(c)
                if not R or R[1] < self.p["n_min"]:
                    continue
                if sc == "sig":
                    cand.append((R[0] / (R[1] + self.p["n0"]), c))
                else:
                    cand.append((R[2] / (R[1] + self.p["n0"]) + b * rm, c))
        cand.sort(reverse=True)
        picks = [c for _, c in cand[: self.p["k"]]]
        out = []
        tot = self.p["cap"]
        if self.p["base_code"]:
            bw = self.p["base_w"] * tot
            out.append(Buy(self.p["base_code"], bw * self._s(V, self.p["base_code"]), "close", tag="e2base"))
            tot -= bw
        if not picks and self.p["base_code"]:
            return out
        if not picks:
            return []
        for c in picks:
            out.append(Buy(c, tot / len(picks) * self._s(V, c), "close", tag="e2pick"))
        return out

    def at_close(self, day, V):
        if not self.today or self.today[0] != day:
            return []
        _, U, betas = self.today
        def net(c):
            o, cc = V.open(c), V.close(c)
            if not o or not cc:
                return None
            v5 = V.vol5(c) or 3.0
            px = o * (1 + (SLIP_K * v5 + half_tick(o)) / 100)
            return (cc * (1 - FEE / 100)) / (px * (1 + FEE / 100)) * 100 - 100
        r0 = net("229200")
        if r0 is None:
            return []
        self.ref_sum[0] += r0
        self.ref_sum[1] += 1
        for c in U:
            r = net(c)
            if r is None:
                continue
            b = betas.get(c, (1.0, 0))[0]
            R = self.rec.setdefault(c, [0.0, 0, 0.0])
            R[0] += r
            R[1] += 1
            R[2] += r - b * r0
        return []


def make(p):
    return S(p)
