import base64
import unittest

from sim import sapal as SP
from sim import signal_sim as SS


def unpack(e):
    """웹페이지의 spUnpack과 같은 방식으로 되돌린다(시험용)."""
    d, tk, s0, l0, n, b64 = e
    r = base64.b64decode(b64)
    secs, lv, j = [s0], [l0], 0
    for _ in range(n - 1):
        ds = r[j]
        j += 1
        if ds == 255:
            ds = int.from_bytes(r[j:j + 2], "little", signed=True)
            dl = int.from_bytes(r[j + 2:j + 4], "little", signed=True)
            j += 4
        else:
            dl = r[j] - 256 if r[j] > 127 else r[j]
            j += 1
        secs.append(secs[-1] + ds)
        lv.append(lv[-1] + dl)
    return secs, lv


class Sapal(unittest.TestCase):
    def test_pack_round_trip_with_big_jumps(self):
        rows = [(90000, 1000, 1), (90001, 1003, 1), (90001, 990, 1), (90500, 860, 1), (91000, 1200, 1), (91000, 1199, 1)]   # 5분 쉬고, 140칸 · 340칸 건너뜀
        day = SS.prepare(rows, 1)
        e = SP.pack([("20261218", 1, day)])[0]
        self.assertEqual(unpack(e), (day[0], day[1]))

    def test_kr_tick_size(self):
        self.assertEqual((SP.kr_tick(110), SP.kr_tick(1999), SP.kr_tick(2000), SP.kr_tick(53695)), (1, 1, 5, 5))

    def test_pct_params_become_ticks_of_the_first_price(self):
        rows = [(93000 + k, 5000 + (k % 7) * 3, 1) for k in range(300)]          # 50달러 언저리(센트)
        day = SS.prepare(rows, 1)
        out = SP.run_days([("20261218", 0.01, day)], 0.1, 0.2, 10, 0, "touch", 0.0007, pct=True)
        base = SP.run_days([("20261218", 0.01, day)], 5, 10, 10, 0, "touch", 0.0007)         # 50.00달러의 0.1% = 5센트, 0.2% = 10센트
        self.assertAlmostEqual(out[0][1], base[0][1])


if __name__ == "__main__":
    unittest.main()
