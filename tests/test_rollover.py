"""해 넘김 · 휴장일 · 늦게 여는 날(2026-12-23 팀 8 예행연습에서 나온 고침). 가짜 연결로만 본다(키움에 붙지 않음, 주문 없음)."""
import json
import os
import tempfile
import unittest
from unittest import mock

from live import book as BOOK
from live import shadow as SH
from sim import preopen_err as PE
from test_shadow_live import Day, S, _Dec          # 가짜 시계 · 판정 서버 흉내(시험 폴더 안의 도우미)

DAILY = {"202612%02d" % i: (4700.0, 4800.0, 4600.0, 4700.0) for i in range(21, 31)}


def pre(c, hhmmss, px):
    """장 전 시간외 종가 체결(290 = 1). 시가 칸은 비어 있다"""
    return SH.Tick(c, S(hhmmss), px, 10, None, None, "1", None)


def reg(c, hhmmss, px, op):
    return SH.Tick(c, S(hhmmss), px, 10, px + 5, px, "2", op)


class LateOpen(unittest.TestCase):
    def test_preopen_trade_does_not_cancel_the_late_open(self):
        """새해 첫 장(10시 개장)에는 장 전 시간외가 09:30 ~ 09:40에 온다. 그 체결을 첫 체결로 잡으면 10시 시가를 '늦게 붙음'으로 처리해 사지 못한다"""
        with mock.patch.object(SH, "daily_of", lambda c: dict(DAILY)):
            d = Day(_Dec(), day="20270104")
        self.addCleanup(d.close)
        d.at("093105", pre("122630", "093105", 56000.0), pre("233740", "093110", 4700.0))
        self.assertEqual((d.d.off, d.d.first_t, d.d.n), (3600, None, 0))
        d.at("100003", reg("233740", "100003", 4750.0, 4750.0), reg("122630", "100003", 56500.0, 56500.0))
        self.assertEqual((d.d.off, d.d.first_t), (3600, S("100003")))
        self.assertEqual(d.d.opens["233740"][1], 4750.0)
        self.assertFalse(d.log.kinds("late_start"))

    def test_regular_trade_before_ten_still_cancels_a_wrong_late_flag(self):
        """늦게 여는 날이라고 잘못 본 날(보통 날)은 9시의 장중 체결(290 = 2)에서 스스로 고친다 — 이 길은 그대로여야 한다"""
        with mock.patch.object(SH, "daily_of", lambda c: dict(DAILY)):
            d = Day(_Dec(), day="20270104")
        self.addCleanup(d.close)
        d.at("090005", reg("233740", "090005", 4750.0, 4750.0))
        self.assertEqual((d.d.off, d.d.first_t), (0, S("090005")))


class StaleDaily(unittest.TestCase):
    def test_shift_and_daily_come_from_the_deciders_fresh_rows(self):
        """새해 둘째 거래일에 전날 daily.sh를 안 돌렸어도(로컬 일봉은 12-30까지) 판정 쪽이 받은 01-04 줄로 본다: 늦게 여는 날이 아니다"""
        dec = _Dec()
        dec.D = {"233740": dict(DAILY, **{"20270104": (4700.0, 4800.0, 4600.0, 4750.0)}), "122630": dict(DAILY)}
        with mock.patch.object(SH, "daily_of", lambda c: dict(DAILY)):
            d = Day(dec, day="20270105")
        self.addCleanup(d.close)
        self.assertEqual(d.d.shift, (0, 0))
        self.assertEqual(max(d.d.D["233740"]), "20270104")

    def test_without_fresh_rows_nothing_changes(self):
        with mock.patch.object(SH, "daily_of", lambda c: dict(DAILY)):
            d = Day(_Dec(), day="20270105")
        self.addCleanup(d.close)
        self.assertEqual(d.d.shift, (3600, 0))


class BookRoll(unittest.TestCase):
    def _carry(self, prev_close):
        """12-30 종가(4,700원)에 밤 몫 100주를 산 장부를 01-04로 넘긴다 → (그 몫의 값, 그날의 시작 돈)"""
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "book.json")
            b = BOOK.Book(p, "20261230", 10_000_000, prev_close=lambda c: None)
            a = b.s["acc"]["gen"]
            a["legs"]["night"] = {"qty": 100, "buy": 4700.0, "day": "20261230", "mark": 4700.0}
            a["cash"] -= 470_000
            b.save()
            b2 = BOOK.Book(p, "20270104", 10_000_000, prev_close=prev_close)
            a2 = b2.s["acc"]["gen"]
            return a2["legs"]["night"]["mark"], a2["eq0"]

    def test_stale_prev_close_does_not_remark_a_newer_leg(self):
        """일봉이 그 몫을 산 날보다 옛것(전날 daily.sh를 안 돌림)이면 쓰지 않는다. 쓰면 그날의 시작 돈 · 하루 손실 한도의 기준이 어긋난다"""
        self.assertEqual(self._carry(lambda c: (4470.0, "20261222")), (4700.0, 10_000_000.0))

    def test_fresh_prev_close_is_used(self):
        self.assertEqual(self._carry(lambda c: (4650.0, "20261230")), (4650.0, 9_995_000.0))

    def test_plain_number_still_works(self):
        self.assertEqual(self._carry(lambda c: 4650.0)[0], 4650.0)


def _real(ty, item, values):
    return json.dumps({"trnm": "REAL", "data": [{"type": ty, "item": item, "values": values}]})


class PreopenErr(unittest.TestCase):
    def _measure(self, lines):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "live_record_20270104.jsonl"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            with mock.patch.object(PE, "SH", tmp), mock.patch.object(SH, "daily_of", lambda c: dict(DAILY)):      # 받아 둔 일봉에 기대지 않는다(새로 받은 폴더에는 없다. 그 앞 거래일을 몰라 9시로 본다)
                return PE.measure("20270104")

    def test_preopen_trades_are_not_the_open(self):
        """장 시작 알림(0s)이 없어도 장 전 시간외(290 = 1)를 시가로 잡지 않는다"""
        r = self._measure([
            _real("0B", "122630", {"20": "093105", "10": "+56000", "11": "0", "15": "10", "27": "0", "28": "0", "290": "1"}),
            _real("0B", "122630", {"20": "100003", "10": "+56500", "11": "+500", "15": "10", "27": "+56505", "28": "+56500", "16": "+56500", "290": "2"}),
        ])
        self.assertEqual(r["sched"], "10:00:00")
        self.assertEqual(r["codes"]["122630"]["open"], 56500.0)

    def test_day_with_no_data_is_not_a_row(self):
        """휴장일에 자동 실행되어 등록 응답만 남은 기록은 날로 세지 않는다"""
        self.assertIsNone(self._measure([json.dumps({"trnm": "REG", "return_code": 0, "return_msg": ""})] * 5))


if __name__ == "__main__":
    unittest.main()
