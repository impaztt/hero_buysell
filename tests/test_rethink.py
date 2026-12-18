import unittest

from sim import rethink as RT


class Rethink(unittest.TestCase):
    def test_go_b_buys_on_either_check(self):
        prm = {"a": 0.58, "g": 0.5}
        self.assertTrue(RT.go_b({"pup2": 0.60, "gap": 0.0, "vol5": 4.0}, prm))       # 오를 가능성만 통과
        self.assertTrue(RT.go_b({"pup2": 0.40, "gap": 2.4, "vol5": 4.0}, prm))       # 간격 2.4% ÷ 하루 폭 4% = 0.6배 ≥ 0.5배
        self.assertFalse(RT.go_b({"pup2": 0.40, "gap": 1.6, "vol5": 4.0}, prm))      # 둘 다 못 미침
        self.assertFalse(RT.go_b({"pup2": 0.90, "gap": 9.0, "vol5": 4.0}, None))     # 그해 기준이 없으면 사지 않는다

    def test_vol_weights_use_two_years_before(self):
        days, daily = [], {}
        for y, rng in (("2022", 2.0), ("2023", 2.0), ("2024", 4.0)):
            for m in range(1, 13):
                for dd in (3, 10, 17, 24):
                    d = "%s%02d%02d" % (y, m, dd)
                    daily[d] = (100.0, 100 + rng / 2, 100 - rng / 2, 100.0, 1)
                    days.append(d)
        w = dict(zip(days, RT.vol_weights(days, daily)))
        self.assertEqual(w["20220601"] if "20220601" in w else w["20220603"], 1.0)       # 앞 2년 자료가 없으면 1
        self.assertAlmostEqual(w["20240603"], 0.5)                                       # 하루 폭 4%가 앞 2년 가운데 값 2%의 두 배 → 절반
        self.assertEqual(w["20230603"], 1.0)                                             # 2023년은 앞의 2022년(48일, 60일 미만)뿐이라 1


if __name__ == "__main__":
    unittest.main()
