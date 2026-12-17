"""규칙 엔진: 전체 규칙(틱띠기) 하나 + 예외 규칙(조건식 → 행동) 여러 개. 규칙 파일을 고쳐 가며 과거 체결에 대입한다.

규칙 파일(JSON)
  {
    "name": "v1", "note": "설명",
    "base": {"up": 3, "g": 5, "lots": 100},          전체 규칙: 저점에서 up칸 반등하면 1주 매수 → 산 값 + g칸에 매도, 최대 lots주
                                                     (cap_lots: 예외로 lots를 늘리는 규칙이면, 손익 %의 분모로 쓸 가장 큰 수)
    "exceptions": [                                    예외 규칙: 위에서부터 차례로 본다. 뒤에 있는 것이 앞의 것을 덮어쓴다
      {"name": "거래량 실린 하락이면 60분 쉼", "when": "vr >= 2 and r5 <= -0.3", "do": {"rest": 60}}
    ]
  }

조건식(when)에 쓸 수 있는 값 — 1분이 끝날 때마다 다시 계산하고, 그 다음 1분 동안 적용한다
  장 시작 전에도 한 번 본다(t = 0). 그때는 그날 시작 전에 아는 값(gap, prev_ret, pup 등)만 있고 장중 값은 0이거나 없다.
  그래서 "gap <= -2 → 오늘 중단"처럼 날을 고르는 규칙은 첫 체결부터 적용된다.
  시장   t 장 시작 뒤 몇 분 · hhmm 시각(예 1030) · day_ret 시가 대비 % · from_high 그날 고가에서 떨어진 % · from_low 저가에서 오른 %
         vwap 그날 평균가 대비 % · r1 r5 r15 r30 직전 n분 등락 % · vr 거래량 배수(직전 5분 ÷ 그 앞 60분의 5분 평균)
         low30 직전 30분 저가를 깼는가 · high30 고가를 넘었는가 · range30 직전 30분 고저 폭 % · rsi1 rsi5 1분·5분봉 RSI(14)
         gap 밤사이 간격 % · prev_ret 전날 낮 등락 % · vol5 직전 5일 평균 고저 폭 %
         ma20 ma60 전날 종가가 직전 20·60일 평균보다 몇 % 위인가 · ret5 직전 5거래일 등락 % · dow 요일(0 월 ~ 4 금)
  내 상태 held 들고 있는 수 · under 들고 있는 것의 평균 평가손 %(물려 있으면 +) · deep 가장 깊이 물린 것의 칸 수
         pnl 오늘 손익 %(평가손 포함, 최대 투입 금액 대비) · wins 오늘 익절 수 · cuts 오늘 정리(손절)한 수 · buys 오늘 매수 수
         since_win 마지막 익절 뒤 지난 분(익절이 아직 없으면 첫 매수 뒤 지난 분, 매수도 없으면 0)
  밖에서 넣는 값(Book(extra=…)): 예) pup 장 시작 전에 계산한 '오늘 오를 확률'(sim/study_dayup.py). 없는 이름을 쓴 조건은 거짓으로 본다.
  아직 값이 없으면(장 초반) None이다. None과 비교하면 그 조건은 거짓으로 본다.

행동(do)
  rest: N        지금부터 N분 동안 새로 사지 않는다          stop_day: true   오늘은 더 사지 않는다
  g: N           새로 사는 것의 익절 칸 수                    up: N            매수 신호 칸 수
  lots: N        들고 있을 수 있는 최대 수(넘으면 새로 안 삼)
  cut_all: true  들고 있는 것을 지금 전부 시장가로 판다       cut_depth: N     N칸 넘게 물린 것만 지금 판다
  cut_age: N     산 지 N분 넘은 것만 지금 판다
  stop: N        이 1분 동안, N칸 빠지는 것은 바로 손절        maxage: N        이 1분 동안, 산 지 N분 넘은 것은 바로 정리
  add: M         물타기: 지금 들고 있는 수의 M배를 시장가로 더 산다(예: 1.0이면 같은 수만큼). 아래 '물타기와 한꺼번에 탈출' 참고
  add_to: X      물타기: 평균 산 값이 지금 값보다 X% 위까지 내려오도록, 필요한 만큼 산다(한도 max_shares 안에서). X% 반등하면 탈출할 수 있게 맞추는 것

물타기와 한꺼번에 탈출
  add가 서면 그 1분이 끝난 직후에 한 번 더 산다. 이때 물려 있는(지금 값보다 비싸게 산) 것들과 새로 산 것을 한 묶음으로 합친다.
  묶음의 평균 산 값 + escape칸에 매도를 걸고, 거기에 닿으면 묶음 전체를 한 번에 판다(탈출). 탈출하면 다시 평소대로 한다.
  묶음이 있는 동안에는 새 틱띠기 매수를 하지 않는다(pool_scalp를 1로 두면 한다). 묶음은 장 끝에 남으면 그날 정리한다.
  조건식으로 단계를 준다. 예) "held >= 5 and rsi1 <= 20" → add 1.0, 그 아래에 "held >= 5 and rsi1 <= 15" → add 2.0 (뒤의 것이 덮어쓴다)
  전체 규칙(base)에 적는 값: max_shares 묶음까지 합쳐 들 수 있는 최대 수(손익 %의 분모가 된다) · max_adds 한 번의 탈출까지 물타기 횟수(기본 3)
       add_gap 직전 물타기보다 이만큼(칸) 더 내려와야 또 탄다(기본 2) · escape 평균 산 값 위 몇 칸에서 탈출(기본 1) · escape_stop 1이면 탈출한 뒤 그날 중단
  조건식에 쓸 수 있는 값이 는다: pool 묶음의 수 · adds 이번 묶음의 물타기 횟수 · escapes 오늘 탈출한 횟수 · rsi3 3분봉 RSI · rsi1p 1분 전의 rsi1

체결 가정은 signal_sim과 같다(cons=True 보수적 / False 낙관적). 장 끝에 남은 것은 마지막 체결가 − 1칸에 정리.

줄 서기 체결(queue > 0) — 한 칸이 큰 종목(호가 간격이 거의 늘 1칸, 칸마다 수만 ~ 수십만 주가 쌓여 있는 종목)에서 쓴다
  보수적(그 값을 넘어서 체결돼야 팔림)과 낙관적(그 값에 한 번만 찍혀도 팔림)의 차이가 한 칸 = 0.1%나 되므로 그 사이를 따로 잰다.
  · 체결 방향은 값의 움직임으로 짐작한다: 직전과 다른 값보다 높게 찍혔으면 매수 체결(매도호가에서 체결), 낮으면 매도 체결.
  · 매수: 시장가. 매수 체결로 찍힌 값이면 그 값(= 매도호가), 아니면 한 칸 위. 그 뒤 1초 안에 더 높게 찍혔으면 그 값.
  · 매도: 걸어 둔 값에 매수 체결로 찍힌 수량이 queue주(내 앞에 서 있던 줄)를 채우면 팔림. 그 값을 넘어서 찍히면 바로 팔림.
  · 정리·장 끝: 매수호가(매도 체결로 찍힌 값이면 그 값, 아니면 한 칸 아래).
  day는 prepare_q() 결과여야 한다.
"""
import json
import math

