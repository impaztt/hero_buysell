import unittest

from sim import recal as RC


class Pick(unittest.TestCase):
    """해마다의 기준은 그 앞의 해들만 보고 고른다(그해의 값은 보지 않는다)."""

    def make(self):
        days, pup, R = [], {}, {"A": {}}
        for y in ("2019", "2020", "2021", "2022"):
            for k in range(10):
                d = "%s01%02d" % (y, k + 1)
                days.append(d)
                pup[d] = 0.40 + k * 0.025                                   # 0.40 ~ 0.625
                # 2019 · 2020에는 확률 0.55 이상인 날만 오르고, 2021에는 0.45 ~ 0.55인 날만 오른다
                hi, mid = pup[d] >= 0.55, 0.45 <= pup[d] < 0.55
                R["A"][d] = (1.0 if hi else -1.0) if y in ("2019", "2020") else (1.0 if mid else -1.0) if y == "2021" else 0.0
        return days, pup, R

    def test_uses_only_previous_years(self):
        days, pup, R = self.make()
        th = RC.pick(days, pup, R, ["A"], grid=(0.45, 0.50, 0.55, 0.60))
        self.assertNotIn("2019", th)                                         # 앞의 해가 2년 안 되면 고르지 않는다
        self.assertNotIn("2020", th)
        self.assertEqual(th["2021"], 0.55)                                   # 2019 · 2020만 보고 고름(2021의 모양은 모름)
        self.assertEqual(th["2022"], 0.55)                                   # 2019 ~ 2021의 합: 0.55가 여전히 크다
        self.assertIn("2023", th)                                            # 자료 다음 해의 기준도 만든다(올해 쓸 값)

    def test_tie_prefers_lower_threshold(self):
        days, pup, R = self.make()
        flat = {"A": {d: 0.0 for d in days}}
        th = RC.pick(days, pup, flat, ["A"], grid=(0.45, 0.50, 0.55))
        self.assertEqual(th["2021"], 0.45)


if __name__ == "__main__":
    unittest.main()
