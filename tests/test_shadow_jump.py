"""그림자 매매의 값 튐 처리(2026-12-22 고침): 한 건만 튀면 버리고, 새 값이 이어지면 받아들여 손실 한도 검사가 계속 돈다."""
import unittest

from live import shadow as SH


class _Log:
    def __init__(self):
        self.rows = []

    def w(self, t, kind, **k):
        self.rows.append((t, kind, k))


class _Dec:
    latency, mode, ready = 2, "stored", {}

    def decide(self, day, opens, idx=None):
        return {"day": day, "go": True, "reason": "시험", "source": "test"}


def day(prices, start=SH.sec("090000")):
    log = _Log()
    g = SH.Guard({})
    d = SH.ShadowDay("20261215", [("233740", 1.0)], [], _Dec(), g, log)
    for c in SH.DECIDE:
        if c != "233740":
            d.feed(SH.Tick(c, start, 50000.0, 1, 50010.0, 49990.0))
    for i, p in enumerate(prices):
        d.feed(SH.Tick("233740", start + i, p, 1, p + 5, p))
    return d, log


class Jump(unittest.TestCase):
    def test_single_spike_is_dropped(self):
        d, log = day([5000.0] * 20 + [5500.0] + [5000.0] * 20)
        self.assertEqual(d.lastp["233740"], 5000.0)
        self.assertFalse([r for r in log.rows if r[1] == "level_shift"])
        self.assertTrue(d.g.halted)

    def test_level_shift_is_accepted_and_limit_checked(self):
        d, log = day([5000.0] * 20 + [4300.0] * 20)
        self.assertEqual(d.lastp["233740"], 4300.0)
        self.assertEqual(len([r for r in log.rows if r[1] == "level_shift"]), 1)
        self.assertLessEqual(d.pos["233740"]["low"], 4300.0)
        self.assertTrue([r for r in log.rows if r[1] == "emergency_limit"], "산 값보다 12%% 넘게 빠졌으면 비상 한도가 기록돼야 한다")
        self.assertTrue(d.g.halted, "새 매수 금지는 그대로")


if __name__ == "__main__":
    unittest.main()
