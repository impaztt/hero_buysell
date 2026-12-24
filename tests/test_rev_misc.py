"""점검(팀 8 rev-new): 못박은 기준(sim/rethink.py PIN · daily.sh), 그림자 매매 화면의 알림(web/build.py · web/template.html) — 지금 코드에서 실패한다.

  cd <복제본> && PYTHONPATH=. python3 -m unittest discover -s <이 폴더> -p 'test_rev_misc.py' -v
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from sim import rethink as RT
from web import build as WB

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(RT.__file__)))
PICKED = {"A": {"2026": {"a": 0.58, "g": 99.0, "n": -1}, "2027": {"a": 0.55, "g": 99.0, "n": -1}},
          "B": {"2026": {"a": 0.58, "g": 0.5, "n": -1}, "2027": {"a": 0.55, "g": 0.6, "n": -1}},
          "C": {"2026": {"a": 0.58, "g": 0.5, "n": 0}, "2027": {"a": 0.55, "g": 0.6, "n": 0}}}


def _have_data():
    """sim.rethink가 읽는 받아 둔 자료(오를 가능성 파일 · 일봉 일곱)가 다 있는가. 새로 받은 폴더(collect/data 없음)에는 없다."""
    need = [os.path.join(RT.DATA, "pup_233740.json")] + [os.path.join(RT.RC.LONG, c + ".csv") for c in list(RT.SHOW) + ["KOSDAQ"]]
    return all(os.path.exists(p) for p in need)


NEED_DATA = unittest.skipUnless(_have_data(), "받아 둔 자료 없음(collect/data/pup_233740.json · long/) — ./daily.sh를 한 번 돌린 뒤에 돈다")


def rethink_output(pin):
    """PIN을 넣고 sim.rethink를 돌린 출력과 그때 쓴 rethink.json. 자료 폴더의 rethink.json은 건드리지 않는다(임시 폴더에 쓴다)."""
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(os.path.join(RT.DATA, "pup_233740.json"), tmp)         # sim.rethink가 RT.DATA에서 읽는 것은 이 파일 하나다(일봉은 sim.recal의 길)
        buf = io.StringIO()
        with mock.patch.object(RT, "PIN", pin), mock.patch.object(RT, "DATA", tmp), contextlib.redirect_stdout(buf):
            RT.main()
        with open(os.path.join(tmp, "rethink.json"), encoding="utf-8") as f:
            return buf.getvalue(), json.load(f)


class PinShape(unittest.TestCase):
    """PIN을 잘못 적으면 아무 일도 일어나지 않고 알림도 없다. g를 못박으면 비교용 규칙 A의 뜻이 바뀐다."""

    def test_pinning_g_keeps_rule_a_without_the_gap_leg(self):
        out, changed = RT.pinned(PICKED, {"2027": {"a": 0.58, "g": 0.5}})
        self.assertEqual(out["B"]["2027"], {"a": 0.58, "g": 0.5, "n": -1})
        self.assertEqual(out["A"]["2027"]["g"], 99.0)                      # A = '크게 오른 시작은 쓰지 않음'(g 99). 지금: 0.5가 되어 A가 B와 같아진다

    @NEED_DATA
    def test_a_pin_that_does_nothing_is_reported(self):
        for pin in ({2027: {"a": 0.58}}, {"2027": {"A": 0.58}}, {"2028": {"a": 0.58}}):      # 해를 숫자로 · 칸 이름을 대문자로 · 고르지 않은 해
            text, J = rethink_output(pin)
            applied = J["params"]["B"].get("2027", {}).get("a") == 0.58
            self.assertTrue(applied or "!!" in text, "PIN = %r: 적용되지도 않고 알림도 없다" % (pin,))


class PinLineInDaily(unittest.TestCase):
    """daily.sh는 sim.rethink의 출력을 앞의 몇 줄만 보인다. 못박은 기준 줄(과 '이미 지나간 날이 있는 해' 경고)은 그 뒤에 찍힌다."""

    def shown_by_daily(self, text):
        with open(os.path.join(ROOT, "daily.sh"), encoding="utf-8") as f:
            line = next(l for l in f if "sim.rethink" in l and "|" in l)
        tail = line.split("|", 1)[1].strip()                               # 예: sed -n '1,4p' | cut -c1-200
        return subprocess.run(["bash", "-c", tail], input=text, capture_output=True, text=True).stdout

    @NEED_DATA
    def test_daily_shows_the_pin_line(self):
        text, J = rethink_output({"2027": {"a": 0.58}})
        self.assertEqual(J["params"]["B"]["2027"]["a"], 0.58)              # 못박은 값은 파일에 들어간다
        self.assertIn("pinned", J)
        self.assertIn("못박은 기준", text)                                   # 전체 출력에는 있다
        self.assertIn("못박은 기준", self.shown_by_daily(text))              # 지금: daily.sh가 보이는 앞 4줄에는 없다

    @NEED_DATA
    def test_daily_shows_the_past_year_warning(self):
        text, J = rethink_output({"2026": {"a": 0.55}})               # 이미 지나간 해를 못박음(과거 성적이 바뀐다)
        self.assertIn("!! 이미 지나간 날이 있는 해다", text)
        self.assertIn("!!", self.shown_by_daily(text))                     # 지금: 경고가 날마다의 출력에서 잘린다


class ShadowScreenAlerts(unittest.TestCase):
    """그림자 매매 화면은 알림을 모으기만 하고(sh.js의 alerts) 그리지 않는다. 장부의 알림(book_alert)은 모으지도 않는다."""

    def live_row(self, rows):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "shadow_20261223_live.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            return WB._sh_live(path, "20261223", t)

    def test_book_alerts_reach_the_screen_data(self):
        x = self.live_row([{"kind": "start", "t": None}, {"kind": "market_event", "t": "08:57:28", "type": "connected"},
                           {"kind": "book_alert", "t": "15:39:00", "msg": "KODEX 코스닥150레버리지: 매도 — 체결을 받지 못함. 가진 것은 다음 날 시가에 판다"},
                           {"kind": "book_alert", "t": "13:10:00", "msg": "일반 계좌: 하루 손실 한도 → 모두 팔고 오늘은 더 사지 않음"}])
        self.assertEqual(len(x["alerts"]), 2)                              # 지금: 0

    def test_template_draws_the_alerts_it_is_given(self):
        x = self.live_row([{"kind": "alert", "t": None, "msg": "장부 오류(on_tick — KeyError: 'buy') → 오늘은 장부를 끈다. 그림자 매매는 계속한다."}])
        self.assertEqual(len(x["alerts"]), 1)                              # 자료에는 들어간다
        with open(os.path.join(ROOT, "web", "template.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertTrue(re.search(r"\.alerts\b", html))                    # 지금: 틀에 alerts를 읽는 곳이 없다(화면에는 run_<날>.txt에만 있는 알림이 안 보인다)


if __name__ == "__main__":
    unittest.main()
