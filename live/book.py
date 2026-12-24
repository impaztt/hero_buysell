"""가상 계좌 장부(주문 없음, §4-57). 추천 구성 둘을 실제 장중 시세로 '했다면'을 원 단위로 굴린다. 주문 API를 부르지 않고 키도 쓰지 않는다.

  일반 gen       233740 낮 100% × 출렁임 비율, 밤 B 50% × 출렁임 비율
  퇴직연금 pen   229200 낮 70% × 출렁임 비율, 밤 B 50% × 출렁임 비율, 처음 돈의 30%는 늘 따로 둔다(CD금리 ETF 몫. 이자는 넣지 않는다)

모의 주문을 붙일 때 그대로 쓸 수 있게 '주문할 일(order)'과 '체결'을 나눠 적는다(§4-56의 풀 것).
  · 파는 때는 체결이 아니라 시계로 정한다: 낮에 산 것은 15:20, 밤에 산 것은 다음 날 09:00 앞.
  · 주문할 일은 하루 · 종류마다 하나뿐인 이름(예 20261223:day:buy)을 갖고, 체결을 셈하기 전에 파일에 먼저 적는다. 다시 켜도 두 번 사지 않고, 산 것을 잊지 않는다.
  · 하루 손실 한도(사용자가 2026-12-22에 정함: 계좌의 −20%): 전날 끝 돈과 견줘 평가손까지 넣어 재고, 닿으면 다 팔고 그날은 밤까지 새로 사지 않는다. −10%에서는 알리기만 한다.
  · 파는 일은 어떤 멈춤으로도 막지 않는다. 사는 일은 값 이상 · 끊김 · 한도 · STOP 파일 · 늦음 가운데 하나라도 있으면 하지 않는다.
  · 값을 모르면 사지 않는다(지수 · VIX · 전날 종가가 없거나 옛것이면 밤에 사지 않는다).
밤에는 한도를 지킬 수 없다: 밤사이 값이 뛰면 시가에 판 뒤에야 안다. 그래서 밤에 넣는 돈의 크기가 밤의 한도다.
"""
import datetime
import json
import math
import os

FEE = 0.00015
SETUPS = {"gen": {"name": "일반", "code": "233740", "day": 1.0, "night": 0.5, "cap": 1.0, "keep": 0.0},
          "pen": {"name": "퇴직연금", "code": "229200", "day": 0.7, "night": 0.5, "cap": 0.7, "keep": 0.3}}
LIMIT = {"day_loss_pct": 20.0,      # 하루 손실 한도(계좌 %). 사용자가 정함(2026-12-22)
         "warn_pct": 10.0,          # 이만큼이면 알리기만
         "buy_window_sec": 600,     # 시가 뒤 이 안에서만 산다
         "stale_sec": 120,          # 들고 있는데 체결이 이만큼 없으면 알린다
         "idx_max_age": 60,         # 밤 판정에 쓰는 지수 값의 나이(초)
         "px_max_age": 180}         # 밤에 넣는 수량을 정하는 ETF 값의 나이(초): 지수만 새것이고 ETF 체결이 멈춘 채면 옛 값으로 수량을 정하게 된다(팀 8 book-parity B3)


def _t(hhmm):
    return int(hhmm[:2]) * 3600 + int(hhmm[2:]) * 60


def tick(p):
    return 5 if p >= 2000 else 1


