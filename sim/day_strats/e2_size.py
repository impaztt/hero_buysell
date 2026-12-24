"""e2: 같은 날(지금 규칙의 판정)에 넣는 돈만 바꾼다.

판정은 base_cal2와 같다. ag="wf"(기본)면 그해 a · g = base_cal2 --wf(DAY_EVAL_LOCK=20250630)가 해마다 고른 값
(2022 · 2023 0.58 · 0.8, 2024 · 2025 0.58 · 0.5. 고르는 데 쓰는 2020 · 2021년에는 2022년 값). 그래서 산 날이 base_cal2 --wf와 같다.
ag="plan"이면 rethink.json의 그해 기준(2022년이 0.58 · 안 씀으로 달라 산 날이 줄어든다).
넣는 돈 w = cap × s(출렁임) × c(확신)
  s(출렁임): vk가 99면 1(출렁임에 안 맞춤). 아니면 min(1, vk × 앞 2년 하루 폭 가운데 값 ÷ 직전 5일 하루 폭).
             vk = 1이면 지금 규칙의 vw와 같다. vk가 클수록 아주 출렁일 때만 줄인다.
  mode "x"  : cap × s      (지금 규칙: 퇴직연금 0.7 × vw)
  mode "min": min(cap, s)  (퇴직연금에서 출렁임으로 줄인 값이 0.7보다 크면 0.7까지만 — 줄이는 것과 한도를 따로 셈)
  c(확신): weak(약한 날 = pup2 < a + da 이고 간격 조건도 아님)에 곱하는 값. 1이면 안 바꿈.
codes: 여러 종목에 똑같이 나눠 산다(예: "229200,232080").
sm: 0보다 크면 산 값에서 sm × 직전 5일 하루 폭(%)만큼 내려가면 그날 판다(손절, 시험대의 stop. 같은 날 저가로 판단).
rn: 0보다 크면 지난 rn번의 하는 날 순수익(그 종목 9시 1분 → 종가, 비용 뺌) 평균이 rth(%) 미만일 때 넣는 돈에 rcut을 곱한다(전략 성적 브레이크).
dd: 0보다 크면 계좌가 가장 높았던 때보다 dd% 넘게 줄어 있으면 넣는 돈에 ddcut을 곱한다.
cd: 1이면 퇴직연금에서 남는 몫(1 − cap)을 CD금리 ETF에 늘 둔다(장 시작 전 시가에 사고, 60거래일마다 판 다음 날 다시 삼).
"""
from sim.day_eval import Buy, SLIP_K, half_tick, FEE

AG_WF = {"2020": (0.58, 0.8), "2021": (0.58, 0.8), "2022": (0.58, 0.8), "2023": (0.58, 0.8), "2024": (0.58, 0.5), "2025": (0.58, 0.5)}
PARAMS = {"ag": "wf", "code": "233740", "codes": "", "a": None, "g": None, "cap": 1.0, "mode": "x", "vk": 1.0, "weak": 1.0, "da": 0.03,
          "sm": 0.0, "rn": 0, "rth": 0.0, "rcut": 0.5, "dd": 0.0, "ddcut": 0.5, "cd": 0, "cd_codes": "459580,357870"}
GRID = {"vk": [1.0, 1.25, 1.5, 2.0, 99.0]}


class S:
    def __init__(self, p):
        self.p = p
        self.codes = [c for c in (p["codes"] or p["code"]).split(",") if c]
        self.hist = []        # 지난 하는 날들의 순수익(첫 종목)
        self.sig_today = None
        self.peak = 1.0

    def _s(self, V, code):
        if self.p["vk"] >= 99:
            return 1.0
        ref, cur = V.D.vw_ref(code, V.day[:4]), V.vol5(code)
        return 1.0 if not ref or not cur else min(1.0, self.p["vk"] * ref / cur)

    def at_preopen(self, day, V):
        if not self.p["cd"]:
            return []
        if any(x["tag"] == "cd" for x in V.positions()):
            return []
        ok = V.codes()
        for c in self.p["cd_codes"].split(","):
            if c in ok:
                return [Buy(c, round(1.0 - self.p["cap"], 6), None, tag="cd")]
        return []

    def at_open(self, day, V):
        P = V.pup()
        if not P or P.get("pup2") is None:
            return []
        if self.p["ag"] == "wf" and day[:4] in AG_WF:
            plan = dict(zip(("a", "g"), AG_WF[day[:4]]))
        else:
            plan = V.plan() or {}
        a = self.p["a"] if self.p["a"] is not None else plan.get("a")
        g = self.p["g"] if self.p["g"] is not None else plan.get("g")
        if a is None:
            return []
        gz = P["gap"] / P["vol5"] if P.get("vol5") else 0.0
        if not (P["pup2"] >= a or gz >= g):
            return []
        weak = P["pup2"] < a + self.p["da"] and gz < g
        cf = self.p["weak"] if weak else 1.0
        self.sig_today = day
        rn = int(self.p["rn"])
        if rn > 0 and len(self.hist) >= rn and sum(self.hist[-rn:]) / rn < self.p["rth"]:
            cf *= self.p["rcut"]
        if self.p["dd"] > 0:
            E = V.equity()
            if E < self.peak * (1 - self.p["dd"] / 100):
                cf *= self.p["ddcut"]
        out = []
        n = len(self.codes)
        for c in self.codes:
            s = self._s(V, c)
            w = self.p["cap"] * s if self.p["mode"] == "x" else min(self.p["cap"], s)
            stop = self.p["sm"] * (V.vol5(c) or 3.0) if self.p["sm"] > 0 else None
            out.append(Buy(c, w * cf / n, "close", stop=stop, tag="e2"))
        return out


    def at_close(self, day, V):
        E = V.equity()
        self.peak = max(self.peak, E)
        if self.sig_today == day:
            c = self.codes[0]
            o, cc = V.open(c), V.close(c)
            if o and cc:
                px = o * (1 + (SLIP_K * (V.vol5(c) or 3.0) + half_tick(o)) / 100)
                self.hist.append((cc * (1 - FEE / 100)) / (px * (1 + FEE / 100)) * 100 - 100)
        return []


def make(p):
    return S(p)
