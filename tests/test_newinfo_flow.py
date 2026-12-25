"""투자자별 순매수 수집(collect/newinfo.py flow): 마지막 며칠은 늘 다시 받는다(장 끝 직후의 값은 잠정값). 인터넷 없이, 받아 둔 자료 없이 돈다."""
import csv
import importlib.util
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    spec = importlib.util.spec_from_file_location("newinfo_under_test", os.path.join(ROOT, "collect", "newinfo.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Flow(unittest.TestCase):
    def setUp(self):
        self.N = load()
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        os.makedirs(os.path.join(d, "long"))
        os.makedirs(os.path.join(d, "newinfo", "flow"))
        self.days = ["202612%02d" % k for k in (14, 15, 16, 17, 18, 21, 22, 23, 24)]
        with open(os.path.join(d, "long", "KOSDAQ.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "o", "h", "l", "c"])
            w.writerows([x, 1, 1, 1, 1] for x in self.days)
        self.N.DATA, self.N.OUT = d, os.path.join(d, "newinfo")
        self.asked = []

        def get(url, tries=4):                                    # 서버 대신: 굳은 값은 날짜의 끝 두 자리 × 100
            day = url.split("bizdate=")[1]
            self.asked.append(day)
            v = str(int(day[-2:]) * 100)
            return json.dumps({"bizdate": day, "personalValue": v, "foreignValue": "-" + v, "institutionalValue": "0"})
        self.N.get = get
        self.N.run = lambda f, items, n: [f(x) for x in items]

    def tearDown(self):
        self.tmp.cleanup()

    def write_old(self, days, val=7):
        with open(os.path.join(self.N.OUT, "flow", "KOSDAQ.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "person", "foreign", "inst"])
            w.writerows([x, val, val, val] for x in days)

    def read(self):
        return {r[0]: r[1:] for r in list(csv.reader(open(os.path.join(self.N.OUT, "flow", "KOSDAQ.csv"), encoding="utf-8")))[1:]}

    def test_last_days_are_fetched_again(self):
        self.write_old(self.days)                                 # 모든 날이 이미 있다(값 7 = 잠정값)
        self.N.REFRESH = 5
        self.N.flow("KOSDAQ", "20261201")
        self.assertEqual(sorted(self.asked), self.days[-5:])      # 마지막 5일만 다시 묻는다
        got = self.read()
        self.assertEqual(got["20261223"], ["2300", "-2300", "0"])   # 굳은 값으로 바뀜
        self.assertEqual(got["20261217"], ["7", "7", "7"])        # 그 앞은 그대로

    def test_missing_days_and_refresh_off(self):
        self.write_old(self.days[:6])                             # 뒤 사흘이 없다
        self.N.REFRESH = 0
        self.N.flow("KOSDAQ", "20261201")
        self.assertEqual(sorted(self.asked), self.days[6:])       # 없는 날만
        self.assertEqual(self.read()["20261221"], ["7", "7", "7"])

    def test_failed_fetch_keeps_old_value(self):
        self.write_old(self.days)
        self.N.REFRESH = 5
        self.N.get = lambda url, tries=4: json.dumps({"bizdate": "00000000"})   # 서버가 다른 날을 돌려줌 → 버린다
        self.N.flow("KOSDAQ", "20261201")
        self.assertEqual(self.read()["20261224"], ["7", "7", "7"])


if __name__ == "__main__":
    unittest.main()
