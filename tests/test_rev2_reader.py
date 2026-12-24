"""장중에 죽어 다시 뜬 날의 기록을 읽는 쪽(팀 8 실행 검토: '다시 뜬 날은 화면에 반만 보인다').
  그림자 매매 화면 자료(web.build._sh_live · build_shadow)와 9시 전 오차 도구(sim.preopen_err.shadow_log)가 그날의 기록을 모두 이어 읽는다."""
import json
import os
import re
import tempfile
import unittest

from sim import preopen_err as PE
from web import build as WB

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAY = "20261224"
GO = {"kind": "decision", "t": "09:00:09", "go": True, "reason": "오를 가능성 0.61 ≥ 0.58", "pup2": 0.61, "gz": 0.2, "a": 0.58, "g": 0.5, "latency_s": 4, "source": "fast"}
REDO = dict(GO, t="11:00:31", reason="오를 가능성 0.61 ≥ 0.58(시가 칸으로 다시)", latency_s=7231)
FAIL = {"kind": "decision", "t": "09:02:05", "go": False, "failed": True, "reason": "판정 못 함 → 쉰다(지수 시가를 받지 못함)", "source": "fast"}
NONE = {"kind": "decision", "t": "10:59:58", "go": False, "reason": "시가를 받지 못해 판정 못 함 → 쉰다"}


def op(code, t, px, src=None):
    return {"kind": "open", "t": t, "code": code, "price": px, "source": src}


def buy(code, t, qty, px):
    return {"kind": "virtual_order", "t": t, "code": code, "side": "매수", "qty": qty, "price_assumed": px, "allowed": True, "blocked_by": []}


FIRST = [{"kind": "start", "t": None}, {"kind": "market_event", "t": "08:36:02", "type": "connected"}, op("233740", "09:00:05", 4505), op("229200", "09:00:05", 11905),
         {"kind": "index_open", "t": "09:00:06", "name": "kq", "open": 760.1}, GO, buy("233740", "09:01:00", 872, 4510), buy("229200", "09:01:00", 243, 11910)]
SECOND = [{"kind": "start", "t": None}, {"kind": "alert", "t": "11:00:22", "msg": "오늘 2번째로 뜬 프로세스 — 앞의 기록(shadow_20261224_live.jsonl)에 이어 받는다"},
          {"kind": "market_event", "t": "11:00:25", "type": "connected"}, {"kind": "late_start", "t": "11:00:26"}, op("233740", "11:00:26", 4505, "day_open"),
          op("229200", "11:00:26", 11905, "day_open"), {"kind": "index_open", "t": "11:00:27", "name": "kq", "open": 760.1}, REDO]
END = {"kind": "end", "t": "15:40:00", "decision": {k: v for k, v in REDO.items() if k not in ("kind", "t")}, "t_decision": "11:00:31",
       "rows": [{"code": "233740", "name": "KODEX 코스닥150레버리지", "go": True, "blocked": ["늦게 붙음"], "qty": 0, "day_ret": 0.5},
                {"code": "229200", "name": "KODEX 코스닥150", "go": True, "blocked": ["늦게 붙음"], "qty": 0, "day_ret": 0.2}]}