from . import signal_sim as _S
from .lab import FEE, TICK

BASE_DEFAULT = {"up": 3, "g": 5, "lots": 100, "stop": 0, "maxage": 0, "max_shares": 0, "max_adds": 3, "add_gap": 2, "escape": 1, "escape_stop": 0, "pool_scalp": 0}
PARAM_KEYS = ("up", "g", "lots", "stop", "maxage")


def prepare_q(rows, tick=TICK):
    """signal_sim.prepare()에 체결 수량과 짐작한 체결 방향(+1 매수 체결, −1 매도 체결)을 붙인다. 줄 서기 체결용."""
    secs, lv, hi, lo, bad = _S.prepare(rows, tick)
    vol, ps, pl = [], None, None
    for t, p, q in rows:
        if p % tick:
            continue
        s = t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100
        if ps == s and pl == p // tick:
            vol[-1] += q
            continue
        ps, pl = s, p // tick
        vol.append(q)
    assert len(vol) == len(lv)
    side, cur = [], 1
    for i, x in enumerate(lv):
        if i and x != lv[i - 1]:
            cur = 1 if x > lv[i - 1] else -1
        side.append(cur)
    return secs, lv, hi, lo, bad, vol, side


class _Na:
    """값이 없을 때: 어떤 비교든 거짓."""
    def _f(self, *_):
        return False
    __lt__ = __le__ = __gt__ = __ge__ = __eq__ = __ne__ = _f

    def __bool__(self):
        return False


