#!/usr/bin/env python3
"""모의 주문기(키움 **모의투자 서버 전용**, docs/handoff.md §4-66). 가상 장부(live/book.py)의 '주문할 일'을 모의 계좌에 그대로 낸다.

실전 서버로는 주문이 나가지 않는다. 이 파일에는 실전으로 보내는 길이 없다.
  · 키움에 등록한 것 가운데 mode가 demo인 등록(프로필)으로만 뜬다. 지금 고른 등록(현재 프로필)은 건드리지 않는다 — 그림자 매매는 실전 등록 그대로 돈다.
  · 키 저장소가 없는 서버에서는 모의 전용 키 파일로 뜬다(MOCK_KEYS=env, cloud/README.md): 그 파일에는 모의 키 이름(APP_KEY_MOCK · APP_SECRET_MOCK)만 있고,
    실전 키 이름(APP_KEY · APP_SECRET)이 이 프로세스에 보이면 뜨지 않는다. 그렇게 뜬 뒤에도 아래의 확인은 똑같이 한다.
  · 무엇이든 보내기 직전마다 그 등록의 mode(demo)와 서버 주소(https://mockapi.kiwoom.com)를 다시 본다(Broker._guard). 하나라도 다르면 보내지 않고 끝낸다.
  · 모의 키는 실전 서버에서 거절된다(키움 8030 · 8031): 둘째 방어.
  · 실전 주문은 docs/handoff.md §8 ③대로 사용자의 승인과 손실 한도가 들어간 뒤 따로 만든다. 여기에 실전 예외를 덧붙이지 않는다.
키 값은 읽지 않는다(SDK가 자격 증명 저장소에서 꺼내 쓴다). 계좌번호는 기록에 남기지 않는다(scrub · errtxt).

하는 일: 그림자 매매가 장부 파일(collect/data/shadow/book_live.json)에 적는 주문할 일을 0.5초마다 읽어 모의 서버에 같은 주문을 낸다.
  장부의 주문          모의 주문
  바로 · 매수          장부가 체결을 셈한 뒤에, 지정가(장부가 산 값 또는 매도 1호가 + 2칸). 30초 안에 다 안 차면 남은 것을 거둔다. 시장가는 쓰지 않는다(상한가로 증거금을 잡는다, §4-58)
  종가 단일가 · 매수   15:20:10 뒤 지정가(지금 값 + 2%, 종가 단일가 값에 체결). 밤 B
  매도(바로 · 시가 단일가 · 종가 단일가)   시장가. 단일가 주문 접수 시간(장 시작 30분 전 ~, 15:20:01 ~)에 내면 단일가 값에 체결
  모의 서버는 지정가 · 시장가만 받는다. 수수료가 한쪽 0.35%라 모의 화면의 손익은 보지 않고, 체결 값에 실제 수수료(0.015%)를 넣어 다시 센다(report).

두 가지 원칙
  1. **든 수량은 모의 계좌가 답이다.** 파는 수량은 적어 둔 숫자가 아니라 내기 직전에 계좌를 읽은 값으로 정한다(체결을 적다 죽어도, 주문 하나를 놓쳐도 틀리지 않게).
  2. **주문기는 장부보다 많이 들지 않는다.** 살 때는 장부가 드는 수량까지만, 팔 때는 장부가 들고 갈 수량만 남긴다. 장부에 없는 것이 1분 넘게 남아 있으면 시장가로 판다(하루 세 번까지).

한도(코드에 있다. 한도와 STOP은 사는 일만 막는다)
  · 하루 손실 한도: 모의 쪽 그날 손익이 계좌의 −20%면 새로 사지 않는다(장부도 같은 한도에서 전부 판다 → 그 매도를 따라 낸다)
  · 가장 많이 드는 수량: 종목마다 (장부의 한도 × 1.05)와 1,200만 원 가운데 작은 쪽까지(넘는 만큼은 사지 않는다)
  · 하루 매수 주문 수: 계좌마다 10건
  · 멈춤 파일: collect/data/shadow/STOP(새 매수 금지 — 그림자 매매와 같이 쓴다. 매도는 그대로) · MOCK_OFF(비상 멈춤: 매수도 매도도 새로 내지 않는다)
  · 같은 주문을 두 번 내지 않는다: 보내기 전에 파일에 적고, 갔는지 모르면 모의 계좌의 미체결 · 체결에서 찾는다. 매수는 다시 내지 않는다.
    매도는 다시 내되(거절 · 안 들어감 · 체결 확인 못 함: 5초 간격 세 번, 그 뒤 1분마다 장 끝까지) 그때마다 계좌를 다시 읽어 남은 만큼만 낸다

쓰기
  python3 -m live.mock plan                         # 장부의 오늘 주문할 일과, 낸다면 무엇을 낼지(붙지 않는다)
  uvx --from kwcli python -m live.mock check        # 모의 등록 · 서버 · 조회가 되는지(주문 없음)
  uvx --from kwcli python -m live.mock probe        # 1주 시험: 닿지 않는 지정가 1주 → 접수 확인 → 취소 (--fill: 1주 사서 바로 팔기까지)
  ./live/run_mock.sh                                # 장중: 장부를 따라 낸다(15:40에 스스로 끝난다)
  uvx --from kwcli python -m live.mock flatten      # 모의 계좌에 든 두 종목을 시장가로 모두 판다(사용자가 손으로)
  python3 -m live.mock report                       # 모의 체결 대 장부의 체결(값 차이, 실제 수수료로 다시 센 손익)
"""
import argparse
import datetime
import fcntl
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from live import book as BOOK  # noqa: E402

OUT = os.path.join(ROOT, "collect", "data", "shadow")
MOCK_URL = "https://mockapi.kiwoom.com"
FEE = BOOK.FEE                                     # 실제 수수료(한쪽 0.015%). 손익을 다시 셀 때 쓴다
M = 10_000_000                                     # 가상 장부의 계좌 하나의 처음 돈
LIMIT = {"day_loss_pct": BOOK.LIMIT["day_loss_pct"],   # 하루 손실 한도(계좌 %, 사용자가 2026-12-22에 정함)
         "max_money": 12_000_000,                  # 한 종목에 가장 많이 드는 돈(원). 장부의 처음 돈 1,000만 원 × 1.2
         "max_orders": 10,                         # 계좌마다 하루 매수 주문 수
         "buy_late_sec": 60,                       # 장부가 산 뒤 이 안에 못 내면 사지 않는다
         "unfilled_sec": 30,                       # 바로 낸 매수가 이 안에 다 안 차면 남은 것을 거둔다
         "up_ticks": 2,                            # 바로 사는 지정가: 장부가 산 값(매도 1호가) + 이만큼
         "close_up_pct": 2.0,                      # 종가 단일가에 사는 지정가: 지금 값 + 이만큼(%)
         "sell_tries": 3,                          # 안 된 매도는 5초 간격으로 이만큼, 그 뒤에는 sell_again_sec마다 장 끝까지 다시 낸다
         "sell_again_sec": 60,
         "stray_sec": 60,                          # 장부에 없는 든 것이 이만큼 이어지면 판다
         "stray_max": 3,                           # 그런 매도는 계좌마다 하루 이만큼까지
         "hold_sec": 60,                           # 든 것이 있거나 주문이 나가 있는 동안 이만큼마다 계좌를 다시 읽는다
         "idle_sec": 300,                          # 든 것도 주문도 없을 때는 이만큼마다(주문기가 모르는 든 것을 찾는다)
         "close_wait_sec": 10,                     # 종가 단일가 매수는 15:20에서 이만큼 뒤에(장부가 같은 때 만드는 종가 매도가 먼저 보이게)
         "pages": 5,                               # 조회의 이어 받기(연속조회)는 이만큼까지
         "tr_gap_sec": 1.1}                        # 같은 TR은 1초에 한 번(모의 서버의 한도)
KEEP_KEYS = ("acnt",)                              # 이 글자가 든 칸은 기록에 남기지 않는다(계좌번호)
LIVE = ("sending", "sent", "part", "unknown")      # 나가 있을 수 있는 주문의 상태


class NotDemo(RuntimeError):
    """모의 서버가 아니다. 아무것도 보내지 않는다."""


# ---------------------------------------------------------------- 작은 것들
def num(v):
    """키움의 숫자 글('+4705' · '-4705' · '000000000004705' · '4,705') → 정수(값은 부호를 뗀다). 못 읽으면 None."""
    if isinstance(v, (int, float)):
        return abs(int(v))
    s = str(v or "").replace(",", "").strip().lstrip("+-")
    if not s or not s.replace(".", "", 1).isdigit():
        return None
    return int(float(s))


def scrub(o):
    """계좌번호가 든 칸을 뺀 사본."""
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in o.items() if not any(x in str(k).lower() for x in KEEP_KEYS)}
    if isinstance(o, list):
        return [scrub(v) for v in o]
    return o