class Dir(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.sh = self.t.name

    def w(self, name, rows, torn=None):
        p = os.path.join(self.sh, name)
        with open(p, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            if torn:
                f.write(torn)                                                  # 죽으면서 쓰다 만 마지막 줄
        return p

    def day(self, first, second=None, torn=None):
        ps = [self.w("shadow_%s_live.jsonl" % DAY, first, torn)]
        if second is not None:
            ps.append(self.w("shadow_%s_live_110022.jsonl" % DAY, second))
        return WB._sh_live(ps, DAY, self.sh)


class RestartedDay(Dir):
    def test_one_log_reads_as_before(self):
        x = self.day(FIRST + [dict(END, decision={k: v for k, v in GO.items() if k not in ("kind", "t")}, t_decision="09:00:09")])
        self.assertEqual((x["done"], x["dec"]["t"], x["dec"]["go"], len(x["orders"])), (True, "09:00:09", True, 2))
        self.assertNotIn("restarts", x)
        self.assertNotIn("partial", x)
        self.assertEqual(WB._sh_live(os.path.join(self.sh, "shadow_%s_live.jsonl" % DAY), DAY, self.sh), x)     # 경로 하나를 글자로 줘도 같다

    def test_the_first_process_is_not_forgotten(self):
        x = self.day(FIRST, SECOND + [END], torn='{"seq": 99, "t": "11:00:1')
        self.assertEqual(x["opens"]["233740"], {"t": "09:00:05", "price": 4505, "src": None})    # 시가는 9시에 받은 것
        self.assertIsNone(x["late"])                                                             # 시가를 놓친 날이 아니다
        self.assertEqual((x["dec"]["t"], x["dec"]["latency_s"]), ("09:00:09", 4))                # 그날 따른 판정
        self.assertEqual([o["t"] for o in x["orders"]], ["09:01:00", "09:01:00"])                # 앞의 프로세스가 한 가상 매수
        self.assertEqual(x["restarts"], ["11:00:22"])
        self.assertTrue(x["done"])
        self.assertTrue(x["partial"])                                                            # 산 것을 마지막 프로세스는 모른다
        self.assertEqual(x["conn"], "08:36:02")
        self.assertEqual(x["last"], "15:40:00")
        self.assertIn("2번째로 뜬 프로세스", x["alerts"][0]["msg"])

    def test_still_running_after_a_restart(self):
        x = self.day(FIRST, SECOND)
        self.assertFalse(x["done"])                                                              # 앞의 기록에 끝 줄이 없다고 '기록 중'에 머무는 것이 아니라, 마지막 기록을 본다
        self.assertTrue(x["partial"])
        self.assertEqual(x["dec"]["t"], "09:00:09")

    def test_a_first_process_that_died_before_the_open(self):
        x = self.day(FIRST[:2], SECOND + [END])
        self.assertEqual(x["late"], "11:00:26")                                                  # 이날은 정말 시가를 놓쳤다
        self.assertEqual(x["opens"]["233740"]["src"], "day_open")
        self.assertEqual(x["dec"]["t"], "11:00:31")
        self.assertNotIn("partial", x)                                                           # 앞에서 산 것이 없다

    def test_could_not_decide_is_replaced_by_a_later_real_decision(self):
        for first in (FAIL, NONE):
            x = self.day(FIRST[:5] + [first], SECOND + [END])
            self.assertEqual((x["dec"]["t"], x["dec"]["go"]), ("11:00:31", True), first["reason"])
        x = self.day(FIRST[:5] + [FAIL, GO])                                                     # 같은 기록 안에서는 전처럼 뒤의 것
        self.assertEqual(x["dec"]["t"], "09:00:09")

    def test_bought_again_by_the_last_process_is_still_partial(self):
        """앞의 프로세스가 사고 죽은 뒤 다시 뜬 프로세스가 또 사서 판 날: 마지막 요약의 산 값 · 손익은 늦게 또 산 것의 값이다 → 온전한 날로 세지 않는다(검토 3 B2)."""
        end = dict(END, rows=[dict(END["rows"][0], blocked=None, qty=872, buy=4515, sell=4530, sell_t="15:30:00", shadow_ret=0.3, sim_ret=0.4),
                              dict(END["rows"][1], blocked=None, qty=243, buy=11915, sell=11950, sell_t="15:30:00", shadow_ret=0.2, sim_ret=0.3)])
        x = self.day(FIRST, SECOND + [buy("233740", "11:00:40", 872, 4515), buy("229200", "11:00:40", 243, 11915), end])
        self.assertTrue(x["partial"])
        self.assertEqual(len(x["orders"]), 4)                                                    # 두 프로세스의 가상 매수가 다 보인다
        html = open(os.path.join(os.path.dirname(WB.__file__), "template.html"), encoding="utf-8").read()
        self.assertIn("dn.filter(L => !L.partial).flatMap", html)                                # 통과 기준(사는 값 · 손익 차이)에는 그런 날을 넣지 않는다

    def test_build_groups_the_logs_of_a_day(self):
        self.w("shadow_%s_live.jsonl" % DAY, FIRST)
        self.w("shadow_%s_live_110022.jsonl" % DAY, SECOND + [END])
        self.w("shadow_%s_live_x.jsonl" % DAY, [GO])                                             # 이름이 다른 것은 읽지 않는다
        self.w("shadow_%s_reconcile.jsonl" % DAY, [{"kind": "end", "t": None, "decision": {"go": True, "reason": "맞대기"}, "rows": []}])
        self.w("shadow_20261223_live.jsonl", [FIRST[0], dict(END, rows=[])])
        data = os.path.join(self.sh, "data")
        os.makedirs(os.path.join(data, "out"))
        shdir = os.path.join(data, "shadow")
        os.makedirs(shdir)
        for f in os.listdir(self.sh):
            if f.startswith("shadow_"):
                os.rename(os.path.join(self.sh, f), os.path.join(shdir, f))
        n_live, n_rep = WB.build_shadow(os.path.join(data, "out"), data)
        self.assertEqual((n_live, n_rep), (2, 0))
        with open(os.path.join(data, "out", "sh.js"), encoding="utf-8") as f:
            sh = json.loads(f.read()[len("window.SHADOW="):-1])
        d = {x["day"]: x for x in sh["live"]}
        self.assertEqual(d[DAY]["restarts"], ["11:00:22"])
        self.assertEqual(d[DAY]["dec"]["t"], "09:00:09")
        self.assertEqual(d[DAY]["dec2"]["reason"], "맞대기")
        self.assertNotIn("restarts", d["20261223"])

    def test_live_log_names(self):
        self.assertTrue(WB._sh_is_live("_live"))
        self.assertTrue(WB._sh_is_live("_live_110022"))
        for tag in ("_live_x", "_live_11002", "_live_1100221", "_replay", "_reconcile", "_replay_fast", "_live_11:00:"):
            self.assertFalse(WB._sh_is_live(tag), tag)

    def test_template_shows_restarts(self):
        with open(os.path.join(ROOT, "web", "template.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertTrue(re.search(r"L\.restarts\b", html))
        self.assertTrue(re.search(r"L\.partial\b", html))


class PreopenReadsEveryLog(Dir):
    def test_first_real_decision_wins(self):
        self.w("shadow_%s_live.jsonl" % DAY, FIRST, torn='{"seq": 9')
        self.w("shadow_%s_live_110022.jsonl" % DAY, SECOND + [END])
        self.w("shadow_%s_reconcile.jsonl" % DAY, [dict(GO, t="00:00:00")])
        self.w("shadow_%s_replay.jsonl" % DAY, [dict(GO, t="00:00:01")])
        self.assertEqual([os.path.basename(p) for p in PE.shadow_logs(DAY, self.sh)], ["shadow_%s_live.jsonl" % DAY, "shadow_%s_live_110022.jsonl" % DAY])
        self.assertEqual(PE.shadow_log(DAY, self.sh)["decision"]["t"], "09:00:09")

    def test_decision_only_in_the_later_log(self):
        self.w("shadow_%s_live.jsonl" % DAY, FIRST[:2] + [{"kind": "early_decision", "t": "08:59:50", "error": "TimeoutError: x"}])
        self.w("shadow_%s_live_110022.jsonl" % DAY, SECOND + [{"kind": "early_decision", "t": "11:00:29", "go": True, "pup2": 0.6, "at": "11:00:29"}])
        L = PE.shadow_log(DAY, self.sh)
        self.assertEqual(L["decision"]["t"], "11:00:31")                                         # 전에는 첫 기록만 읽어 이날의 판정이 없었다
        self.assertEqual(L["early_decision"]["t"], "11:00:29")                                   # 오류 줄은 진짜 줄로 바뀐다

    def test_could_not_decide_then_real(self):
        self.w("shadow_%s_live.jsonl" % DAY, FIRST[:5] + [FAIL])
        self.w("shadow_%s_live_110022.jsonl" % DAY, SECOND)
        self.assertEqual(PE.shadow_log(DAY, self.sh)["decision"]["t"], "11:00:31")
        self.assertEqual(PE.shadow_log("20261223", self.sh), {})
        self.assertEqual(PE.shadow_logs(DAY, os.path.join(self.sh, "none")), [])


if __name__ == "__main__":
    unittest.main()