NA = _Na()


def load_rules(path):
    with open(path, encoding="utf-8") as f:
        return compile_rules(json.load(f))


def compile_rules(spec):
    base = dict(BASE_DEFAULT)
    base.update(spec.get("base", {}))
    exc = [(r["name"], compile(r["when"], "<when:%s>" % r["name"], "eval"), dict(r["do"])) for r in spec.get("exceptions", [])]
    return {"name": spec.get("name", ""), "base": base, "exc": exc, "spec": spec}


def _rsi_series(closes, n=14):
    out, au, ad = [None] * len(closes), 0.0, 0.0
    for k in range(1, len(closes)):
        d = closes[k] - closes[k - 1]
        u, dn = (d, 0.0) if d > 0 else (0.0, -d)
        if k <= n:
            au += u / n
            ad += dn / n
            if k < n:
                continue
        else:
            au, ad = (au * (n - 1) + u) / n, (ad * (n - 1) + dn) / n
        out[k] = 100.0 if ad == 0 else 100 - 100 / (1 + au / ad)
    return out


def minute_features(tv, daily=None):
    """끝난 1분봉마다의 시장 상태. i번째 값은 tv[i]가 끝난 뒤(tv[i][0] + 60초)부터 쓴다. daily: 그날 장 시작 전에 아는 값."""
    daily = daily or {}
    out, n = [], len(tv)
    o0 = tv[0][1]
    cv = cpv = 0.0
    hi, lo = -1e18, 1e18
    cvs = [0.0]
    closes = [x[4] for x in tv]
    rsi1 = _rsi_series(closes)
    c5 = closes[4::5]
    rsi5v = _rsi_series(c5)
    rsi3v = _rsi_series(closes[2::3])
    for i, (s, o, h, l, c, v) in enumerate(tv):
        cv += v
        cpv += v * (h + l + c) / 3.0
        cvs.append(cv)
        hi, lo = max(hi, h), min(lo, l)
        f = {"t": (s - tv[0][0]) // 60 + 1, "hhmm": (s + 60) // 3600 * 100 + (s + 60) % 3600 // 60,
             "day_ret": (c / o0 - 1) * 100, "from_high": (hi - c) / c * 100, "from_low": (c - lo) / c * 100,
             "vwap": (c / (cpv / cv) - 1) * 100 if cv else 0.0,
             "r1": (c / tv[i - 1][4] - 1) * 100 if i >= 1 else NA, "r5": (c / tv[i - 5][4] - 1) * 100 if i >= 5 else NA,
             "r15": (c / tv[i - 15][4] - 1) * 100 if i >= 15 else NA, "r30": (c / tv[i - 30][4] - 1) * 100 if i >= 30 else NA,
             "vr": NA, "low30": False, "high30": False, "range30": NA,
             "rsi1": rsi1[i] if rsi1[i] is not None else NA,
             "rsi5": rsi5v[(i + 1) // 5 - 1] if (i + 1) // 5 >= 1 and rsi5v[(i + 1) // 5 - 1] is not None else NA,
             "rsi3": rsi3v[(i + 1) // 3 - 1] if (i + 1) // 3 >= 1 and rsi3v[(i + 1) // 3 - 1] is not None else NA,
             "rsi1p": rsi1[i - 1] if i >= 1 and rsi1[i - 1] is not None else NA,
             "gap": daily.get("gap", NA), "prev_ret": daily.get("prev_ret", NA), "vol5": daily.get("vol5", NA),
             "ma20": daily.get("ma20", NA), "ma60": daily.get("ma60", NA), "ret5": daily.get("ret5", NA), "dow": daily.get("dow", NA)}
        if i >= 19:
            j0 = max(0, i - 64)
            base = (cvs[i - 4] - cvs[j0]) / ((i - 4 - j0) / 5.0)
            if base > 0:
                f["vr"] = (cvs[i + 1] - cvs[i - 4]) / base
        if i >= 10:
            w = tv[max(0, i - 30):i]
            f["low30"] = c < min(x[3] for x in w)
            f["high30"] = c > max(x[2] for x in w)
            f["range30"] = (max(x[2] for x in w) - min(x[3] for x in w)) / c * 100
        out.append(f)
    return out


def daily_context(tv_all, date):
    """그날 장 시작 전에 아는 값: 밤사이 간격, 전날 낮 등락, 직전 5일 평균 고저 폭, 20·60일 평균 대비, 5일 등락, 요일."""
    import datetime
    dates = list(tv_all)
    i = dates.index(date)
    out = {"dow": datetime.date(int(date[:4]), int(date[4:6]), int(date[6:])).weekday()}
    if i == 0:
        return out
    p = tv_all[dates[i - 1]]
    rng = [(max(x[2] for x in tv_all[d]) - min(x[3] for x in tv_all[d])) / tv_all[d][0][1] * 100 for d in dates[max(0, i - 5):i]]
    out.update(gap=(tv_all[date][0][1] / p[-1][4] - 1) * 100, prev_ret=(p[-1][4] / p[0][1] - 1) * 100, vol5=sum(rng) / len(rng))
    closes = [tv_all[d][-1][4] for d in dates[:i]]
    for k in (20, 60):
        if len(closes) >= k:
            out["ma%d" % k] = (closes[-1] / (sum(closes[-k:]) / k) - 1) * 100
    if len(closes) >= 6:
        out["ret5"] = (closes[-1] / closes[-6] - 1) * 100
    return out


def run_day(day, tv, feats, rules, cons=True, trace=None, queue=0, log=None):
    """하루를 돌린다. day: signal_sim.prepare() 결과(queue > 0이면 prepare_q() 결과), tv: 그날 1분봉, feats: minute_features() 결과.
    queue: 줄 서기 체결에서 내 매도 주문 앞에 서 있는 수량(주). 0이면 cons에 따라 보수적 / 낙관적.
    log: 리스트를 주면 끝난 매매를 (산 초, 산 칸, 끝난 초, 판 칸, 'win'|'cut'|'eod')로 쌓는다.
    반환: {pnl 원, pct 최대 투입 금액 대비 %, buys, wins, cuts, left, fired {규칙 이름: 조건이 선 분 수},
           adds 물타기 횟수, escapes 탈출 횟수, pool_left 장 끝에 묶음으로 남은 수}"""
    secs, lv, hi, lo = day[:4]
    vol, side = (day[5], day[6]) if queue else (None, None)
    th = 1 if (cons or queue) else 0
    base, exc = rules["base"], rules["exc"]
    max_sh = base.get("max_shares") or base["lots"]                  # 물타기 묶음까지 합쳐 들 수 있는 최대 수
    cap = (base.get("cap_lots") or max(base["lots"], max_sh)) * lv[0] * TICK      # 손익 %의 분모: 들 수 있는 최대 금액
    pool = [0, 0.0, 0, 0, 0]            # 물타기 묶음: 수, 산 값의 합(칸 × 주), 매도 주문이 살아나는 초, 탈출 값(칸), 남은 앞줄
    adds, adds_day, escapes, last_add = 0, 0, 0, None
    lots = {}                           # 매수 칸 → [매도 주문이 살아나는 초, 산 초, 매도 칸]
    pnl, buys, wins, cuts = 0.0, 0, 0, 0
    fired = {name: 0 for name, _, _ in exc}
    par = dict(base)
    rest_until, stop_day = 0, False
    last_win_t, first_buy_t = None, None
    if exc and feats:                   # 장 시작 전: 그날 시작 전에 아는 값만으로 한 번 본다. 첫 체결부터 적용된다
        f = dict(feats[0])
        f.update(t=0, hhmm=tv[0][0] // 3600 * 100 + tv[0][0] % 3600 // 60, day_ret=0.0, from_high=0.0, from_low=0.0, vwap=0.0, r1=NA, r5=NA, r15=NA, r30=NA,
                 vr=NA, low30=False, high30=False, range30=NA, rsi1=NA, rsi5=NA, rsi3=NA, rsi1p=NA, held=0, under=0.0, deep=0, pnl=0.0, wins=0, cuts=0, buys=0, since_win=0.0,
                 pool=0, adds=0, escapes=0)
        for name, code, do in exc:
            try:
                ok = eval(code, {"__builtins__": {}}, f)
            except (TypeError, NameError):
                ok = False
            if not ok:
                continue
            fired[name] += 1
            for k in PARAM_KEYS:
                if k in do:
                    par[k] = do[k]
            if "rest" in do:
                rest_until = max(rest_until, tv[0][0] + do["rest"] * 60)
            if do.get("stop_day"):
                stop_day = True
    low = lv[0]
    min_t, max_b, oldest = 0, -10 ** 9, 10 ** 12
    fi = 0

    def marks():
        if not lots:
            return 0, -10 ** 9, 10 ** 12
        return min(a[2] for a in lots.values()), max(lots), min(a[1] for a in lots.values())

    def sell_now(keys, i, p):
        nonlocal pnl, cuts
        s = min(p if side[i] < 0 else p - 1, lo[i]) if queue else (min(p - 1, lo[i]) if cons else p)
        for b in keys:
            a = lots.pop(b)
            pnl += (s - b) * TICK - s * TICK * FEE
            if log is not None:
                log.append((a[1], b, secs[i], s, "cut"))
        cuts += len(keys)

    def market(i, p, buy):
        """시장가로 사거나 팔 때의 값(칸)."""
        if buy:
            return max(p if side[i] > 0 else p + 1, hi[i]) if queue else (max(p + 1, hi[i]) if cons else p)
        return min(p if side[i] < 0 else p - 1, lo[i]) if queue else (min(p - 1, lo[i]) if cons else p)

    for i in range(1, len(lv)):
        p, t = lv[i], secs[i]
        while fi < len(feats) and t >= tv[fi][0] + 60:            # 1분이 끝날 때마다 조건식을 다시 본다
            f = dict(feats[fi])
            held = len(lots) + pool[0]
            unreal = (sum((p - b) for b in lots) + p * pool[0] - pool[1]) * TICK
            ref_t = last_win_t if last_win_t is not None else first_buy_t
            deep = max((max(lots) - p) if lots else 0, (pool[1] / pool[0] - p) if pool[0] else 0)
            f.update(held=held, under=((sum(lots) + pool[1]) / held / p - 1) * 100 if held else 0.0, deep=deep,
                     pnl=(pnl + unreal) / cap * 100, wins=wins, cuts=cuts, buys=buys, since_win=(t - ref_t) / 60.0 if ref_t is not None else 0.0,
                     pool=pool[0], adds=adds, escapes=escapes)
            par = dict(base)
            cut_all, cut_depth, cut_age, add = False, 0, 0, 0
            for name, code, do in exc:
                try:
                    ok = eval(code, {"__builtins__": {}}, f)
                except (TypeError, NameError):
                    ok = False
                if not ok:
                    continue
                fired[name] += 1
                for k in PARAM_KEYS:
                    if k in do:
                        par[k] = do[k]
                if "rest" in do:
                    rest_until = max(rest_until, tv[fi][0] + 60 + do["rest"] * 60)
                if do.get("stop_day"):
                    stop_day = True
                cut_all = cut_all or bool(do.get("cut_all"))
                cut_depth = min(cut_depth, do["cut_depth"]) if cut_depth and "cut_depth" in do else (do.get("cut_depth", 0) or cut_depth)
                cut_age = min(cut_age, do["cut_age"]) if cut_age and "cut_age" in do else (do.get("cut_age", 0) or cut_age)
                if "add" in do:
                    add = do["add"]
                if "add_to" in do:
                    add = -do["add_to"]                           # 음수로 적어 둔다: 평균을 지금 값 + 그 %까지 낮추는 물타기
            if lots and (cut_all or cut_depth or cut_age):
                out = [b for b, a in lots.items() if a[0] <= t and (cut_all or (cut_depth and b - p >= cut_depth) or (cut_age and t - a[1] >= cut_age * 60))]
                if out:
                    sell_now(out, i, p)
                    min_t, max_b, oldest = marks()
            if pool[0] and cut_all and pool[2] <= t:              # 묶음도 같이 정리
                sp = market(i, p, False)
                pnl += (sp * pool[0] - pool[1]) * TICK - sp * pool[0] * TICK * FEE
                cuts += pool[0]
                if log is not None:
                    log.append((pool[2], pool[1] / pool[0], t, sp, "cut"))
                pool = [0, 0.0, 0, 0, 0]
                adds, last_add = 0, None
            total = len(lots) + pool[0]
            if add and total and not cut_all and adds < base["max_adds"] and (last_add is None or p <= last_add - base["add_gap"]):
                bp = market(i, p, True)
                if add > 0:
                    qty = max(1, int(round(add * total)))
                else:                                               # 평균 산 값을 지금 값의 (1 + X%)까지 낮추는 데 필요한 수
                    tgt = p * (1 - add / 100.0)
                    cost = pool[1] + sum(b for b in lots if b > p)
                    q0 = pool[0] + sum(1 for b in lots if b > p)
                    qty = int(math.ceil((cost - q0 * tgt) / (tgt - bp))) if tgt > bp and cost > q0 * tgt else 0
                qty = min(qty, max_sh - total)
                if qty >= 1:                                        # 물타기: 물린 것과 새로 산 것을 한 묶음으로
                    for b in [b for b in lots if b > p]:
                        del lots[b]
                        pool[0] += 1
                        pool[1] += b
                    pool[0] += qty
                    pool[1] += qty * bp
                    pnl -= qty * bp * TICK * FEE
                    buys += qty
                    adds += 1
                    adds_day += 1
                    last_add = p
                    pool[2] = t + 2 if (cons or queue) else t
                    pool[3] = int(math.ceil(pool[1] / pool[0] - 1e-9)) + base["escape"]
                    pool[4] = queue
                    if first_buy_t is None:
                        first_buy_t = t
                    min_t, max_b, oldest = marks()
            if trace is not None:
                trace.append((tv[fi][0] + 60, p * TICK, len(lots) + pool[0], round(pnl + (sum((p - b) for b in lots) + p * pool[0] - pool[1]) * TICK), t < rest_until or stop_day, par["g"]))
            fi += 1
        if pool[0] and t >= pool[2]:                              # 묶음의 탈출: 평균 산 값 + escape칸
            hit = p - th >= pool[3]
            if not hit and queue and side[i] > 0 and p == pool[3]:
                pool[4] -= vol[i]
                hit = pool[4] <= 0
            if hit:
                pnl += (pool[3] * pool[0] - pool[1]) * TICK - pool[3] * pool[0] * TICK * FEE
                escapes += 1
                last_win_t = t
                if log is not None:
                    log.append((pool[2], pool[1] / pool[0], t, pool[3], "escape"))
                pool = [0, 0.0, 0, 0, 0]
                adds, last_add = 0, None
                if base["escape_stop"]:
                    stop_day = True
        if lots:
            dirty = False
            if p - th >= min_t:
                for b in [b for b, a in lots.items() if a[2] <= p - th and a[0] <= t]:
                    a = lots.pop(b)
                    pnl += (a[2] - b) * TICK - a[2] * TICK * FEE
                    wins += 1
                    last_win_t = t
                    if log is not None:
                        log.append((a[1], b, t, a[2], "win"))
                dirty = True
            if queue and side[i] > 0 and p >= min_t:              # 내 매도 값에 매수 체결이 찍혔다: 앞줄이 그만큼 줄어든다
                for b in [b for b, a in lots.items() if a[2] == p and a[0] <= t]:
                    a = lots[b]
                    a[3] -= vol[i]
                    if a[3] <= 0:
                        del lots[b]
                        pnl += (p - b) * TICK - p * TICK * FEE
                        wins += 1
                        last_win_t = t
                        dirty = True
                        if log is not None:
                            log.append((a[1], b, t, p, "win"))
            if lots and ((par["stop"] and max_b - p >= par["stop"]) or (par["maxage"] and t - oldest >= par["maxage"] * 60)):
                out = [b for b, a in lots.items() if a[0] <= t and ((par["stop"] and b - p >= par["stop"]) or (par["maxage"] and t - a[1] >= par["maxage"] * 60))]
                if out:
                    sell_now(out, i, p)
                    dirty = True
            if dirty:
                min_t, max_b, oldest = marks()
        if p - low >= par["up"]:
            if t >= rest_until and not stop_day:
                b = market(i, p, True)
                if b not in lots and len(lots) < par["lots"] and (not pool[0] or (base["pool_scalp"] and len(lots) + pool[0] < max_sh)):
                    lots[b] = [t + 2 if (cons or queue) else t, t, b + par["g"], queue]
                    pnl -= b * TICK * FEE
                    buys += 1
                    if first_buy_t is None:
                        first_buy_t = t
                    min_t, max_b, oldest = marks()
            low = p
        elif p < low:
            low = p
    last = (lv[-1] if side[-1] < 0 else lv[-1] - 1) if queue else lv[-1] - 1
    left = len(lots) + pool[0]
    pnl += sum((last - b) * TICK - last * TICK * FEE for b in lots)
    if pool[0]:
        pnl += (last * pool[0] - pool[1]) * TICK - last * pool[0] * TICK * FEE
    if log is not None:
        log.extend((a[1], b, secs[-1], last, "eod") for b, a in lots.items())
        if pool[0]:
            log.append((pool[2], pool[1] / pool[0], secs[-1], last, "eod"))
    return {"pnl": pnl, "pct": pnl / cap * 100, "buys": buys, "wins": wins, "cuts": cuts, "left": left, "fired": fired,
            "adds": adds_day, "escapes": escapes, "pool_left": pool[0]}


def bars_from_ticks(rows):
    """[(HHMMSS, 가격, 수량)] → 1분봉 [(시작 초, 시, 고, 저, 종, 거래량)]. 분봉 파일에 그날이 없거나 덜 찼을 때 쓴다."""
    bars = {}
    for t, p, q in rows:
        s = (t // 10000 * 3600 + t // 100 % 100 * 60 + t % 100) // 60 * 60
        b = bars.get(s)
        if b is None:
            bars[s] = [p, p, p, p, q]
        else:
            b[1], b[2], b[3], b[4] = max(b[1], p), min(b[2], p), p, b[4] + q
    return [(s, b[0], b[1], b[2], b[3], b[4]) for s, b in sorted(bars.items())]


class Book:
    """체결·분봉을 한 번 읽어 두고 규칙을 여러 번 돌린다."""

    def __init__(self, data_dir=None, code="122630", before=None, extra=None):
        """before: 이 날짜(YYYYMMDD)보다 앞선 날만 쓴다(장중에 받아 덜 찬 오늘 자료를 빼는 데 쓴다).
        extra: {날짜: {이름: 값}} — 그날 장 시작 전에 아는 값을 더 넣는다(조건식에서 그 이름으로 쓴다)."""
        import os
        from . import lab, ticks
        d = data_dir or os.path.join(lab.ROOT, "collect", "data")
        self.names, self.days, own = [], [], {}
        for name, (_, rows) in ticks.load_days(d, code).items():
            if (before and name >= before) or ticks.broken(rows):
                continue
            self.names.append(name)
            self.days.append(prepare_q(rows))
            own[name] = rows
        self.tv_all = lab.load_bars_tv(os.path.join(d, "kiwoom_min_%s.csv" % code))
        for n in self.names:                       # 분봉 파일에 없거나 덜 찬 날(틱을 새로 받은 날)은 틱으로 분봉을 만든다
            made = bars_from_ticks(own[n])
            if n not in self.tv_all or len(self.tv_all[n]) < len(made) - 5:
                self.tv_all[n] = made
        self.tv_all = dict(sorted(self.tv_all.items()))
        self.tv = [self.tv_all[n] for n in self.names]
        self.feats = [minute_features(self.tv_all[n], daily_context(self.tv_all, n)) for n in self.names]
        if extra:
            for n, fs in zip(self.names, self.feats):
                add = {k: v for k, v in (extra.get(n) or {}).items() if v is not None}
                for f in fs:
                    f.update(add)
        self.ret = [(d_[1][-1] / d_[1][0] - 1) * 100 for d_ in self.days]

    def run(self, rules, which=None, cons=True, queue=0):
        """which: 날짜 번호 리스트(없으면 전부). 반환: [(날짜, run_day 결과)]"""
        idx = range(len(self.names)) if which is None else which
        return [(self.names[i], run_day(self.days[i], self.tv[i], self.feats[i], rules, cons, queue=queue)) for i in idx]

    def split(self, fit_prefix):
        """날짜가 fit_prefix로 시작하는 날(맞추는 날)과 나머지(처음 보는 날)의 번호."""
        fit = [i for i, n in enumerate(self.names) if n.startswith(fit_prefix)]
        return fit, [i for i in range(len(self.names)) if i not in fit]