class Book:
    def __init__(self, path, day, capital=10_000_000, prev_close=None, weight=None, night=None, note=None, shift=(0, 0), late=False, closed=None, close_of=None):
        """path: 상태 파일(None이면 파일에 남기지 않음). prev_close(종목) → 전날 종가, weight(종목) → 출렁임 비율(0 ~ 1), night: 아침 준비가 준 밤 판정 재료,
        note(종류, 시각, **값): 기록 · 알림을 맡는 쪽, late: 장이 열린 뒤에 처음 켰는가(기록용),
        closed(날) → 장이 열리지 않은 날인가(True 휴장일 · 주말, False 장날, None 모름). 안 주면 일봉이 있는지로만 가린다,
        close_of(종목, 날) → 그날의 종가(없으면 None). 프로그램이 하루 넘게 쉬어 가장 새 일봉이 장부의 마지막 날보다 뒤일 때만 묻는다. 안 주면 그런 날은 맞추지 않는다"""
        self.path, self.day, self.weight, self.night, self.note = path, day, weight or (lambda c: None), night, note or (lambda *a, **k: None)
        self.closed, self.close_of = closed, close_of
        self.owed, self._owed_at = {}, None                            # 아직 적지 못한 알림 {열쇠: [글, 생긴 날]}. 한 번이라도 쓰기가 실패한 것은 장부 파일(s["owed"])에도 남는다
        self.off, self.off_c = shift
        self.last, self.idx, self.told, self.nobuy = {}, {}, set(), None
        self._made = []                                                # 지금 다루는 체결을 보고 만든 주문(on_tick이 비우고 _order가 적는다)
        self.pause = (0, None)                                         # (이 시각까지, 까닭): 끊김 · 값 튐처럼 저절로 풀리는 매수 금지. 메모리에만 둔다(다시 켜면 풀린다)
        self.s = self._load() or {"v": 1, "day": None, "start": day, "cap": capital, "acc": {k: {"cash": capital * (1 - c["keep"]), "keep": capital * c["keep"], "legs": {}, "orders": {}, "eq": [], "trades": []} for k, c in SETUPS.items()}}
        # 적다가 실패한 알림은 장부 파일에도 남긴다: 메모리에만 두면 여는 도중에 다시 연 장부(open_book) · 하루의 마지막 시계 · 죽은 프로세스의 빚이 사라진다(검토 6).
        # 파일에 남는 것은 한 번이라도 쓰기가 실패한 것뿐이다(_pay). 보통의 알림은 적히고 끝나므로 파일에 들어가지 않는다
        self.owed = dict(self.s.get("owed") or {})
        self._owed_disk = set(self.owed)                               # 장부 파일에 적혀 있는 빚의 열쇠(save가 맞춘다). 파일에 없는 빚이 있으면 _retell이 저장해 본다(검토 7)
        if not self.owed:
            self.s.pop("owed", None)
        self.restored = self.s["day"] == day
        if not self.restored:
            self._roll(prev_close or (lambda c: None))

    def adopt(self, old):
        """기록 쓰기 오류 뒤 파일에서 다시 읽은 장부가, 죽지 않은 같은 프로세스의 앞 장부가 알던 것을 이어받는다(ShadowDay._bk).
        파일에 없는 것: 방금까지 본 값 · 지수, 걸린 멈춤, 이미 한 알림, 늦은 장 여부. 가진 것의 평가 값(mark)은 체결마다 메모리에서만 바뀌므로
        파일의 값은 마지막으로 적은 때의 것이다 → 본 값으로 되돌린다(안 그러면 밤 몫의 크기 · 하루 손실 한도가 옛 값으로 셈된다. 검토 2).
        다만 오늘 종가 단일가로 이미 매긴 몫(mark_day = 오늘)은 그대로 둔다: '본 값'은 15:20 앞의 마지막 체결이고 종가 단일가는 on_close로 온다 →
        되돌리면 그날의 끝 돈과 다음 날 아침 돈(하루 손실 한도의 기준)이 (마지막 체결 − 종가) × 든 수량만큼 틀린다(검토 3 A2)."""
        self.last, self.idx, self.told = dict(old.last), dict(old.idx), set(old.told)
        self.owed = dict(old.owed)                                     # 메모리의 것이 맞다(파일의 빚 가운데는 그새 갚은 것이 있을 수 있다)
        self._mark_owed()                                              # 다음 저장 때 파일에도 그대로 남게(다시 읽은 파일에는 앞 장부가 저장하지 못한 빚이 없다)
        self.nobuy, self.pause, self.off, self.off_c = old.nobuy, old.pause, old.off, old.off_c
        for k, c in SETUPS.items():
            p = self.last.get(c["code"])
            if p:
                for g in self.s["acc"][k]["legs"].values():
                    if g.get("mark_day") != self.day:
                        g["mark"] = p[3] or p[1]

    # ---------------------------------------------------------------- 파일
    def _load(self):
        if not self.path or not os.path.exists(self.path):
            return None
        try:
            with open(self.path, encoding="utf-8") as f:
                s = json.load(f)
            assert set(s["acc"]) == set(SETUPS)
            return s
        except (ValueError, KeyError, AssertionError) as e:       # 깨진 장부를 새것으로 덮지 않는다: 가진 것을 모른 채 사는 것이 가장 위험하다
            raise RuntimeError("장부 파일을 읽지 못함(%s: %s) — 손으로 확인할 때까지 가상 매매를 하지 않는다" % (self.path, type(e).__name__))

    def save(self):
        if not self.path:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.s, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        self._owed_disk = set(self.s.get("owed") or {})

    # ---------------------------------------------------------------- 하루 넘기기 · 셈
    def _roll(self, prev_close):
        if self.s["day"] and self.day < self.s["day"]:
            raise RuntimeError("장부는 %s까지 갔는데 %s을 열려고 함" % (self.s["day"], self.day))
        last = self.s["day"]                                           # 장부가 간 마지막 날
        for key in [x for x, v in self.owed.items() if v[1] != self.day and "@" not in x]:
            msg, d0 = self.owed.pop(key)                               # 앞의 날에 끝내 적지 못한 알림: 오늘의 같은 열쇠와 섞이지 않게 이름을 바꾸고, 오늘 첫 시계에서 '그날 것'이라고 밝혀 적는다(검토 6)
            self.owed["%s@%s" % (key, d0)] = ["%s에 적지 못한 알림 — %s" % (d0, msg), d0]
        self._mark_owed()                                              # 여기서 든 빚은 모두 파일에서 온 것이다(같은 글 묶음을 가리키게 한다)
        for k, c in SETUPS.items():
            a = self.s["acc"][k]
            p = prev_close(c["code"])
            p, pday = p if isinstance(p, (tuple, list)) else (p, None)    # (값, 그 일봉의 날)로 받으면 옛 일봉을 가려낸다
            pl = self._close_on(c["code"], last, p, pday)                  # 장부가 간 마지막 날(last)의 종가. 보통은 p 그대로다. 프로그램이 하루 넘게 쉬어 가장 새 일봉이 그 뒤의 날 것이면 그날의 종가를 따로 묻는다(검토 4 a2)
            q, qday = (pl, last) if pl else (p, pday)                      # 맞추기 · 어제의 끝 돈 · 오늘 아침 돈은 모두 이 값으로 매긴다(어제의 끝 돈 = 오늘 아침 돈이 되게)
            self._settle(k, a, last, q, qday)
            if last and not ({"left:" + k, "nosettle:" + k} & self.told):   # 팔았어야 할 날을 넘겨 들고 있는 것(프로그램이 그날 돌지 않았거나 팔기 전에 멈춤): 주문이 남지 않아도 알린다(검토 3 A1 · A4)
                over = [(n, g) for n, g in a["legs"].items() if n == "day" or (pday and pday > g["day"]) or self._open_between(g["day"], self.day)]
                if over:                                               # 낮 몫은 산 날 종가에, 밤 몫은 산 다음 장날 시가에 판다. 그 뒤의 일봉이 있거나(장이 열렸다) 달력에 장날이 끼어 있으면 넘긴 것이다
                    off = self.closed is not None and self.closed(self.day) is True    # 오늘이 휴장일이면 오늘은 팔 수 없다(검토 4 a4: 12-30에 잠들면 12-31 · 01-01에도 '오늘 시가에 판다'고 했다)
                    self.tell("overdue:" + k, None, "%s: 팔았어야 할 날을 넘겨 들고 있음(%s) — 그날 프로그램이 돌지 않았거나 팔기 전에 멈췄다. %s"
                              % (c["name"], " · ".join("%s %d주 · %s에 삼" % ("낮 몫" if n == "day" else "밤 몫", g["qty"], g["day"]) for n, g in over),
                                 "오늘은 휴장일이라 다음 장날 시가에 판다" if off else "오늘 시가에 판다(늦게 떴으면 바로)"))
            idle = all(o["side"] == "sell" and o.get("how") == "open" and o.get("st") == "new" for o in a["orders"].values())   # 남은 것이 못 판 시가 매도뿐
            bar, cal = bool(pl), (self.closed(last) if self.closed is not None and last else None)                             # 어제의 일봉이 있는가 · 달력으로 휴장일인가(True 휴장 · False 장날 · None 모름)
            was_open, shut = bar or cal is False, not bar and cal is True
            row = next((x for x in a["eq"] if x[0] == last), None) if last else None
            # 어제를 하루로 세는가(끝 줄이 아직 없을 때). 마지막 조건: 든 것이 있고 그날의 일봉이 있으면 센다 — 장날에 장부를 열자마자(첫 시계 앞에) 죽으면 판정도 주문도 없어
            # 세지 않았는데, 일봉은 있어 그날 종가로 다시 매겼다 → 그날의 손익이 어느 줄에도 없었다(검토 6: 끝 돈 9,999,251 대 아침 돈 9,499,651)
            count = bool(last) and row is None and (self.s.get("decision") is not None or any(last in (x.get("in"), x.get("out")) for x in a["trades"])
                                                    or bool(a["orders"] and (was_open or (not idle and not shut))) or (bool(a["legs"]) and bar))
            stale = any(g.get("mark_day") != last for g in a["legs"].values())    # 든 것 가운데 어제 종가 단일가를 직접 받지 못한 몫이 있는가
            # 세지 않는 날(휴장일처럼 줄도 그날의 일봉도 없는 날)을 건널 때는 든 것의 값을 다시 매기지 않는다: 그날에는 아무 일도 없었으므로 오늘 아침 돈 = 마지막 줄의 끝 돈이어야 한다.
            # 다시 매기면, 그 앞이나 뒤의 장날을 프로그램이 하루 쉰 때 그 사이의 손익이 어느 날의 줄에도 남지 않는다(검토 5: 12-30 밤 매수 → 12-31 돎 → 01-04 쉼). 그 손익은 파는 날의 것으로 적힌다
            keepm = bool(last) and row is None and not count and not bar and bool(a["eq"])
            for g in a["legs"].values():
                if g.get("mark") and (g.get("mark_day") == last or keepm):   # 그날 종가 단일가를 직접 받아 매긴 몫은 그 값 그대로 둔다(팀 8 rev-new):
                    continue                                           # 로컬 일봉이 하루 늦으면(어제 daily.sh를 안 돌림) '전날 종가'가 그제 값이라 아침 돈(eq0) · 하루 손실 한도의 기준이 어긋난다
                fresh = q and (qday is None or qday >= g["day"])        # 일봉이 그 몫을 산 날보다 옛것이면 쓰지 않는다(팀 8 rollover)
                g["mark"] = (q if fresh else None) or g.get("mark") or g["buy"]
            if count:
                e = self._eq(a)                                        # 어제 장부를 끝내지 못했다(finish 전에 죽음 · 다시 뜬 프로세스가 체결을 못 봄): 어제의 끝 돈을 여기서 적는다(검토 4).
                a["eq"].append([last, round(e), round((e / a["eq0"] - 1) * 100, 3)])   # 판정도 주문도 거래도 없던 날(휴장일)은 하루로 세지 않는다. 밤 몫을 든 채 맞은 휴장일도 그렇다: 그날의 주문은 못 판 시가 매도뿐이다(검토 3 A3)
            elif row is not None and (bar or not stale) and round(self._eq(a)) != row[1]:
                # 어제 줄은 있는데 어제의 끝 돈이 아니다. ① 든 것의 값이 어제 종가가 아닌 때의 것: 낮 몫을 든 채 잠들어 종가를 받지 못했고, 깬 프로세스의 finish가 잠들기 전 값으로 줄을 적었다.
                # 그대로 두면 어제의 끝 돈과 오늘 아침 돈(일봉 종가로 매김)의 차이가 어느 날의 손익에도 없다(검토 4 a1) → 일봉 종가로 다시 적는다(일봉이 있을 때만).
                # ② 줄을 적은 뒤에 사고판 것이 있다: 장중에 멈춰(끝 줄을 적음) 다시 뜬 프로세스가 팔고 나서 끝 줄을 적기 전에 죽었다(검토 5). 든 것이 없거나 든 몫이 모두 어제 종가 단일가를
                # 직접 받아 매긴 것이면(검토 6: 다시 떠서 밤 몫을 든 날) 끝 돈을 일봉 없이도 안다 → 어제의 일봉이 늦어도 다시 적는다
                e = self._eq(a)
                a["eq"] = [[last, round(e), round((e / a["eq0"] - 1) * 100, 3)] if x[0] == last else x for x in a["eq"]]
                self.tell("remark:" + k, None, ("%s: 어제(%s)의 끝 돈을 일봉 종가로 다시 적음(%s → %s원) — 든 채로 종가를 받지 못했다(잠듦 · 멈춤)" if stale else
                                               "%s: 어제(%s)의 끝 돈을 다시 적음(%s → %s원) — 끝 줄을 적은 뒤에 사고판 것이 있다(도중에 멈췄다 다시 떴고 끝에는 줄을 적지 못했다)" if not a["legs"] else
                                               "%s: 어제(%s)의 끝 돈을 다시 적음(%s → %s원) — 끝 줄을 적은 뒤에 사고팔았거나 종가 단일가를 받았다(도중에 멈췄다 다시 떴고 끝에는 줄을 적지 못했다)")
                          % (c["name"], last, format(row[1], ","), format(round(e), ",")))
            a["orders"] = {}
            a.pop("wait_buy", None)
            a.pop("keep_q", None)
            a.update(eq0=self._eq(a), halted=None, warned=False, low=0.0, buy_day=False, buy_night=False)
        self.s.update(day=self.day, night=None, decision=None)
        self.save()

    def _close_on(self, code, last, p, pday):
        """장부가 간 마지막 날(last)의 종가. 가장 새 일봉(p, pday)이 그날 것이면 그 값. 그 뒤의 날 것이면(프로그램이 하루 넘게 쉬었다) close_of에 묻는다. 모르면 None.
        가장 새 일봉이 last보다 옛것(어제 일봉을 못 받음)이면 None이다: 그런 날은 지금처럼 맞추지 않는다."""
        if not last or not p:
            return None
        if pday == last:
            return p
        if pday and pday > last and self.close_of is not None:
            try:
                v = self.close_of(code, last)
            except Exception:
                return None
            return v if isinstance(v, (int, float)) and v > 0 else None
        return None

    def _settle(self, k, a, last, p, pday):
        """어제 종가 단일가에 낸 주문인데 체결을 받지 못한 것(15:20 ~ 15:39 시세 끊김)을 어제의 일봉 종가로 맞춘다(팀 8 chaos C3).
        실제 주문이었다면 종가 단일가 주문은 시세를 못 받아도 체결된다. 맞추지 않으면 낮 몫 전부를 밤새 든 것으로 적혀 밤 손익이 낮 거래에 섞인다.
        맞추는 것은 종가 단일가가 끝나기 전(15:30)에 만든 주문뿐이다(insess. 주문을 만들 때 적는다) — 프로그램이 죽었거나 잠들어 그 뒤에 만든 주문은
        실제로도 나가지 못했을 것이므로 지금처럼 다음 날 시가에 판다. 15:39의 '체결을 받지 못함' 표시(fail) 전에 프로그램이 죽어 new로 남은 것도 같이 맞춘다(검토 1).
        어제의 일봉(pday = 어제)이 없어도 맞추지 않는다. 맞추다 죽어도 다시 켜면 이어서 끝낸다(끝난 주문은 건너뛴다)."""
        if not last:
            return
        name = SETUPS[k]["name"]
        miss = [o for o in a["orders"].values() if o.get("st") in ("new", "fail") and o.get("how") == "close" and o.get("insess")]
        left = [o for o in a["orders"].values() if o.get("st") == "new" and not (o.get("how") == "close" and o.get("insess"))]
        # 끝내지 못한 채 날이 바뀐 주문(바로 · 시가 주문, 15:30 뒤에 만든 종가 주문): 맞추지 않는다. 말없이 지우지 않고 알린다.
        # 다만 그날의 일봉이 없는데(장이 열리지 않은 날) 남은 것이 시가 매도뿐이면 알리지 않는다: 휴장일에는 팔 수 없었던 것이 정상이고, 오늘 시가에 판다
        # 달력으로 휴장일이고 그날의 일봉도 없으면 남은 매도는 모두 정상이다: 늦게 떠서 '바로'로 만든 매도(검토 4 a3)도, 15:20을 넘겨 돌아 종가 주문으로 바뀐 매도도 팔 수 없었다
        shut = not (p and pday == last) and self.closed is not None and self.closed(last) is True
        if shut:
            left, miss = [o for o in left if o["side"] != "sell"], [o for o in miss if o["side"] != "sell"]
        if left and ((p and pday == last) or any(not (o["side"] == "sell" and o.get("how") == "open") for o in left)):
            self.tell("left:" + k, None, "%s: 어제(%s) 끝내지 못한 주문 %d개(%s) — 맞추지 않는다. 가진 것은 오늘 시가에 판다"
                      % (name, last, len(left), " · ".join(sorted({("매도" if o["side"] == "sell" else "매수") for o in left}))))
        if miss and not (p and pday == last):
            self.tell("nosettle:" + k, None, "%s: 어제(%s) 종가 단일가의 체결을 받지 못한 주문 %d개 — 어제의 일봉이 없어 맞추지 못함. 가진 것은 오늘 시가에 판다" % (name, last, len(miss)))
            miss = []
        if miss:
            today, self.day = self.day, last                           # 어제의 일로 셈한다(거래 기록의 날짜 · 몫을 산 날)
            try:
                for o in sorted(miss, key=lambda o: o["side"] == "buy"):   # 파는 것 먼저(on_close와 같은 순서)
                    o["st"], o["settled"] = "new", "일봉 종가"
                    self._fill(k, o, p, _t("1530") + self.off_c, o.get("keep", 0) if o["side"] == "sell" and not a["halted"] else 0)
            finally:
                self.day = today
        said = [o for o in a["orders"].values() if o.get("settled") and not o.get("said")]
        if said and p and pday == last:                                # 방금 맞춘 것. 앞의 실행이 맞추다가 죽었거나 체결 줄을 적다 쓰기가 실패해 알리지 못한 것도 여기서 알린다(검토 5)
            self.tell("settle:" + k, None, "%s: 어제(%s) 종가 단일가의 체결을 받지 못한 주문 %d개를 일봉 종가 %s원으로 맞춤(실제 주문이었다면 체결됐을 것)" % (name, last, len(said), ("%.0f" % p) if p == int(p) else p))
            for o in said:
                o["said"] = True
        if any(o.get("settled") for o in a["orders"].values()):       # 맞춘 날(방금이든, 맞추다 죽은 앞의 실행이든): 남은 몫의 값과 어제의 끝 돈을 종가로 다시 적는다
            if p and pday == last:
                for g in a["legs"].values():
                    g["mark"], g["mark_day"] = p, last
            e = self._eq(a)
            a["eq"] = [[last, round(e), round((e / a["eq0"] - 1) * 100, 3)] if x[0] == last else x for x in a["eq"]]
            self.save()

    def _open_between(self, a, b):
        """a 뒤 b 앞에 장이 열린 날이 있는가(달력 closed를 받았을 때만. 달력이 없으면 False: 일봉으로만 가린다)."""
        if self.closed is None or not a or not b:
            return False
        try:
            d, end = (datetime.date(int(x[:4]), int(x[4:6]), int(x[6:8])) for x in (a, b))
        except ValueError:
            return False
        for _ in range(40):                                            # 40일 넘게 멈춰 있던 장부는 일봉이 가린다
            d += datetime.timedelta(days=1)
            if d >= end:
                return False
            if self.closed(d.strftime("%Y%m%d")) is False:
                return True
        return False

    def _eq(self, a, px=None):
        return a["cash"] + a["keep"] + sum(g["qty"] * (px or g.get("mark") or g["buy"]) for g in a["legs"].values())

    def _order(self, k, leg, side, qty, how, now, name=None, **kw):
        """주문할 일을 적는다. 같은 이름이 이미 있으면 만들지 않는다(두 번 사고팔지 않는 자물쇠)."""
        a, i = self.s["acc"][k], "%s:%s:%s" % (self.day, name or leg, side)
        if i in a["orders"] or (qty <= 0 and not kw.get("keep")):
            return None
        self._made.append((k, i))
        o = a["orders"][i] = dict({"leg": leg, "side": side, "qty": int(qty), "how": how, "at": int(now), "st": "new"}, **kw)   # 내림: 반올림하면 시계(소수 초)로 만든 매도가 1초 뒤의 것이 되어 같은 초의 체결을 건너뛰고, 낮 매수가 먼저 셈돼 반만 산다(검토 3)
        if how == "close" and now <= _t("1530") + self.off_c:
            o["insess"] = True                                         # 종가 단일가가 끝나기 전에 만든 주문: 실제였다면 시세를 못 받아도 체결된다(_settle). 만들 때 적어 둔다 — 15:39 전에 죽어도 다음 날 맞출 수 있게(검토 1)
        self.save()
        self.note("book_order", now, acc=SETUPS[k]["name"], code=SETUPS[k]["code"], id=i, side="매수" if side == "buy" else "매도", qty=int(qty), how={"now": "바로", "open": "시가 단일가", "close": "종가 단일가"}[how], sent=False,
                  **({"keep": kw["keep"]} if kw.get("keep") else {}))      # keep: 팔지 않고 밤 몫으로 넘기는 수량(주문 수량에는 들어 있지 않다)
        return o

    def _fill(self, k, o, px, now, keep=0):
        """체결을 셈한다. keep: 종가에 팔지 않고 밤 몫으로 넘기는 수량(그만큼은 종가를 산 값으로 다시 잡는다)."""
        a, code = self.s["acc"][k], SETUPS[k]["code"]
        if o["side"] == "buy":
            q = min(o["qty"], int(min(o.get("amt", a["cash"]), a["cash"]) // (px * (1 + FEE))))   # 넣기로 한 돈을 넘지 않게
            if q <= 0:
                o["st"] = "cancel"
                o["why"] = "돈이 모자람"
                self.save()
                return
            a["cash"] -= q * px * (1 + FEE)
            g = a["legs"].setdefault(o["leg"], {"qty": 0, "buy": 0.0, "day": self.day})
            g["buy"] = (g["buy"] * g["qty"] + px * q) / (g["qty"] + q)
            g["qty"] += q
            g["mark"] = px
            o.update(st="done", px=px, filled=q, t=round(now))
        else:
            sold = 0
            for leg in ([o["leg"]] if o["leg"] != "all" else list(a["legs"])):
                g = a["legs"].get(leg)
                if not g:
                    continue
                q = g["qty"] - (min(keep, g["qty"]) if leg == "day" else 0)
                sold += q
                a["cash"] += q * px * (1 - FEE)
                won = q * (px * (1 - FEE) - g["buy"] * (1 + FEE)) + (g["qty"] - q) * (px - g["buy"]) * (1 + FEE)   # 넘긴 몫: 다음 날 밤 거래가 종가 × (1 + 수수료)를 산 값으로 셈하므로 여기서도 같은 바탕으로(거래 기록의 합 = 계좌 변화, 팀 8 book-parity B4)
                a["trades"].append(dict({"leg": g.get("from", leg), "in": g["day"], "out": self.day, "qty": g["qty"], "buy": round(g["buy"], 2), "sell": px, "won": round(won), "pct": round(won / a["eq0"] * 100, 3)},
                                        **({"kept": g["qty"] - q} if g["qty"] - q else {})))      # kept: 팔지 않고 밤 몫으로 넘긴 수량(종가로 값만 다시 잡음)
                del a["legs"][leg]
                if g["qty"] - q > 0:
                    n = a["legs"].setdefault("night", {"qty": 0, "buy": 0.0, "day": self.day})
                    n["buy"] = (n["buy"] * n["qty"] + px * (g["qty"] - q)) / (n["qty"] + g["qty"] - q)
                    n["qty"] += g["qty"] - q
                    n["mark"] = px
            o.update(st="done", px=px, t=round(now), filled=sold)
        self.save()
        self.note("book_fill", now, acc=SETUPS[k]["name"], code=code, side="매수" if o["side"] == "buy" else "매도", leg=o["leg"], px=px, qty=o.get("filled", o["qty"]), cash=round(a["cash"]), equity=round(self._eq(a)))
        assert a["cash"] > -1, "현금이 마이너스"

    def tell(self, key, now, msg):
        """알림 하나(같은 열쇠는 한 번만). 빚으로 적고 바로 갚아 본다. 기록에 적지 못하면 빚으로 남아 다음 시계 · 체결에서 다시 적는다(_retell).
        고치기 전에는 ① 먼저 '알렸다'로 쳐서 쓰기 실패 한 번에 한 번 일어나고 마는 일(한도에 닿음 · 매수를 거둠)의 알림이 영영 빠졌고(검토 4 a6),
        ② 알림 줄 하나를 못 적은 것이 밖으로 나가 장부를 파일에서 다시 읽게 했다(하루 세 번뿐인 다시 읽기를 알림이 썼다)."""
        if key in self.told:
            return
        if key in self.owed:                                           # 이미 빚으로 있다: 글만 바꾸고 다시 적는 일은 _retell(1초에 한 번)에 맡긴다.
            self.owed[key][0] = msg                                    # 조건이 이어지는 알림(체결이 없음)은 매초 불린다 → 쓰기가 막힌 동안 매초 다시 적으려 들었다(검토 6)
            return
        self._owe(key, msg, keep=False)                                # 바로 적어 본다. 적히면 파일을 건드릴 일이 없다(여기서 저장하면 하던 일의 중간 모습이 파일에 남는다)
        self._pay(key, now)

    def _save_tell(self, key, now, msg, quiet=False):
        """상태를 저장하고 알림 하나를 적는다(같은 열쇠는 한 번만). 알림을 빚으로 먼저 적어 그 저장에 같이 싣는다: 저장한 뒤 알림 줄을 적기 전에 죽어도
        다시 켠 장부가 이어서 적는다. 고치기 전에는 저장 → tell 차례라 그 틈에 죽으면 상태만 파일에 남고 알림이 빠졌다
        (검토 8: 한도 · 경고 · 체결 못 받음 · 밤 판정은 검토 7에서 고쳤고, 여기는 남아 있던 일곱 자리다). quiet: 알리지 않고 저장만(휴장일)."""
        if not quiet and key not in self.told:
            self._owe(key, msg)
        self.save()
        self._pay(key, now)

    def _owe(self, key, msg, keep=True):
        """알림을 빚으로 적어 둔다. 갚는 것은 _pay. keep: 장부 파일에 남길 묶음(s["owed"])에도 넣는다 — 상태(한도 · 주문 표시 · 밤 판정)를 먼저 저장하고 알림을 적는 자리는
        그 저장에 빚이 같이 실려야 한다. 메모리에만 두면 상태만 파일에 남고, 알림 줄을 적기 전에 죽으면 다시 켜도 알림이 없다(검토 7: 한도에 닿음)."""
        self.owed[key] = [msg, self.day]
        if keep:
            self.s.setdefault("owed", {})[key] = self.owed[key]

    def _mark_owed(self):
        """지금의 빚을 장부 파일에 남길 묶음에 그대로 옮긴다(빚이 없으면 묶음도 없다)."""
        if self.owed:
            self.s["owed"] = dict(self.owed)
        else:
            self.s.pop("owed", None)

    def _hush(self):
        """달력으로 휴장일이고 오늘 체결을 하나도 못 봤는가. 그런 날에는 팔 수 없는 것 · 값이 없는 것 · 밤 판정을 못 하는 것이 정상이라 그 알림을 내지 않는다."""
        return not self.last and self.closed is not None and self.closed(self.day) is True

    def _pay(self, key, now):
        """빚진 알림 하나를 기록에 적는다. 적지 못하면 빚으로 둔다. 밖으로 오류를 내지 않는다: 알림을 못 적는다고 장부의 할 일(파는 주문 · 체결 셈)이 막히면 안 된다."""
        v = self.owed.get(key)
        if v is not None and key not in self.told:
            try:
                self.note("book_alert", now, msg=v[0])
            except Exception:
                self.s.setdefault("owed", {})[key] = v                 # 적지 못했다: 다음 저장 때 장부 파일에도 남는다(다시 연 장부 · 다시 뜬 프로그램 · 다음 날 아침이 이어서 적는다)
                return False
            self.told.add(key)
        self.owed.pop(key, None)
        had = (self.s.get("owed") or {}).pop(key, None) is not None
        if not self.s.get("owed"):
            self.s.pop("owed", None)                                   # 빈 묶음을 파일에 남기지 않는다
        if had:                                                        # 파일에 남기려던(남긴) 빚을 갚았다: 파일에서도 뺀다. 못 빼면 다시 켰을 때 같은 알림이 한 번 더 적힐 뿐이다.
            try:                                                       # 이 저장이 일어나는 곳은 둘뿐이다: 상태를 막 저장한 자리 바로 뒤(_owe → save → _pay)와 시계 · 체결의 첫머리(_retell).
                self.save()                                            # tell이 바로 적은 알림은 여기 오지 않는다(하루를 넘기는 도중 · 하던 일의 중간에 저장하지 않는다)
            except Exception:
                pass
        return True

    def _retell(self, now):
        """적지 못한 알림을 다시 적는다(on_clock · on_tick이 부른다. 1초에 한 번만 해 본다). 또 실패하면 다음으로 미룬다."""
        if self._owed_at is not None and now is not None and 0 <= now - self._owed_at < 1:
            return
        self._owed_at = now
        for key in list(self.owed):
            if not self._pay(key, now):
                break
        # 아직 못 적은 알림이 장부 파일에 없으면 지금 남긴다: 다음 저장을 기다리면, 저장할 일이 없는 동안(들고만 있는 낮 · 끊긴 채 끝나는 날) 죽을 때 빚이 사라진다(검토 7).
        # 여기(시계 · 체결의 첫머리)는 하던 일이 없는 때라 저장해도 중간 모습이 남지 않는다
        owed = self.s.get("owed")
        if owed and set(owed) - self._owed_disk:
            try:
                self.save()
            except Exception:
                pass

    # ---------------------------------------------------------------- 밖에서 부르는 것
    def stop_buys(self, why, until=None):
        """새로 사지 않는다(파는 일은 그대로). until이 없으면 오늘 끝까지(STOP 파일 · 장부 오류).
        until(초)을 주면 그 시각까지만 막는다(체결 끊김 · 값 튐): 시세가 다시 멀쩡해진 뒤의 15:19 밤 매수까지 막지 않게.
        서킷브레이커로 30분 멈춘 날이 2025-12 ~ 2026-12의 밤 B 11날 가운데 3날(2026-03-04 · 06-08 · 11-06)이었고 백테스트는 그 밤을 산다(팀 8 chaos C1 · book-parity B1).
        낮 매수는 시가 뒤 10분 안에서만 하므로 그 창 안의 끊김 · 값 튐은 지금처럼 그날의 낮 매수를 막는다."""
        if not why:
            return
        if until is None:
            if not self.nobuy:
                self.nobuy = why
        elif until > self.pause[0]:
            self.pause = (until, why)

    def _blocked(self, a, now=None):
        return a["halted"] or self.nobuy or (self.pause[1] if now is not None and now < self.pause[0] else None)

    def on_decision(self, go, reason, now, opened, failed=False):
        """낮 판정이 나왔다. opened: 두 ETF가 열린 시각(초). failed: 판정하지 못해 쉬는 것(보통의 '쉰다'와 다르다)"""
        old = self.s["decision"]
        if old is not None and not (old.get("failed") and not failed):
            if old.get("go"):                                          # 판정만 적고 죽었던 날: 아직 다루지 않은 계좌의 낮 매수를 이어서 한다(늦었으면 _buy_day가 사지 않고 알린다)
                self._buy_day(now, old.get("opened", opened))
            return
        if old is not None:                                            # '판정 못 함'은 판정이 아니다: 다시 켠 뒤 제대로 된 판정이 나오면 그것을 따른다(팀 8 chaos D6). 늦었으면 _buy_day가 사지 않고 알린다
            self.tell("redecide", now, "앞의 '판정 못 함'을 새 판정(%s)으로 바꿈" % ("산다" if go else "쉰다"))
        self.s["decision"] = dict({"go": bool(go), "reason": reason, "at": round(now), "opened": opened}, **({"failed": True} if failed else {}))
        self.save()
        if go:
            self._buy_day(now, opened)

    def _buy_day(self, now, opened):
        for k, c in SETUPS.items():
            a = self.s["acc"][k]
            if a.get("buy_day"):                                       # 이 계좌의 낮 매수는 이미 다뤘다(샀든 안 샀든). 다시 켠 뒤 on_decision이 또 불려도 두 번 다루지 않는다
                continue
            w, p, why = self.weight(c["code"]), self.last.get(c["code"]), None
            if now - opened > LIMIT["buy_window_sec"]:
                why = ("late:" + k, "%s: 산다였지만 시가 뒤 %d초가 지나 사지 않음" % (c["name"], now - opened))
            elif self._blocked(a, now):
                why = ("blk:" + k, "%s: 산다였지만 사지 않음(%s)" % (c["name"], self._blocked(a, now)))
            elif not w:
                why = ("now:" + k, "%s: 산다였지만 넣는 돈을 정하지 못해 사지 않음" % c["name"])
            elif not p:
                if not a.get("wait_buy"):                              # 이 종목의 오늘 체결이 아직 없다 → 첫 체결에서 크기를 정해 산다(on_tick)
                    a["wait_buy"] = {"opened": opened}
                    self.save()
                continue
            a["buy_day"] = True                                        # 주문할 일(또는 안 산 까닭)과 같은 저장에 적힌다
            if why:
                self._save_tell(why[0], now, why[1])
                continue
            free = a["cash"] + sum(g["qty"] * p[1] * (1 - FEE) for g in a["legs"].values() if g["day"] < self.day)   # 어제 산 것은 오늘 아침에 판다: 아직 안 팔렸어도(늦게 붙은 날) 그 돈까지 넣을 수 있는 돈으로 본다
            z = min(min(c["day"] * w, c["cap"]) * self._eq(a), free)   # 체결은 파는 것부터 셈하므로(_now) 실제로 쓰는 돈은 그때의 현금을 넘지 않는다(_fill)
            px = p[2] or p[1] + tick(p[1])                             # 체결을 셈할 때와 같은 값(매도호가, 없으면 한 칸 위)으로 수량을 정한다
            if self._order(k, "day", "buy", z // (px * (1 + FEE)), "now", now, w=round(w, 4), amt=round(z)) is None:
                self.save()

    def on_index(self, name, t, price):
        if price:
            self.idx[name] = (t, price)

    def on_open(self, c, t, price, true_open=True):
        """시가 단일가. true_open=False면 늦게 붙어 시가 칸으로만 안 것 → 시가에 팔았다고 셈하지 않는다(다음 체결에 판다)."""
        for k, a in self._acc(c):
            for o in a["orders"].values():
                if o["how"] == "open" and o["st"] == "new":
                    if true_open:
                        self._fill(k, o, price, t)
                    else:
                        o["how"] = "now"
                        self.tell("lateopen:" + k, t, "%s: 밤에 산 것을 시가에 팔지 못함(늦게 붙음) → 바로 판다" % SETUPS[k]["name"])

    def _acc(self, c):
        return [(k, self.s["acc"][k]) for k, x in SETUPS.items() if x["code"] == c]

    def on_tick(self, c, t, price, ask=None, bid=None, redo=()):
        """걸러진 체결 하나. 바로 할 일을 체결로 셈하고, 평가손을 잰다.
        redo: 기록 쓰기 오류로 장부를 파일에서 다시 읽은 뒤 같은 체결을 다시 넣을 때, 실패한 시도가 이 체결을 보고 만든 주문의 이름들 {(계좌, 주문 이름)}(ShadowDay._bk가 _made에서 모아 넘긴다).
        그 주문(한도 매도 · 첫 체결을 기다리던 낮 매수)은 파일에 남아 있다 → 그대로 두면 다음 체결이 아니라 이 체결의 값에 셈해져 좋게 적힌다(검토 8: 한도 매도가 한 체결 앞의 값에 팔린 것으로 적혔다).
        그래서 그 주문은 이번에는 셈하지 않고 다음 체결로 넘긴다(쓰기 오류가 없을 때와 같은 값이 된다)."""
        self._made = []                                                # 이 체결을 보고 만든 주문 [(계좌, 주문 이름)] (_order가 적는다)
        if not (isinstance(price, (int, float)) and 0 < price < float("inf")):     # nan · inf · 0 이하는 평가에도 체결 셈에도 쓰지 않는다
            return
        ok = lambda q: q if isinstance(q, (int, float)) and q > 0 and abs(q / price - 1) <= 0.03 else None   # noqa: E731  호가 칸이 이상하면(0 · 음수 · 체결가와 3% 넘게 다름) 없는 것으로 친다
        ask, bid = ok(ask), ok(bid)
        self.last[c] = (t, price, ask, bid)
        if self.owed:
            self._retell(t)
        for k, a in self._acc(c):
            self._now(k, a, t, price, ask, bid, redo)                  # 파는 것부터 셈한다(밤 몫을 판 돈으로 낮 몫의 크기를 정하게)
            if a.pop("wait_buy", None) and (self.s["decision"] or {}).get("go"):
                self._buy_day(t, (self.s["decision"] or {}).get("opened", t))    # 이 체결(대개 그 종목의 시가 단일가)을 보고 만든 주문이다: 이 체결의 값에 산 것으로 셈하지 않고 다음 체결의 매도호가에 산다(팀 8 chaos C12 ③ — 좋게 적히지 않게)
            for g in a["legs"].values():
                g["mark"] = bid or price
            self._limit(k, a, t)

    def _now(self, k, a, t, price, ask, bid, hold=()):
        for i, o in sorted(list(a["orders"].items()), key=lambda x: x[1]["side"] == "buy"):
            if o["how"] == "now" and o["st"] == "new" and t >= o["at"] and (k, i) not in hold:   # hold: 다시 넣는 체결에서, 실패한 시도가 이 체결을 보고 만든 주문(on_tick의 redo)
                if o["side"] == "buy" and (self._blocked(a, t) or t - o["at"] > 60):
                    o.update(st="cancel", why=str(self._blocked(a, t) or "1분 안에 사지 못함"))
                    self._save_tell("cancel:" + k, t, "%s: 낮 매수를 거둠(%s)" % (SETUPS[k]["name"], o["why"]))
                    continue
                self._fill(k, o, (ask or price + tick(price)) if o["side"] == "buy" else (bid or price - tick(price)), t)

    def _limit(self, k, a, t):
        r = (self._eq(a) / a["eq0"] - 1) * 100
        a["low"] = min(a["low"], round(r, 3))
        if r <= -LIMIT["warn_pct"] and not a["warned"]:
            a["warned"] = True
            msg = "%s 계좌가 오늘 %.1f%% — 한도는 −%.0f%%" % (SETUPS[k]["name"], r, LIMIT["day_loss_pct"])
            self._owe("warn:%s:%s" % (k, self.day), msg)               # 표시를 저장한 뒤 알림을 적다가 쓰기가 실패해도 알림은 빚으로 남는다(검토 4 a6)
            self.save()
            self._pay("warn:%s:%s" % (k, self.day), t)
        if r <= -LIMIT["day_loss_pct"] and not a["halted"]:
            a["halted"] = "하루 손실 한도 −%.0f%%에 닿음(%.1f%%)" % (LIMIT["day_loss_pct"], r)
            msg = "%s: %s → 모두 팔고 오늘은 더 사지 않음" % (SETUPS[k]["name"], a["halted"])
            self._owe("halt:%s:%s" % (k, self.day), msg)               # 아래의 주문 줄을 적다가 쓰기가 실패하면 한도 · 매도는 파일에 남는데 알림만 빠졌다 → 먼저 빚으로 적어 둔다
            for o in a["orders"].values():
                if o["st"] == "new":
                    o.update(st="cancel", why=a["halted"])
            if self._order(k, "all", "sell", sum(g["qty"] for g in a["legs"].values()), "now", t) is None:   # 한도 표시와 전량 매도를 같은 저장에(그 사이에 죽으면 한도만 남고 팔지 않는다)
                self.save()
            self._pay("halt:%s:%s" % (k, self.day), t)

    def on_clock(self, now):
        """시계로 하는 일. 1초에 한 번쯤 불러도 되고, 늦게 불려도 놓치지 않는다."""
        if self.owed:
            self._retell(now)
        o0, c0 = _t("0900") + self.off, _t("1520") + self.off_c
        # 달력으로 휴장일이고 오늘 체결을 하나도 못 봤다: 밤 몫을 팔 수 없는 것 · 값이 없는 것 · 밤 판정을 못 하는 것이 정상이다 → 그 알림은 내지 않는다(주문 표시는 전처럼 한다).
        # 표가 틀려 장이 열렸으면 체결이 오고, 그때부터는 평소대로 알린다
        hush = self._hush()
        for k, c in SETUPS.items():
            a = self.s["acc"][k]
            old = [n for n, g in a["legs"].items() if g["day"] < self.day]
            for n in old:                                          # 밤에 산 것(과, 어제 못 판 낮 몫): 시가 단일가에 판다
                self._order(k, n, "sell", a["legs"][n]["qty"], "open" if now < o0 else "close" if now >= c0 else "now", now, name="carry" if n == "day" else None)   # 어제 못 판 낮 몫은 오늘의 day:sell과 이름이 겹치지 않게
            seen = self.last.get(c["code"])
            if o0 <= now < c0 and seen and seen[0] >= o0:            # 시가 단일가에 팔려던 것이 그 종목의 시가 뒤 체결을 본 뒤에도 남아 있다(시가 처리가 빠짐): 바로 판다. 파는 일은 어떤 길로도 빠뜨리지 않는다(검토 2)
                for o in a["orders"].values():
                    if o["side"] == "sell" and o["how"] == "open" and o["st"] == "new":
                        o["how"] = "now"
                        self._save_tell("openmiss:" + k, now, "%s: 시가에 팔지 못한 매도를 바로 판다" % c["name"])
            if now >= c0:                                            # 바로 팔려던 것(한도 매도 · 늦게 켠 날의 매도 · 시가에 못 판 것)이 15:20까지 안 팔렸으면 종가 단일가로 돌린다. 파는 일은 장 끝에라도 끝낸다
                for o in a["orders"].values():
                    if o["side"] == "sell" and o["how"] in ("now", "open") and o["st"] == "new":
                        o["how"] = "close"
                        if now <= _t("1530") + self.off_c:
                            o["insess"] = True
                        self._save_tell("toclose:" + k, now, "%s: 바로 팔지 못한 매도를 종가 단일가로 돌림" % c["name"], quiet=hush)
            if c0 <= now and "day" in a["legs"] and "day" not in old and "%s:all:sell" % self.day not in a["orders"]:
                have = a["legs"]["day"]["qty"]
                keep = 0 if a["halted"] else min(a.get("keep_q", 0), have)    # 밤 B와 겹친 날: 밤 몫만큼은 팔지 않는다(15:19에 정해짐)
                o = self._order(k, "day", "sell", have - keep, "close", now, **({"keep": keep} if keep else {}))
                if o and now > _t("1529") + self.off_c:              # 방금 만든 주문이 늦었을 때만
                    self.tell("lateclose:" + k, now, "%s: 종가 주문이 %02d:%02d:%02d에 나감 — 실제 주문이면 늦었을 수 있음" % (c["name"], now // 3600, now // 60 % 60, now % 60))
            p = self.last.get(c["code"])
            if a.get("wait_buy") and now - a["wait_buy"]["opened"] > LIMIT["buy_window_sec"]:
                a.pop("wait_buy")
                a["buy_day"] = True
                self._save_tell("late:" + k, now, "%s: 산다였지만 시가 뒤 %d초 동안 체결이 없어 사지 않음" % (c["name"], now - (self.s["decision"] or {}).get("opened", now)))
            if a["legs"] and not hush and o0 + 60 < now < c0 and (p is None or now - p[0] > LIMIT["stale_sec"]):   # 밤 몫을 든 채 맞은 휴장일에는 값이 없는 것이 정상이다(검토 4)
                self.tell("stale:%s:%s" % (k, p and p[0]), now, "%s: 들고 있는데 %s 체결이 %s 없음 — 손실 한도를 잴 수 없다" % (c["name"], c["code"], "%d초째" % (now - p[0]) if p else "한 번도"))
            if now >= c0 + 1140:                                     # 15:39: 종가 단일가가 오지 않은 것
                for i, o in a["orders"].items():
                    if o["st"] == "new" and o["how"] in ("close", "now"):
                        insess = o["how"] == "close" and bool(o.get("insess"))    # 종가 단일가가 끝나기 전(15:30)에 종가 주문이 된 것: 실제였다면 체결됐다 → 다음 날 아침 일봉 종가로 맞춘다(_settle)
                        o.update(st="fail", why="체결을 받지 못함", **({"insess": True} if insess else {}))
                        msg = "%s: %s — 체결을 받지 못함%s" % (c["name"], "매도" if o["side"] == "sell" else "매수",
                                                        ". 내일 아침 일봉 종가로 맞춘다(일봉이 없으면 가진 것을 시가에 판다)" if insess else ". 가진 것은 다음 날 시가에 판다" if o["side"] == "sell" else "")
                        if not hush:
                            self._owe("nofill:%s:%s" % (k, i), msg)        # 표시를 저장하다 실패해도 알림은 빚으로 남는다(주문마다 한 번)
                        self.save()
                        self._pay("nofill:%s:%s" % (k, i), now)
        if c0 - 60 <= now < c0 and (self.s["night"] is None or (self.s["night"].get("go") and not all(a.get("buy_night") for a in self.s["acc"].values()))):
            self._night(now)                                         # 밤 판정만 적고 죽었던 날은 아직 다루지 않은 계좌를 이어서 한다
        elif now >= c0 and self.s["night"] is None:                  # 15:19 ~ 15:20에 한 번도 불리지 않았다(끊김 · 멈춤 · 늦게 켬)
            why = "밤 판정 시각(종가 단일가 앞 1분)을 놓침"
            self.s["night"] = {"go": None, "why": why, "at": round(now)}
            if not hush and "night?" not in self.told:
                self._owe("night?", "밤 판정을 하지 못해 사지 않음: " + why)
            self.save()
            self.note("book_night", now, go=None, reason=why)
            self._pay("night?", now)
        elif now >= c0 and self.s["night"].get("go"):                # 밤에 산다고 적은 뒤 죽어 15:20을 넘겨 다시 켜졌다: 아직 다루지 않은 계좌는 사지 않고 알린다(값도 모르고 늦었다. 검토 5)
            for k, c in SETUPS.items():
                a = self.s["acc"][k]
                if not a.get("buy_night"):
                    a["buy_night"] = True
                    self._save_tell("nlate:" + k, now, "%s: 밤에 산다였지만 사지 않음(밤 판정 뒤 다시 켜져 15:20을 넘김)" % c["name"])

    def night_judge(self, now):
        """밤 B: 코스닥 지수가 직전 5일 하루 폭의 0.8배 넘게 빠졌고 앞날 VIX ≥ 20. → (산다 · 안 산다 · None(모름), 까닭)"""
        n, q = self.night or {}, self.idx.get("kq")
        if not n.get("kq5") or not n.get("kq_prev") or not n.get("vix"):
            return None, "밤 판정 재료가 없음(아침 준비 실패)"
        if n.get("why"):
            return None, n["why"]
        if not q or now - q[0] > LIMIT["idx_max_age"]:
            return None, "코스닥 지수 값이 %s" % ("없음" if not q else "%d초 전 것" % (now - q[0]))
        z = (q[1] / n["kq_prev"] - 1) * 100
        go = z < -0.8 * n["kq5"] and n["vix"] >= 20
        return go, "코스닥 %+.2f%%(기준 %.2f%%) · VIX %.1f(기준 20)" % (z, -0.8 * n["kq5"], n["vix"])

    def _night(self, now):
        if self.s["night"] is None:
            go, why = self.night_judge(now)
            if go is None and now < _t("1519") + self.off_c + 45:    # 15:19:45까지는 지수를 기다린다
                return
            self.s["night"] = {"go": go, "why": why, "at": round(now)}
            if go is None and "night?" not in self.told and not self._hush():   # 휴장일에는 밤 판정을 못 하는 것이 정상이다(검토 5: 15:19:45의 이 길에는 빠져 있었다)
                self._owe("night?", "밤 판정을 하지 못해 사지 않음: " + why)    # 판정을 저장한 뒤 아래 줄을 적다가 쓰기가 실패해도 알림은 빚으로 남는다(검토 5)
            self.save()
            self.note("book_night", now, go=go, reason=why)
            self._pay("night?", now)
        if not self.s["night"].get("go"):
            return
        for k, c in SETUPS.items():
            a = self.s["acc"][k]
            if a.get("buy_night"):                                     # 이 계좌의 밤 매수는 이미 다뤘다
                continue
            w, p = self.weight(c["code"]), self.last.get(c["code"])
            if not p and not self._blocked(a, now) and now < _t("1520") + self.off_c - 5:   # 다시 켠 직후라 오늘 체결을 아직 못 봤다 → 15:19:55까지 다음 시계에서 다시
                continue
            a["buy_night"] = True
            why = self._blocked(a, now) or ((not w or not p) and "넣는 돈이나 값을 모름") or (now - p[0] > LIMIT["px_max_age"] and "%s 값이 %d초 전 것" % (c["code"], now - p[0]))
            if why:
                self._save_tell("nblk:" + k, now, "%s: 밤에 산다였지만 사지 않음(%s)" % (c["name"], why))
                continue
            want = int(min(c["night"] * w, c["cap"]) * self._eq(a) // (p[1] * (1 + FEE)))
            have = a["legs"].get("day", {}).get("qty", 0)
            a["keep_q"] = min(want, have)                              # 낮에 산 것 가운데 밤 몫은 팔지 않고 든다
            self._order(k, "night", "buy", want - a["keep_q"], "close", now, w=round(w, 4))
            self.save()

    def on_close(self, c, t, price):
        """종가 단일가."""
        self.on_clock(t)                                                # 종가 주문이 아직 없으면 지금 만든다(늦었다는 알림이 같이 나간다)
        for k, a in self._acc(c):
            a.pop("keep_q", None)
            for o in sorted(a["orders"].values(), key=lambda o: o["side"] == "buy"):   # 파는 것 먼저 셈한다
                if o["how"] == "close" and o["st"] == "new":
                    self._fill(k, o, price, t, o.get("keep", 0) if o["side"] == "sell" and not a["halted"] else 0)
            for g in a["legs"].values():
                g["mark"], g["mark_day"] = price, self.day
            self.save()

    def last_call(self):
        """하루의 마지막 기회: 적지 못한 알림을 몇 번 더 적어 본다(끊긴 채 끝난 날은 15:40의 시계가 마지막이다. 검토 6). 그래도 남으면 장부 파일에 남아
        다음에 열 때 '그날 것'이라고 밝혀 적힌다. 하루로 세지 않는 날(체결도 지수도 없던 날)에도 부른다: 밤 몫을 든 채 온종일 못 붙은 장날의 알림이 여기서 남는다(검토 7)."""
        for _ in range(3):
            if not self.owed:
                break
            self._retell(None)

    def finish(self):
        """하루 끝: 계좌마다 오늘 손익. 같은 날 두 번 불러도 한 줄이다."""
        self.last_call()
        out = {}
        for k, c in SETUPS.items():
            a = self.s["acc"][k]
            e = self._eq(a)
            row = [self.day, round(e), round((e / a["eq0"] - 1) * 100, 3)]
            a["eq"] = [x for x in a["eq"] if x[0] != self.day] + [row]
            cap = self.s.get("cap") or a["eq"][0][1] / (1 + a["eq"][0][2] / 100)      # 처음 돈(옛 장부 파일에는 없어 첫날 값에서 되짚는다)
            out[k] = {"name": c["name"], "code": c["code"], "equity": row[1], "ret": row[2], "low": a["low"], "halted": a["halted"], "legs": a["legs"], "orders": a["orders"],
                      "trades": [x for x in a["trades"] if x["out"] == self.day], "total": round((e / cap - 1) * 100, 3), "days": len(a["eq"])}
        self.save()
        return {"acc": out, "night": self.s["night"], "limit": LIMIT["day_loss_pct"], "nobuy": self.nobuy, "paused": self.pause[1]}


def night_inputs(kq, vix, day, need=None):
    """아침 준비가 밤 판정 재료를 모은다. kq · vix: {날짜: (시, 고, 저, 종)}, need: 있어야 할 가장 최근 미국 장의 날짜."""
    ks, vs = sorted(d for d in kq if d < day)[-5:], sorted(d for d in vix if d < day)
    if len(ks) < 5 or not vs:
        return {"why": "코스닥 지수나 VIX 일봉이 모자람"}
    r = {"kq5": sum((kq[d][1] - kq[d][2]) / kq[d][0] * 100 for d in ks) / 5, "kq_prev": kq[ks[-1]][3], "kq_day": ks[-1], "vix": vix[vs[-1]][3], "vix_day": vs[-1]}
    if need and vs[-1] < need:
        r["why"] = "VIX가 %s까지(간밤은 %s)" % (vs[-1], need)
    if not all(math.isfinite(r[x]) and r[x] > 0 for x in ("kq5", "kq_prev", "vix")):
        r["why"] = "밤 판정 재료에 잘못된 값"
    return r