def errtxt(e, n=300):
    """오류 글(기록 · 알림용). 여덟 자리 넘게 이어지는 숫자는 가린다(서버의 글에 계좌번호가 섞여 올 수 있다)."""
    return re.sub(r"\d{8,}", "#", "%s: %s" % (type(e).__name__, e))[:n]


def code6(s):
    """'A233740' → '233740'."""
    s = str(s or "").strip()
    return s[-6:] if len(s) >= 6 else s


def same_no(a, b):
    a, b = str(a or "").lstrip("0"), str(b or "").lstrip("0")
    return bool(a) and a == b


def up(p, n):
    """p에서 n칸 위(호가 단위에 맞춤)."""
    for _ in range(n):
        p += BOOK.tick(p)
    return int(p)


def floor_tick(p):
    t = BOOK.tick(p)
    return int(p // t * t)


def kind(e):
    """SDK 오류의 갈래: 'mode'(키와 서버의 모드가 다름: 바로 끝낸다) · 'busy'(요청 한도: 서버가 받지 않았다, 조금 뒤 다시) ·
    'no'(서버가 거절했다고 답했거나 보내기 전에 막힘: 들어가지 않았다) · '?'(갔는지 모름: 끊김 · 시간 초과 · HTTP 오류)."""
    names = {c.__name__ for c in type(e).__mro__}
    if "ModeMismatchError" in names:
        return "mode"
    if "RateLimitError" in names:
        return "busy"
    return "no" if names & {"APIError", "AuthenticationError", "CredentialsNotFoundError", "KeyringUnavailableError", "SetupError", "SettingsError", "ModeNotConfiguredError", "InvalidModeError"} else "?"


def now_sec():
    t = time.localtime()
    return t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec + (time.time() % 1)


def hms(s):
    s = int(s)
    return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def hours(day):
    """(여는 시각, 닫는 시각) 초. 늦게 여닫는 날은 live/preflight.py의 표를 따른다."""
    try:
        from live import preflight
        return preflight.hours(day)
    except Exception:
        return 9 * 3600, 15 * 3600 + 1800


def journal(_out, _day, _ev, **kw):
    """기록 한 줄(mock_<날>.jsonl). 적지 못해도 오류를 내지 않는다(주문 흐름을 끊지 않는다)."""
    try:
        rec = dict({"t": datetime.datetime.now().isoformat(timespec="milliseconds"), "ev": _ev}, **scrub(kw))
        with open(os.path.join(_out, "mock_%s.jsonl" % _day), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            f.flush()
            os.fsync(f.fileno())
    except Exception as e:
        print("!! 기록을 적지 못함(%s): %s" % (type(e).__name__, _ev), file=sys.stderr)


# ---------------------------------------------------------------- 모의 등록 찾기 · 서버에 말하기
def demo_profile(profiles, want=None):
    """등록 {별칭: mode} 가운데 모의(demo) 하나를 고른다 → (별칭, None) 또는 (None, 까닭). 실전 등록은 절대 고르지 않는다."""
    demos = sorted(a for a, m in profiles.items() if m == "demo")
    if want:
        if profiles.get(want) != "demo":
            return None, "MOCK_PROFILE로 준 등록이 모의(demo)가 아니거나 없음"
        return want, None
    if not demos:
        return None, "모의투자 등록이 없음 — 사용자가 터미널에서 kiwoomcli setup --mode demo --alias <이름> (그 뒤 kiwoomcli auth switch <실전 별칭>으로 되돌린다)"
    if len(demos) > 1:
        return None, "모의 등록이 %d개 — MOCK_PROFILE=<별칭>으로 하나를 고른다" % len(demos)
    return demos[0], None


ENV_DEMO = ("APP_KEY_MOCK", "APP_SECRET_MOCK")     # 키움 도구가 모의(demo)일 때 읽는 환경변수 이름
ENV_REAL = ("APP_KEY", "APP_SECRET")               # 실전일 때 읽는 이름: 모의 주문기의 프로세스에 있으면 뜨지 않는다


def env_keys(env):
    """모의 전용 키 파일로 뜨는 길(키 저장소가 없는 서버)을 쓰는가 → (쓴다, 안 되는 까닭 또는 None).
    MOCK_KEYS=env일 때만 쓴다(띄우는 스크립트가 모의 전용 파일을 읽었을 때 건다). 값은 읽지 않는다: 이름이 있는지 · 비었는지만 본다."""
    if (env.get("MOCK_KEYS") or "") != "env":
        return False, None
    if any(env.get(k) for k in ENV_REAL):
        return True, "실전 키 이름(APP_KEY · APP_SECRET)이 이 프로세스에 있음 — 모의 전용 키 파일만 읽게 띄운다(./live/run_mock.sh · cloud/mock.sh)"
    if env.get("KIWOOM_PROFILE") or env.get("MOCK_PROFILE"):
        return True, "KIWOOM_PROFILE · MOCK_PROFILE이 걸려 있음 — 모의 전용 키 파일로 뜰 때는 등록 이름을 쓰지 않는다"
    if (env.get("KIWOOM_MODE") or "") != "demo":
        return True, "모의 전용 키 파일에 KIWOOM_MODE=demo가 없음"
    if not all(env.get(k) for k in ENV_DEMO):
        return True, "모의 전용 키 파일에 APP_KEY_MOCK · APP_SECRET_MOCK이 없음(값은 사용자가 서버에서 직접 적는다)"
    return True, None


def connect(env=None):
    """모의 등록으로 붙는 Broker. 키 값은 읽지 않는다(SDK가 자격 증명 저장소나 환경변수에서 쓴다). 안 되는 까닭은 모두 NotDemo로 낸다(다시 띄우지 않게)."""
    env = os.environ if env is None else env
    via_env, why = env_keys(env)
    if why:
        raise NotDemo(why)
    try:
        import kiwoom
        from kiwoom.core.auth import get_base_url
        profiles = {} if via_env else {a: p.mode for a, p in kiwoom.load_profiles().items()}
    except Exception as e:
        raise NotDemo("키움 등록을 읽지 못함(%s) — uvx --from kwcli python -m live.mock … 으로 돌린다" % type(e).__name__)
    if via_env:                                                       # 서버: 등록(프로필)을 쓰지 않고 mode를 demo로 못박아 붙는다
        try:
            sel = kiwoom.describe_selection("demo")
            if sel.mode != "demo" or getattr(sel, "uses_profile", False):
                raise NotDemo("모의 전용 키 파일로 고른 것이 모의가 아님")
            client = kiwoom.get_client("demo")
        except NotDemo:
            raise
        except Exception as e:
            raise NotDemo("모의 전용 키 파일로 붙지 못함(%s)" % type(e).__name__)
        return Broker(client, base=lambda: get_base_url(client.auth.mode))
    alias, why = demo_profile(profiles, env.get("MOCK_PROFILE"))
    if why:
        raise NotDemo(why)
    try:
        if kiwoom.describe_selection(profile=alias).mode != "demo":
            raise NotDemo("고른 등록이 모의가 아님")
        client = kiwoom.get_client(profile=alias)
    except NotDemo:
        raise
    except Exception as e:                                            # KIWOOM_MODE 같은 환경변수가 모의 등록과 부딪치면 SDK가 오류를 낸다
        raise NotDemo("모의 등록으로 붙지 못함(%s) — KIWOOM_MODE · KIWOOM_PROFILE 환경변수가 걸려 있는지 본다" % type(e).__name__)
    return Broker(client, base=lambda: get_base_url(client.auth.mode))


class Broker:
    """모의 서버에만 말한다. 보내기 직전마다 mode와 주소를 다시 본다."""

    def __init__(self, client, base, sleep=time.sleep, clock=time.monotonic):
        self.client, self.base, self.sleep, self.clock = client, base, sleep, clock
        self.at = {}
        self.stex = "1"                                              # 모의는 KRX만(공식 안내). 거절되면 통합(0)으로 한 번 바꿔 본다
        self._guard()

    def _guard(self):
        mode = getattr(getattr(self.client, "auth", None), "mode", None)
        url = self.base()
        if mode != "demo" or url != MOCK_URL:
            raise NotDemo("모의 서버가 아님(mode=%s) — 보내지 않는다" % mode)

    def _req(self, api_id, path, body, headers=None):
        for attempt in (1, 2, 3):
            self._guard()
            wait = self.at.get(api_id, -1e9) + LIMIT["tr_gap_sec"] - self.clock()
            if wait > 0:
                self.sleep(wait)
            self.at[api_id] = self.clock()
            try:
                return self.client.request(api_id=api_id, path=path, body=body, **({"extra_headers": headers} if headers else {}))
            except Exception as e:
                if kind(e) == "mode":                                 # 서버가 키와 서버의 모드가 다르다고 했다(8030 · 8031): 더 보내지 않는다
                    raise NotDemo("서버가 모드가 다르다고 답함 — 보내지 않는다")
                if kind(e) != "busy" or attempt == 3:                 # 요청 한도(1700 ~ 1702)는 서버가 받지 않은 것이다: 간격을 두고 두 번까지 다시 보낸다
                    raise

    def call(self, api_id, path, body):
        return self._req(api_id, path, body).body

    def rows(self, api_id, path, body, key):
        """목록 조회. 이어지는 쪽이 있으면 따라 받는다(LIMIT pages까지)."""
        out, headers = [], None
        for _ in range(LIMIT["pages"]):
            r = self._req(api_id, path, body, headers)
            out += r.body.get(key) or []
            c = getattr(r, "continuation", None)
            if not (c and getattr(c, "has_next", False) and getattr(c, "next_key", None)):
                break
            headers = {"cont-yn": "Y", "next-key": c.next_key}
        return scrub(out)

    # ---- 주문(모의는 지정가 0 · 시장가 3만 받는다)
    def buy(self, code, qty, price):
        assert qty > 0 and price > 0
        return self.call("kt10000", "/api/dostk/ordr", {"dmst_stex_tp": "KRX", "stk_cd": code, "ord_qty": str(int(qty)), "ord_uv": str(int(price)), "trde_tp": "0", "cond_uv": ""}).get("ord_no")

    def sell(self, code, qty, price=None):
        assert qty > 0
        return self.call("kt10001", "/api/dostk/ordr", {"dmst_stex_tp": "KRX", "stk_cd": code, "ord_qty": str(int(qty)), "ord_uv": "" if price is None else str(int(price)),
                                                         "trde_tp": "3" if price is None else "0", "cond_uv": ""}).get("ord_no")

    def cancel(self, code, ord_no):
        return self.call("kt10003", "/api/dostk/ordr", {"dmst_stex_tp": "KRX", "orig_ord_no": str(ord_no), "stk_cd": code, "cncl_qty": "0"}).get("ord_no")

    # ---- 조회
    def _acnt(self, api_id, body, key):
        try:
            return self.rows(api_id, "/api/dostk/acnt", dict(body, stex_tp=self.stex), key)
        except NotDemo:
            raise
        except Exception as e:
            if self.stex == "0" or kind(e) != "no":
                raise
            self.stex = "0"
            return self.rows(api_id, "/api/dostk/acnt", dict(body, stex_tp="0"), key)

    def fills(self, code):
        """오늘의 체결 줄들(주문번호 · 체결가 · 체결량 · 미체결수량 …)."""
        return self._acnt("ka10076", {"stk_cd": code, "qry_tp": "1", "sell_tp": "0", "ord_no": ""}, "cntr")

    def open_orders(self, code):
        return self._acnt("ka10075", {"all_stk_tp": "1", "trde_tp": "0", "stk_cd": code}, "oso")

    def quote(self, code):
        """(매도 1호가, 매수 1호가). 없으면 None."""
        b = self.call("ka10004", "/api/dostk/mrkcond", {"stk_cd": code})
        return num(b.get("sel_fpr_bid")) or None, num(b.get("buy_fpr_bid")) or None

    def info(self, code):
        b = self.call("ka10001", "/api/dostk/stkinfo", {"stk_cd": code})
        return {"cur": num(b.get("cur_prc")), "up": num(b.get("upl_pric")), "low": num(b.get("lst_pric")), "base": num(b.get("base_pric"))}

    def cash(self):
        """예수금(원). 모의 서버가 이 조회를 받지 않으면 오류가 난다."""
        return num(self.call("kt00001", "/api/dostk/acnt", {"qry_tp": "3"}).get("entr"))

    def holdings(self):
        """{종목: 든 수량}. 같은 종목이 여러 줄이면 더한다."""
        out = {}
        for r in self.rows("kt00018", "/api/dostk/acnt", {"qry_tp": "2", "dmst_stex_tp": "KRX"}, "acnt_evlt_remn_indv_tot"):
            c = code6(r.get("stk_cd"))
            out[c] = out.get(c, 0) + (num(r.get("rmnd_qty")) or 0)
        return out


def order_fill(rows, ord_no, qty):
    """체결 줄들에서 주문 하나의 (체결 수량, 평균 체결가). 줄이 체결마다인지 주문마다 누계인지 모르므로 둘 다 견딘다:
    수량은 (주문 수량 − 가장 작은 미체결수량)과 체결량의 합 가운데 작은 쪽(일부만 차고 거둔 주문의 미체결수량이 0으로 와도 다 찬 것으로 세지 않는다), 값은 체결가 × 체결량의 평균."""
    mine = [r for r in rows if same_no(r.get("ord_no"), ord_no)]
    if not mine:
        return 0, None
    left = [num(r.get("oso_qty")) for r in mine if num(r.get("oso_qty")) is not None]
    got = [(num(r.get("cntr_pric")), num(r.get("cntr_qty"))) for r in mine]
    got = [(p, q) for p, q in got if p and q]
    if not got:
        return 0, None                                                # 값이 없으면 체결로 치지 않는다(다음 조회에서 다시 본다)
    done = sum(q for _, q in got)
    if left:
        done = min(done, max(0, qty - min(left)))
    return min(done, qty), sum(p * q for p, q in got) / sum(q for _, q in got)


# ---------------------------------------------------------------- 장부를 따라 내기
class Mirror:
    def __init__(self, broker, day, out=None, accounts=("gen", "pen"), notify=None, book_file="book_live.json"):
        out = out or OUT
        self.b, self.day, self.out, self.accounts = broker, day, out, tuple(accounts)
        self.notify = notify or (lambda *a, **k: None)
        self.book_path = os.path.join(out, book_file)
        self.path = os.path.join(out, "mock_state.json")
        self.open_t, self.close_t = hours(day)
        self.c0 = self.close_t - 600                                  # 종가 단일가 주문 접수가 시작되는 때(15:20)
        self.codes = {k: BOOK.SETUPS[k]["code"] for k in self.accounts}
        self.told, self.polled, self.err_at, self.excess = set(), {}, {}, {}
        self.hold_at, self.asked_at, self.dirty = -1e9, -1e9, True    # 계좌를 마지막으로 읽은 때 · 물어본 때 · 체결을 본 뒤 아직 안 읽었나
        self._sync_at, self._sync_n, self.miss_n = -1e9, 0, 0
        self.s = self._load()

    # ---- 파일
    def _load(self):
        s = None
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                s = json.load(f)                                      # 깨져 있으면 여기서 멈춘다: 낸 것을 모른 채 새로 내지 않는다
        if not s:
            s = {"v": 2, "day": None, "pos": {}, "orders": {}, "n": {}, "flow": {}, "val0": {}, "pos0": {}, "net": {}, "stray": {}}
        if s["day"] != self.day:                                      # 새 날: 든 것(pos)만 넘긴다
            s.update(day=self.day, orders={}, n={}, flow={}, val0={}, pos0={}, net={}, stray={})
        for name in ("stray", "pos0", "net"):
            s.setdefault(name, {})
        s["synced"] = False                                           # 켤 때마다 모의 계좌와 다시 맞댄다
        for r in s["orders"].values():
            if r["st"] == "sending":                                  # 적고 나서 보내기 전후에 죽었다: 갔는지 모른다 → 모의 계좌에서 찾아본다(_resolve)
                r["st"] = "unknown"
        return s

    def save(self, must=False):
        """상태를 파일에 적는다. 적지 못하면 알리고 계속 간다(파는 일을 막지 않는다 — 파는 수량은 계좌에서 읽으므로 기록이 없어도 틀리지 않는다).
        must: 적지 못하면 오류를 낸다(매수를 보내기 전: 적지 못한 매수는 보내지 않는다)."""
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.s, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except OSError as e:
            if must:
                raise
            self.oops("save", e)
            self.tell("crit", "nosave", "모의 주문기가 상태 파일을 적지 못함(%s) — 매수는 내지 않고 매도는 계속 낸다" % type(e).__name__)

    def log(self, ev, **kw):
        journal(self.out, self.day, ev, **kw)

    def tell(self, level, key, msg):
        if key in self.told:
            return
        self.told.add(key)
        self.log("alert", level=level, key=key, msg=msg)
        self.notify(level, "모의 주문기", msg, key="mock:" + key)

    def oops(self, what, e, **kw):
        """조회 · 취소의 오류를 적는다(같은 것은 30초에 한 번)."""
        key, t = (what, type(e).__name__), time.monotonic()
        if t - self.err_at.get(key, -1e9) >= 30:
            self.err_at[key] = t
            self.log("error", what=what, err=errtxt(e), **kw)

    def read_book(self):
        """장부 파일(오늘 것일 때만). 그림자 매매가 통째로 바꿔 쓰므로 읽는 중에 깨지지 않는다."""
        try:
            with open(self.book_path, encoding="utf-8") as f:
                s = json.load(f)
        except (OSError, ValueError):
            return None
        return s if s.get("day") == self.day else None

    def name(self, k):
        return BOOK.SETUPS[k]["name"]

    # ---- 모의 계좌에 든 것
    def refresh(self, now):
        """모의 계좌를 읽어 든 수량을 그 값으로 덮어쓴다. 읽으면 True."""
        self.asked_at = now
        try:
            have = self.b.holdings()
        except NotDemo:
            raise
        except Exception as e:
            self.miss_n += 1
            self.asked_at = now + min(300, 10 * self.miss_n)          # 때마다 읽는 것(step)은 간격을 늘린다. 팔기 직전의 조회는 그대로 한다
            self.oops("holdings", e)
            return False
        self.miss_n = 0
        old = {c: self.s["pos"].get(c, 0) for c in self.codes.values()}
        for c in self.codes.values():
            self.s["pos"][c] = have.get(c, 0)
        self.hold_at, self.dirty = now, False
        if old != {c: self.s["pos"][c] for c in old}:
            self.save()
        return True

    def sync(self, now=0.0):
        """켠 뒤 한 번: 꺼져 있던 동안의 체결을 적고, 든 수량을 모의 계좌의 값으로 맞춘다. 계좌를 세 번 못 읽으면 적어 둔 수량으로 간다(체결 조회로만 센다)."""
        if self.s.get("synced") or now - self._sync_at < 10:
            return
        self._sync_at = now
        before = {c: self.s["pos"].get(c, 0) for c in self.codes.values()}
        had = any(r["st"] in LIVE or (r["st"] == "cancel" and not r.get("closed")) for r in self.s["orders"].values())
        self.poll(now, force=True)                                    # 체결을 먼저 적는다. 든 수량은 바로 아래에서 계좌 값으로 덮으므로 같은 체결을 두 번 세지 않는다
        if not self.refresh(now):
            self._sync_n += 1
            if self._sync_n >= 3:
                self.s["synced"] = True
                self.save()
                self.tell("warn", "nosync", "모의 계좌의 든 것을 읽지 못함 — 적어 둔 수량으로 간다(체결 조회로만 센다)")
            return
        pos = {c: self.s["pos"].get(c, 0) for c in self.codes.values()}
        if before != pos and not had:
            self.tell("warn", "pos", "적어 둔 수량 %s 대 모의 계좌 %s — 모의 계좌의 값을 따른다" % (before, pos))
        self.s["synced"] = True
        self.save()
        self.log("sync", before=before, pos=pos)

    def alive(self, r, now):
        """나가 있는 주문인가. until을 넘기면 체결 조회가 안 돼도 더는 나가 있는 것으로 세지 않는다(든 수량은 계좌 조회가 답이다)."""
        return r["st"] in LIVE and now < r.get("until", 1e18)

    def _open(self, code, side, now):
        return sum(r["qty"] - r.get("filled", 0) for r in self.s["orders"].values() if r["code"] == code and r["side"] == side and self.alive(r, now))

    def sellable(self, code, now):
        """지금 팔 수 있는 수량: 든 수량 − 내 놓은 매도."""
        return max(0, self.s["pos"].get(code, 0) - self._open(code, "sell", now))

    def held(self, code, now):
        """든 것으로 치는 수량: 든 수량 − 팔리는 중 + 사는 중(갔는지 모르는 것도 간 것으로 친다)."""
        return self.sellable(code, now) + self._open(code, "buy", now)

    @staticmethod
    def after(a):
        """장부가 지금 내 놓은 매도를 다 하고 나면 드는 수량. 주문기는 이보다 많이 들지 않는다."""
        return max(0, sum(g["qty"] for g in (a.get("legs") or {}).values()) - sum(o["qty"] for o in a["orders"].values() if o["side"] == "sell" and o["st"] == "new"))

    def _until(self, side, now):
        if now < self.open_t:
            return self.open_t + 60                                   # 장 전에 낸 것은 시가 단일가까지
        if now >= self.c0:
            return self.close_t + 60                                  # 15:20 뒤에 낸 것은 종가 단일가까지
        return now + (LIMIT["unfilled_sec"] + 15 if side == "buy" else 60)

    # ---- 한도
    def _stop(self, name):
        return os.path.exists(os.path.join(self.out, name))

    def cap(self, k, a):
        """이 구성에서 한 종목에 가장 많이 드는 돈(원)."""
        return min(LIMIT["max_money"], 1.05 * BOOK.SETUPS[k]["cap"] * (a.get("eq0") or 0))

    def day_pct(self, k, a, mark=None):
        """모의 쪽 그날 손익(계좌 %): 오늘 사고판 돈 + 지금 든 것의 값 − 아침에 들고 있던 것의 값. 모르면 None.
        든 수량은 계좌에서 읽은 값이 아니라 '아침에 든 것 + 적어 둔 체결'로 센다: 사고판 돈(flow)과 같은 체결만 보므로, 체결을 적기 전에 계좌가 먼저 바뀌어도 손익이 튀지 않는다.
        mark: 방금 안 지금 값(없으면 장부 파일의 평가 값 — 마지막으로 저장한 때의 것)."""
        v0 = self.s["val0"].get(k, 0.0)
        marks = [g.get("mark") for g in (a.get("legs") or {}).values() if g.get("mark")]
        last = [o.get("px") for o in self.s["orders"].values() if o["acc"] == k and o.get("px")]
        mark = mark or (marks[-1] if marks else (last[-1] if last else None))
        pos = max(0, self.s["pos0"].get(k, 0) + self.s["net"].get(k, 0))
        if v0 is None or (pos and not mark):
            return None
        return (self.s["flow"].get(k, 0.0) + pos * (mark or 0) - v0) / (a.get("eq0") or 1e18) * 100

    def refuse_buy(self, k, a, code, qty, price, now, mark=None):
        """사지 않을 까닭(없으면 None). 파는 일에는 쓰지 않는다."""
        if self._stop("MOCK_OFF") or self._stop("STOP"):
            return "멈춤 파일이 있음"
        if code != BOOK.SETUPS[k]["code"]:
            return "이 계좌의 종목이 아님"
        if not (self.open_t <= now < self.close_t):
            return "장 시간이 아님"
        if self.s["n"].get(k, 0) >= LIMIT["max_orders"]:
            return "하루 매수 주문 수 한도(%d건)" % LIMIT["max_orders"]
        if qty <= 0 or not price or price <= 0:
            return "수량이나 값을 정하지 못함"
        if (self.held(code, now) + qty) * price > self.cap(k, a):
            return "가장 많이 드는 수량 한도(%s원)" % format(int(self.cap(k, a)), ",")
        r = self.day_pct(k, a, mark or price)
        if r is not None and r <= -LIMIT["day_loss_pct"]:
            return "하루 손실 한도 −%.0f%%에 닿음(%.1f%%)" % (LIMIT["day_loss_pct"], r)
        return None

    # ---- 한 걸음: 장부의 주문할 일을 보고 낼 것을 낸다
    def step(self, book, now):
        if not self.s.get("synced"):
            return
        busy = any(self.s["pos"].get(c, 0) for c in self.codes.values()) or any(self.alive(r, now) for r in self.s["orders"].values())
        if (self.dirty or now - self.hold_at >= LIMIT["hold_sec" if busy else "idle_sec"]) and now - self.asked_at >= 5:
            self.refresh(now)                                         # 든 수량은 계좌가 답이다: 체결을 본 뒤, 그리고 때마다 다시 읽는다
        for k in self.accounts:                                       # 첫 바퀴: 모든 계좌의 파는 일(과 거두는 일). 한 계좌의 매수가 다른 계좌의 매도를 늦추지 않게
            a = book["acc"][k]
            self._val0(k, a)
            if a.get("halted"):                                       # 장부가 하루 손실 한도에 닿았다: 나가 있는 매수를 거둔다(매도는 아래에서 따라 낸다)
                for key, r in list(self.s["orders"].items()):
                    if r["acc"] == k and r["side"] == "buy" and r["st"] in ("sent", "part"):
                        self._cancel(key, r, "장부가 하루 손실 한도에 닿음", now)
            for oid, o in a["orders"].items():
                key = "%s|%s" % (k, oid)
                rec = self.s["orders"].get(key)
                if rec is not None and rec["st"] == "sending" and now - rec["at"] > 5:   # 보내다 만 것(이 프로세스 안에서): 갔는지 모르는 것으로 보고 계좌에서 찾는다
                    rec["st"] = "unknown"
                    self.save()
                elif o["side"] != "sell":
                    if rec is not None and rec["st"] in ("sent", "part") and o["st"] in ("cancel", "fail"):
                        self._cancel(key, rec, "장부가 거둠(%s)" % o.get("why", ""), now)
                elif rec is None:
                    self._sell(k, a, key, o, now)
                elif (rec["st"] in ("reject", "miss", "lapsed") and now < self.close_t
                      and now - rec["at"] >= (5 if rec.get("tries", 1) < LIMIT["sell_tries"] else LIMIT["sell_again_sec"])):
                    self._sell(k, a, key, o, now, tries=rec.get("tries", 1) + 1)   # 안 된 매도는 다시 낸다(그때마다 계좌를 다시 읽어 남은 만큼만). 매수는 다시 내지 않는다
        for k in self.accounts:                                       # 둘째 바퀴: 사는 일, 그리고 장부에 없는 든 것
            a = book["acc"][k]
            for oid, o in a["orders"].items():
                key = "%s|%s" % (k, oid)
                if o["side"] == "buy" and key not in self.s["orders"]:
                    self._buy(k, a, key, o, now)
            self._stray(k, a, now)

    def _val0(self, k, a):
        """오늘 처음 본 장부: 아침에 들고 있던 것의 값(하루 손익의 바탕). 값을 모르면 None(손익을 모르는 것으로 둔다)."""
        if k in self.s["val0"]:
            return
        code = self.codes[k]
        pos, ref = self.s["pos"].get(code, 0), next((g.get("mark") or g.get("buy") for g in (a.get("legs") or {}).values()), None)
        if pos and not ref:
            try:
                ref = self.b.info(code)["cur"]
            except NotDemo:
                raise
            except Exception as e:
                self.oops("info", e)
        self.s["val0"][k], self.s["pos0"][k] = (pos * ref if ref else (0.0 if not pos else None)), pos
        self.save()

    def _sell(self, k, a, key, o, now, tries=1):
        """장부의 매도를 따라 낸다. 수량은 장부의 수량이 아니라 (모의 계좌에서 지금 팔 수 있는 수량 − 장부가 들고 갈 수량)이다."""
        code, how = self.codes[k], o["how"]
        if self._stop("MOCK_OFF"):
            return self.tell("warn", "off", "MOCK_OFF 파일이 있어 아무것도 내지 않음")
        if now < self.open_t - 1800:
            return                                                    # 장 시작 30분 전부터 받는다
        if now >= self.close_t:
            if tries == 1:
                self.refresh(now)
                left = self.sellable(code, now) - self.after(a)
                if left > 0:
                    self._skip(key, k, code, o, "장이 끝나 팔지 못함 — 모의 계좌에 남은 %d주는 다음 장날 아침에 '장부에 없는 든 것'으로 판다" % left, level="crit")
                else:
                    self._skip(key, k, code, o, "장이 끝난 뒤에 봄(팔 것 없음)")
            return
        if how == "close" and now < self.c0 + 1:
            return                                                    # 종가 단일가 주문은 15:20:01 뒤에(그 전에 내면 장중에 체결된다)
        self.refresh(now)                                             # 못 읽으면 적어 둔 수량으로
        qty = self.sellable(code, now) - self.after(a)
        if qty <= 0:
            why = "팔 것이 없음(모의 계좌에서 팔 수 있는 것 %d주 · 장부가 들고 갈 것 %d주)" % (self.sellable(code, now), self.after(a))
            if tries == 1:
                return self._skip(key, k, code, o, why)
            self.s["orders"][key].update(st="none", why=why)
            self.save()
            return self.log("none", id=key, why=why)
        self._send(key, k, code, "sell", qty, None, how, now, tries)

    def _buy(self, k, a, key, o, now):
        """장부의 매수를 따라 낸다. 장부가 드는 수량까지만 산다."""
        code, how = self.codes[k], o["how"]
        if o["st"] in ("cancel", "fail"):
            return self._skip(key, k, code, o, "장부가 거둠(%s)" % o.get("why", ""))
        if self._stop("MOCK_OFF"):
            return self.tell("warn", "off", "MOCK_OFF 파일이 있어 아무것도 내지 않음")
        if how == "now":
            if o["st"] != "done":
                return                                                # 장부가 체결을 셈한 뒤에 산다(장부가 거두면 사지 않는다)
            t0 = o.get("t") or o["at"]
            if now - t0 > LIMIT["buy_late_sec"]:
                return self._skip(key, k, code, o, "장부가 산 뒤 %d초가 지나 사지 않음" % (now - t0), level="warn")
            want, target = o.get("filled") or 0, self.after(a)
        elif how == "close":
            if o["st"] != "new":
                return self._skip(key, k, code, o, "종가 단일가가 지나 사지 않음")
            if now < self.c0 + LIMIT["close_wait_sec"]:
                return                                                # 15:20:10부터(그 전에 내면 장중에 체결되고, 장부의 종가 매도가 아직 안 보일 수 있다)
            want, target = o["qty"], self.after(a) + o["qty"]
        else:
            return self._skip(key, k, code, o, "시가 단일가 매수는 다루지 않음")
        qty = min(want, target - self.held(code, now))                # 장부가 드는 수량까지만(이미 든 것 · 사는 중인 것을 빼고, 팔리는 중인 것은 든 것으로 치지 않는다)
        late = how == "close" and now > self.close_t - 20
        if qty <= 0:
            if how == "close" and not late:
                return                                                # 먼저 팔 것이 아직 안 나갔을 수 있다: 다음 걸음에 다시 본다
            return self._skip(key, k, code, o, "살 것이 없음(장부 %d주 · 모의 계좌는 이미 %d주)" % (target, self.held(code, now)))
        if late:
            return self._skip(key, k, code, o, "종가 단일가에 늦어 사지 않음", level="warn")
        if how == "now":
            ref = o.get("px")
            if not ref or now - t0 > 5:                               # 장부가 방금(5초 안) 산 값이 있으면 그 값으로 낸다(같은 TR은 1초에 한 번이라 호가를 물으면 둘째 계좌가 1초 늦는다)
                try:
                    ref = max(self.b.quote(code)[0] or 0, ref or 0)
                except NotDemo:
                    raise
                except Exception as e:
                    self.oops("quote", e, code=code)
            if not ref:
                return self._skip(key, k, code, o, "값을 몰라 사지 않음", level="warn")
            price = up(ref, LIMIT["up_ticks"])
            if o.get("px") and price > o["px"] * 1.01:                # 장부가 산 값보다 1% 넘게 비싸게는 내지 않는다
                price = floor_tick(o["px"] * 1.01)
        else:
            ref = None
            try:
                ref = self.b.info(code)["cur"]                        # 지금 값. 장부 파일의 평가 값(mark)은 마지막으로 저장한 때의 것이라 낡았을 수 있다
            except NotDemo:
                raise
            except Exception as e:
                self.oops("info", e, code=code)
            if not ref:
                ref = next((g.get("mark") for g in (a.get("legs") or {}).values() if g.get("mark")), None)
            if not ref:
                if now < self.close_t - 60:
                    return                                            # 다음 걸음에 다시 물어본다
                return self._skip(key, k, code, o, "값을 몰라 사지 않음", level="warn")
            price = floor_tick(ref * (1 + LIMIT["close_up_pct"] / 100))
        if o.get("amt"):
            qty = min(qty, int(o["amt"] // (price * (1 + FEE))))      # 넣기로 한 돈을 지정가로도 넘지 않게
        room = int(self.cap(k, a) // price) - self.held(code, now)
        if 0 < room < qty:                                            # 가장 많이 드는 수량 한도: 넘는 만큼은 사지 않는다
            self.tell("warn", "cap:" + key, "%s 매수 %d주를 한도(%s원)에 맞춰 %d주로 줄임" % (self.name(k), qty, format(int(self.cap(k, a)), ","), room))
            qty = room
        why = self.refuse_buy(k, a, code, qty, price, now, mark=ref)
        if why:
            return self._skip(key, k, code, o, "사지 않음(%s)" % why, level="warn")
        self._send(key, k, code, "buy", qty, price, how, now)

    def _stray(self, k, a, now):
        """장부에 없는 든 것: 장부가 드는 수량보다 모의 계좌에 더 들어 있고(장부에도 주문기에도 나가 있는 주문이 없는데) 1분 넘게 이어지면 그만큼 시장가로 판다."""
        code = self.codes[k]
        quiet = (self.open_t - 1800 <= now < self.close_t and not self._stop("MOCK_OFF")
                 and not any(o["st"] == "new" for o in a["orders"].values())
                 and not any(r["code"] == code and (self.alive(r, now) or (r["st"] == "cancel" and not r.get("closed"))) for r in self.s["orders"].values()))
        if not quiet or self.sellable(code, now) <= self.after(a):
            self.excess.pop(k, None)
            return
        if now - self.excess.setdefault(k, now) < LIMIT["stray_sec"]:
            return
        self.excess.pop(k, None)
        if not self.refresh(now):                                     # 방금 읽은 값으로만 판다
            return
        qty = self.sellable(code, now) - self.after(a)
        if qty <= 0:
            return
        n = self.s["stray"].get(k, 0)
        if n >= LIMIT["stray_max"]:
            return self.tell("crit", "stray:" + k, "%s: 장부에 없는 %d주가 모의 계좌에 남아 있음 — 손으로 확인하거나 flatten으로 판다" % (self.name(k), qty))
        self.s["stray"][k] = n + 1
        self.tell("warn", "stray:%s:%d" % (k, n + 1), "%s: 장부에 없는 %d주를 시장가로 판다(장부가 드는 것 %d주)" % (self.name(k), qty, self.after(a)))
        self._send("%s|%s:stray%d:sell" % (k, self.day, n + 1), k, code, "sell", qty, None, "now", now)

    def _skip(self, key, k, code, o, why, level=None):
        self.s["orders"][key] = {"acc": k, "code": code, "side": o["side"], "qty": o["qty"], "how": o["how"], "st": "skip", "why": why}
        self.save()
        self.log("skip", id=key, why=why)
        if level:
            self.tell(level, "skip:" + key, "%s %s: %s" % (self.name(k), "매수" if o["side"] == "buy" else "매도", why))

    def _send(self, key, k, code, side, qty, price, how, now, tries=1):
        rec = self.s["orders"][key] = {"acc": k, "code": code, "side": side, "qty": int(qty), "how": how, "limit": price, "st": "sending",
                                       "at": round(now, 1), "until": round(self._until(side, now), 1), "filled": 0, "tries": tries}
        if side == "buy":
            self.s["n"][k] = self.s["n"].get(k, 0) + 1
        try:
            self.save(must=side == "buy")                             # 보내기 전에 적는다: 여기서 죽으면 다시 켠 뒤 '갔는지 모름'으로 다룬다(두 번 내지 않는다)
        except OSError as e:
            rec.update(st="reject", why="상태 파일을 적지 못해 보내지 않음(%s)" % type(e).__name__)
            self.log("reject", id=key, err=rec["why"])
            return self.tell("crit", "nosave", "모의 주문기가 상태 파일을 적지 못함(%s) — 매수는 내지 않고 매도는 계속 낸다" % type(e).__name__)
        self.log("send", id=key, code=code, side=side, qty=int(qty), limit=price, how=how, tries=tries)
        word = "매도" if side == "sell" else "매수"
        try:
            no = self.b.buy(code, qty, price) if side == "buy" else self.b.sell(code, qty, price)
        except NotDemo:
            raise
        except Exception as e:
            sure = kind(e) in ("no", "busy")                          # 서버가 받지 않았다고 답한 것(주문은 들어가지 않았다). 아니면 갔는지 모른다
            rec.update(st="reject" if sure else "unknown", why=errtxt(e))
            self.save()
            self.log("reject" if sure else "unknown", id=key, err=rec["why"])
            if side == "buy":
                self.tell("warn", "send:" + key, "%s 매수 주문이 %s — %s" % (self.name(k), "거절됨(다시 내지 않는다)" if sure else "갔는지 모름(계좌에서 찾아본다)", rec["why"][:120]))
            elif not sure:
                self.tell("warn", "send:%s:%d" % (key, tries), "%s 매도 주문이 갔는지 모름(계좌에서 찾아본다) — %s" % (self.name(k), rec["why"][:120]))
            elif tries <= LIMIT["sell_tries"]:
                last = tries == LIMIT["sell_tries"]
                self.tell("crit" if last else "warn", "send:%s:%d" % (key, tries), "%s 매도 주문이 %d번째 거절됨(%s) — %s" % (
                    self.name(k), tries, "이제 %d초마다 장 끝까지 다시 낸다" % LIMIT["sell_again_sec"] if last else "5초 뒤 다시 낸다", rec["why"][:120]))
            return
        rec.update(st="sent" if no else "unknown", ord_no=no)         # 주문번호가 없는 답: 갔는지 모르는 것으로 보고 계좌에서 찾는다
        self.save()
        self.log("ack", id=key, ord_no=no, word=word)

    def _cancel(self, key, rec, why, now=0.0):
        try:
            self.b.cancel(rec["code"], rec["ord_no"])
        except NotDemo:
            raise
        except Exception as e:
            rec["cancel_n"] = rec.get("cancel_n", 0) + 1
            self.oops("cancel", e, id=key, n=rec["cancel_n"])
            if kind(e) == "?" and rec["cancel_n"] < 3:
                self.save()
                return                                                # 갔는지 모름: 다음 걸음에 다시(세 번까지)
            why += " · 취소가 %s(%s)" % ("거절됨 — 이미 끝난 주문일 수 있다" if kind(e) != "?" else "세 번 실패", type(e).__name__)   # 더 조르지 않는다. 뒤에 체결되면 계좌 조회가 든 수량을 맞춘다
        rec.update(st="cancel", why=why, cancel_at=round(now, 1))
        self.dirty = True
        self.save()
        self.log("cancel", id=key, why=why, filled=rec.get("filled", 0))

    # ---- 체결 보기
    def poll(self, now, force=False):
        watch = [(key, r) for key, r in self.s["orders"].items() if r["st"] in ("sent", "part", "unknown") or (r["st"] == "cancel" and not r.get("closed"))]
        moved = {}
        for code in sorted({r["code"] for _, r in watch}):
            mine = [(key, r) for key, r in watch if r["code"] == code]
            hot = any(self.alive(r, now) or r["st"] == "cancel" for _, r in mine)
            if not force and now - self.polled.get(code, -1e9) < (2 if hot else 15):
                continue
            self.polled[code] = now
            for key, r in mine:
                if r["st"] == "unknown":
                    self._resolve(key, r, code, now)
            try:
                rows = self.b.fills(code)
            except NotDemo:
                raise
            except Exception as e:
                rows = None                                           # 체결을 못 읽어도 아래의 시간으로 하는 일(남은 매수 거두기 · 확인 못 한 주문 닫기)은 한다
                self.oops("fills", e, code=code)
            for key, r in mine:
                if r["st"] == "unknown":
                    continue
                got, px = order_fill(rows, r.get("ord_no"), r["qty"]) if rows is not None else (0, None)
                if got > r.get("filled", 0):
                    moved[code] = moved.get(code, 0) + self._filled(key, r, got, px)
                if r["st"] == "cancel":
                    if rows is not None and now - r.get("cancel_at", 0) >= 3:
                        r["closed"] = True                            # 거둔 뒤 한 번 더 본 것으로 끝(그 뒤의 체결은 계좌 조회가 든 수량을 맞춘다)
                        self.save()
                elif r["filled"] >= r["qty"]:
                    r["st"] = "filled"
                    self.save()
                elif r["side"] == "buy" and r["how"] == "now" and now - r["at"] > LIMIT["unfilled_sec"]:
                    self._cancel(key, r, "%d초 안에 다 차지 않아 남은 것을 거둠" % LIMIT["unfilled_sec"], now)
                    self.tell("warn", "part:" + key, "%s 매수 %d주 가운데 %d주만 체결 — 남은 것은 거둠" % (self.name(r["acc"]), r["qty"], r["filled"]))
                elif now > r.get("until", 1e18) + 30:
                    r.update(st="lapsed", why="체결을 확인하지 못함(%d주 가운데 %d주)" % (r["qty"], r["filled"]))   # 든 수량은 계좌 조회가 답이다. 매도면 다시 볼 때 남은 만큼만 다시 낸다
                    self.dirty = True
                    self.save()
                    self.log("lapsed", id=key, filled=r["filled"])
                elif r["filled"] and r["st"] != "part":
                    r["st"] = "part"
                    self.save()
        if moved and not self.refresh(now):                           # 새 체결을 봤다: 든 수량을 계좌에서 다시 읽는다. 못 읽을 때만 체결 수량으로 더하고 뺀다
            for code, d in moved.items():
                self.s["pos"][code] = max(0, self.s["pos"].get(code, 0) + d)
            self.dirty = True
            self.save()

    def _filled(self, key, r, got, px):
        """새로 본 체결을 적는다 → 든 수량이 달라진 만큼(산 것 +, 판 것 −). 든 수량 자체는 poll이 계좌를 읽어 정한다."""
        add = got - r.get("filled", 0)
        money = got * px - r.get("filled", 0) * (r.get("px") or 0)    # 이번에 더 체결된 돈(평균가는 쌓인 값이라 차이로 센다)
        r.update(filled=got, px=round(px, 4))
        sign = 1 if r["side"] == "buy" else -1
        self.s["flow"][r["acc"]] = self.s["flow"].get(r["acc"], 0.0) - sign * money * (1 + sign * FEE)   # 실제 수수료로
        self.s["net"][r["acc"]] = self.s["net"].get(r["acc"], 0) + sign * add
        self.save()
        self.log("fill", id=key, filled=got, px=round(px, 2))
        return sign * add

    def _resolve(self, key, r, code, now):
        """갔는지 모르는 주문을 모의 계좌의 미체결 · 체결에서 찾는다. 찾으면 그 주문번호로 잇는다.
        두 번(5초 간격) 봐도 없으면 들어가지 않은 것으로 적는다: 매수는 다시 내지 않고, 매도는 다음 걸음에 계좌를 다시 읽어 남은 만큼만 다시 낸다. 여기서는 아무것도 보내지 않는다."""
        if now - r.get("at", 0) < 5 or now - r.get("look_at", -1e9) < 5:
            return                                                    # 방금 보낸 것: 서버에 보이기까지 틈을 둔다
        r["look_at"] = round(now, 1)
        known = [x.get("ord_no") for x in self.s["orders"].values() if x.get("ord_no")]
        try:
            cand = self.b.open_orders(code)                           # 미체결을 먼저, 체결을 나중에 묻는다: 그 사이에 체결돼도 어느 한쪽에는 보인다
            cand = cand + self.b.fills(code)
        except NotDemo:
            raise
        except Exception as e:
            self.oops("lookup", e, code=code)
            cand = None                                               # 조회가 안 됨: 세 번 안 되면 들어가지 않은 것으로 본다(매도를 끝없이 붙들지 않는다. 다시 낼 때는 계좌를 읽어 남은 만큼만)
        word = "매수" if r["side"] == "buy" else "매도"
        for x in cand or []:
            if num(x.get("ord_qty")) == r["qty"] and word in str(x.get("io_tp_nm", "")) and not any(same_no(x.get("ord_no"), n) for n in known):
                r.update(st="sent", ord_no=x.get("ord_no"))
                self.save()
                return self.log("found", id=key, ord_no=x.get("ord_no"))
        r["looks" if cand is not None else "blind"] = r.get("looks" if cand is not None else "blind", 0) + 1
        if r.get("looks", 0) >= 2 or r.get("blind", 0) >= 3:
            r.update(st="miss" if r["side"] == "sell" else "lost", why="모의 계좌에 그런 주문이 없음" if cand is not None else "모의 계좌에서 찾아볼 수 없음(조회 실패)")
            self.dirty = True
            self.log("miss", id=key, side=r["side"])
            if r["side"] == "buy":
                self.tell("warn", "lost:" + key, "%s 매수가 들어가지 않은 것으로 보임 — 다시 내지 않았다" % self.name(r["acc"]))
        self.save()

    # ---- 하루 끝
    def finish(self, now):
        self.poll(now, force=True)
        read = self.refresh(now)
        out = {"day": self.day, "pos": {c: self.s["pos"].get(c, 0) for c in self.codes.values()}, "orders": len(self.s["orders"]), "account_read": read}
        book = self.read_book()
        if book:
            for k in self.accounts:
                want, pos = sum(g["qty"] for g in book["acc"][k]["legs"].values()), self.s["pos"].get(self.codes[k], 0)
                out.setdefault("book", {})[self.codes[k]] = want
                if pos > want:                                        # 장부보다 많이 들고 끝났다(적게 든 것은 지정가로 덜 산 것이라 알리지 않고 기록만 한다)
                    self.tell("warn", "diff:" + k, "%s: 장부는 %d주, 모의 계좌는 %d주를 들고 끝남 — 남는 %d주는 다음 장날 아침에 주문기가 판다(바로 팔려면 flatten)" % (self.name(k), want, pos, pos - want))
        self.log("end", **out)
        return out


# ---------------------------------------------------------------- 보고(붙지 않는다)
WORD = {"sending": "보내는 중", "sent": "나감", "part": "일부 체결", "filled": "체결", "cancel": "거둠", "reject": "거절됨", "unknown": "갔는지 모름",
        "miss": "안 들어감", "lost": "안 들어감", "lapsed": "체결 확인 못 함", "none": "팔 것 없음", "skip": "내지 않음"}


def report(out=None, day=None, book_file="book_live.json"):
    """모의 체결 대 장부의 체결. 손익은 체결 값에 실제 수수료를 넣어 다시 센 것(모의 서버의 수수료 0.35%는 보지 않는다)."""
    out, lines = out or OUT, []
    try:
        with open(os.path.join(out, "mock_state.json"), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return ["모의 주문 기록이 없음(아직 돌린 적이 없다)"]
    if day and s.get("day") != day:
        return ["모의 주문 기록의 날(%s)이 %s이 아님" % (s.get("day"), day)]
    try:
        with open(os.path.join(out, book_file), encoding="utf-8") as f:
            b = json.load(f)
    except (OSError, ValueError):
        b = {}
    lines.append("모의 주문 %s — 주문 %d건 · 든 것 %s" % (s.get("day"), len(s["orders"]), {c: q for c, q in s["pos"].items() if q} or "없음"))
    for key, r in s["orders"].items():
        k, oid = key.split("|", 1)
        o = ((b.get("acc") or {}).get(k, {}).get("orders") or {}).get(oid, {}) if b.get("day") == s.get("day") else {}
        side, what = "매수" if r["side"] == "buy" else "매도", oid.split(":", 1)[1]
        if r["st"] == "skip":
            lines.append("  %-8s %s %s — 내지 않음: %s" % (BOOK.SETUPS[k]["name"], what, side, r.get("why")))
            continue
        gap = ""
        if r.get("px") and o.get("px"):
            d = round((r["px"] / o["px"] - 1) * 100 * (1 if r["side"] == "buy" else -1), 3) + 0.0   # + 0.0: −0.000으로 찍히지 않게
            gap = " · 장부 %s원보다 %+.3f%% %s" % (format(o["px"], ","), d, "불리" if d > 0 else "유리" if d < 0 else "같음")
        lines.append("  %-8s %s %s %d주 가운데 %d주 @ %s%s [%s%s]" % (BOOK.SETUPS[k]["name"], what, side, r["qty"], r.get("filled", 0), format(r["px"], ",") if r.get("px") else "—", gap,
                                                                 WORD.get(r["st"], r["st"]), " · %d번째" % r["tries"] if r.get("tries", 1) > 1 else ""))
    for k, v in (s.get("flow") or {}).items():
        lines.append("  %s: 오늘 사고판 돈의 합 %s원(실제 수수료 0.015%%로 셈. 든 것의 값은 빼고)" % (BOOK.SETUPS[k]["name"], format(round(v), ",")))
    return lines


def plan(out=None, book_file="book_live.json"):
    out = out or OUT
    try:
        with open(os.path.join(out, book_file), encoding="utf-8") as f:
            b = json.load(f)
    except (OSError, ValueError):
        return ["장부 파일이 없음"]
    how = {"now": "바로", "open": "시가 단일가", "close": "종가 단일가"}
    lines = ["장부 %s — 판정 %s · 밤 판정 %s" % (b.get("day"), (b.get("decision") or {}).get("go"), (b.get("night") or {}).get("go"))]
    for k, a in b["acc"].items():
        lines.append("  %s(%s): 든 것 %s · 주문할 일 %d건 · 매도를 다 하면 %d주" % (BOOK.SETUPS[k]["name"], BOOK.SETUPS[k]["code"], {n: g["qty"] for n, g in a["legs"].items()} or "없음", len(a["orders"]), Mirror.after(a)))
        for oid, o in a["orders"].items():
            send = ("시장가(모의 계좌에 든 것에서 장부가 들고 갈 것을 뺀 만큼)" if o["side"] == "sell"
                    else "지정가(장부가 산 값 + %d칸, 장부가 체결을 셈한 뒤)" % LIMIT["up_ticks"] if o["how"] == "now" else "지정가(지금 값 + %.0f%%, 15:20:10 뒤)" % LIMIT["close_up_pct"])
            lines.append("    %s %s %d주 · %s [%s] → 모의에는 %s" % (how[o["how"]], "매수" if o["side"] == "buy" else "매도", o["qty"], oid, o["st"], send))
    return lines


# ---------------------------------------------------------------- 명령
def _notify():
    try:
        from live import notify
        return notify.send
    except Exception:
        return None


def _lock(name="mock.lock", busy="모의 주문기가 이미 돌고 있음 — 그만둔다"):
    os.makedirs(OUT, exist_ok=True)
    f = open(os.path.join(OUT, name), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("!! %s" % busy, file=sys.stderr)
        sys.exit(4)
    return f


def cmd_check(a):
    b = connect()
    via_env = env_keys(os.environ)[0]
    print("모의 %s 붙음: mode=demo · %s" % ("전용 키 파일로" if via_env else "등록으로", MOCK_URL))
    try:
        if via_env:
            print("키 저장소 없이 뜸(서버): 이 프로세스에는 모의 키만 있다. 그림자 매매는 제 프로세스에서 실전 키 파일로 따로 돈다")
        else:
            import kiwoom
            cur = kiwoom.describe_selection().mode                    # 지금 고른 등록(그림자 매매 · 수집기가 쓰는 것). 키 값은 읽지 않는다
            print("지금 고른 등록(그림자 매매가 쓰는 것): %s" % ("실전 — 좋음" if cur == "real" else "모의 — 그림자 매매가 붙지 않는다. 터미널에서 kiwoomcli auth switch <실전 별칭>으로 되돌린다"))
    except Exception as e:
        print("지금 고른 등록을 읽지 못함(%s)" % type(e).__name__)
    bad = 0
    for name, fn, must in (("시세(호가)", lambda: b.quote(a.code), False), ("종목 정보", lambda: b.info(a.code), True), ("든 것", b.holdings, True),
                           ("오늘 체결", lambda: "%d줄" % len(b.fills(a.code)), True), ("미체결", lambda: "%d줄" % len(b.open_orders(a.code)), False)):
        try:
            print("  %-10s 됨: %s" % (name, fn()))
        except NotDemo:
            raise
        except Exception as e:
            bad += must
            print("  %-10s 안 됨%s: %s" % (name, "(꼭 필요)" if must else "", errtxt(e, 160)))
    try:
        won = b.cash()
        need = sum(M * c["cap"] for c in BOOK.SETUPS.values())
        print("  %-10s 됨: %s원%s" % ("예수금", format(won or 0, ","), "" if (won or 0) >= need else " — 두 구성을 같이 따라 내려면 %s원쯤 필요하다(모자라면 ./live/run_mock.sh gen 으로 하나만)" % format(int(need), ",")))
    except NotDemo:
        raise
    except Exception as e:
        print("  %-10s 안 됨: %s" % ("예수금", errtxt(e, 160)))
    print("주문은 내지 않았다." + (" 꼭 필요한 조회 %d가지가 안 된다 — 이대로는 주문기를 돌리지 않는다(그 줄을 알려 주면 고친다)." % bad if bad else ""))
    sys.exit(1 if bad else 0)


def cmd_probe(a):
    """1주 시험. 닿지 않는 지정가 1주 → 접수 → 미체결에 보이는지 → 취소. --fill이면 1주를 사서(매도 1호가 + 2칸) 바로 시장가로 판다.
    주문기(run)가 도는 중에도 된다: 주문기는 자기가 낸 주문번호만 본다. 시험끼리만 겹치지 않게 잠근다."""
    lock = _lock("mock_probe.lock", "1주 시험이 이미 돌고 있음 — 그만둔다")   # noqa: F841
    b = connect()
    day = time.strftime("%Y%m%d")
    i = b.info(a.code)
    print("지금 값 %s · 하한가 %s" % (i["cur"], i["low"]))
    if not i["cur"]:
        sys.exit("값을 받지 못함 — 그만둔다")
    far = max(floor_tick(i["cur"] * 0.95), up(i["low"] or 1, 1))
    no = b.buy(a.code, 1, far)
    journal(OUT, day, "probe", step="buy-far", code=a.code, limit=far, ord_no=no)
    print("닿지 않는 지정가 1주 매수(%s원) 접수: 주문번호 %s" % (format(far, ","), no))
    time.sleep(1.5)
    oo = b.open_orders(a.code)
    print("미체결에 보임: %s" % any(same_no(x.get("ord_no"), no) for x in oo))
    journal(OUT, day, "probe", step="open-orders", rows=oo)
    print("취소: %s" % b.cancel(a.code, no))
    time.sleep(1.5)
    print("취소 뒤 미체결에 남음: %s" % any(same_no(x.get("ord_no"), no) and (num(x.get("oso_qty")) or 0) > 0 for x in b.open_orders(a.code)))
    if not a.fill:
        return
    o, c = hours(day)
    if not (o + 60 <= now_sec() < c - 660):
        sys.exit("--fill은 장중(여는 시각 1분 뒤 ~ 15:19)에만 한다")
    ask = b.quote(a.code)[0] or i["cur"]
    px = up(ask, LIMIT["up_ticks"])
    no = b.buy(a.code, 1, px)
    print("1주 매수(지정가 %s원) 접수: %s" % (format(px, ","), no))
    got = 0
    for _ in range(12):
        time.sleep(1.5)
        rows = b.fills(a.code)
        got, fp = order_fill(rows, no, 1)
        if got:
            print("체결: %s원 · 든 것 %s" % (fp, b.holdings().get(a.code)))
            journal(OUT, day, "probe", step="buy-fill", rows=rows)
            break
    if not got:
        print("체결되지 않음 → 취소: %s" % b.cancel(a.code, no))
        return
    no = b.sell(a.code, 1, None)
    print("1주 시장가 매도 접수: %s" % no)
    for _ in range(12):
        time.sleep(1.5)
        rows = b.fills(a.code)
        got, fp = order_fill(rows, no, 1)
        if got:
            print("체결: %s원 · 든 것 %s" % (fp, b.holdings().get(a.code, 0)))
            journal(OUT, day, "probe", step="sell-fill", rows=rows)
            return
    print("!! 매도가 체결되지 않음 — 모의 계좌에 1주가 남아 있을 수 있다(주문기가 돌고 있으면 1분 뒤 판다. 아니면 flatten)")


def cmd_flatten(a):
    lock = _lock(busy="모의 주문기가 돌고 있음 — 먼저 끈 뒤(Ctrl-C) 다시 한다")   # noqa: F841
    b = connect()
    mine = [c["code"] for c in BOOK.SETUPS.values()]
    for code, q in b.holdings().items():
        if q > 0 and code in mine:
            print("%s %d주 시장가 매도: 주문번호 %s" % (code, q, b.sell(code, q, None)))


def cmd_run(a):
    acc = tuple(x.strip() for x in a.acc.split(",") if x.strip())
    if not acc or any(x not in BOOK.SETUPS for x in acc):
        print("!! --acc 에는 %s 만 쓴다(받은 것: %s)" % (" · ".join(BOOK.SETUPS), a.acc), file=sys.stderr)
        sys.exit(2)
    lock = _lock()                                                    # noqa: F841
    day = time.strftime("%Y%m%d")
    try:
        b = connect()
    except NotDemo as e:
        print("!! %s" % e, file=sys.stderr)
        (_notify() or (lambda *x, **k: None))("warn", "모의 주문기", str(e), key="mock:nodemo")
        sys.exit(3)
    m = Mirror(b, day, accounts=acc, notify=_notify())
    m.log("start", accounts=list(acc), until=hms(m.close_t + 600))
    print("모의 주문기 시작 %s — 계좌 %s · %s까지" % (day, ",".join(acc), hms(m.close_t + 600)), flush=True)
    seen, errs = False, {}
    while True:
        now = now_sec()
        if now >= m.close_t + 600:
            break
        try:
            m.sync(now)
            book = m.read_book()
            if book:
                if not seen:
                    seen = True
                    print("%s 장부를 읽기 시작(오늘 것)" % hms(now), flush=True)
                m.step(book, now)
            elif not seen and now > m.open_t + 120:                   # 그림자 매매가 돌지 않으면 장부가 없다: 주문기는 아무것도 내지 않는다
                held = {c: q for c, q in m.s["pos"].items() if q and c in m.codes.values()}
                m.tell("crit" if held else "warn", "nobook", "오늘 가상 장부가 없음(그림자 매매가 돌고 있지 않다) — 주문기는 아무것도 내지 않는다%s" % (" · 모의 계좌에 든 것 %s" % held if held else ""))
            m.poll(now)
        except NotDemo as e:
            m.log("abort", why=str(e))
            print("!! %s" % e, file=sys.stderr)
            sys.exit(3)
        except Exception as e:                                        # 한 걸음의 오류로 죽지 않는다(파는 주문을 놓치지 않게). 같은 오류는 30초에 한 번만 적고 한 번만 알린다
            if now - errs.get(type(e).__name__, -1e9) >= 30:
                errs[type(e).__name__] = now
                m.log("error", what="step", err=errtxt(e))
            m.tell("warn", "step:" + type(e).__name__, "모의 주문기 오류(%s) — 계속 돈다" % errtxt(e, 120))
        time.sleep(0.5)
    out = m.finish(now_sec())
    for line in report(day=day):
        print(line)
    print("끝: %s" % json.dumps(out, ensure_ascii=False), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description="모의 주문기(키움 모의투자 서버 전용)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    sub.add_parser("report").add_argument("--day")
    c = sub.add_parser("check")
    c.add_argument("--code", default="229200")
    c = sub.add_parser("probe")
    c.add_argument("--code", default="229200")
    c.add_argument("--fill", action="store_true")
    sub.add_parser("flatten")
    c = sub.add_parser("run")
    c.add_argument("--acc", default="gen,pen")
    a = p.parse_args(argv)
    if a.cmd == "plan":
        print("\n".join(plan()))
    elif a.cmd == "report":
        print("\n".join(report(day=a.day)))
    else:
        try:
            {"check": cmd_check, "probe": cmd_probe, "flatten": cmd_flatten, "run": cmd_run}[a.cmd](a)
        except NotDemo as e:
            sys.exit("!! %s" % e)
        except Exception as e:                                        # 장 시간 밖의 주문 거절 · 끊김 등: 한 줄로 알리고 끝낸다
            sys.exit("!! 실패 — %s" % errtxt(e))


if __name__ == "__main__":
    main()
