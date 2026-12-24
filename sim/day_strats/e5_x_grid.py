"""e5 탐색: --wf와 같은 계산을 돌려 조합마다 해마다의 성적(복리 %, 들어간 날)을 표로 본다. DAY_EVAL_LOCK를 꼭 붙인다.
  DAY_EVAL_LOCK=20250630 python3 sim/day_strats/e5_x_grid.py sim/day_strats/e5_ridge.py [gen|pen]
"""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import day_eval as DE  # noqa: E402

assert os.environ.get("DAY_EVAL_LOCK"), "DAY_EVAL_LOCK를 붙인다"
path = sys.argv[1]
acct = sys.argv[2] if len(sys.argv) > 2 else "gen"
rows, legs, pick, res = DE.walk_forward(path, acct, procs=3)
years = sorted({r[0][:4] for r in res[0][1]})
print("%-44s " % "조합" + " ".join("%13s" % y for y in years) + " | 2022~ 합")
for prm, rr, lg, cnt in sorted(res, key=lambda z: json.dumps(z[0], sort_keys=True)):
    cells, tot = [], 0.0
    for y in years:
        R = [x for x in rr if x[0][:4] == y]
        s = (math.exp(sum(math.log(1 + x[1] / 100) for x in R)) - 1) * 100
        n = sum(1 for x in R if abs(x[1]) > 1e-9)
        cells.append("%+7.1f(%3d)" % (s, n))
        if y >= "2022":
            tot += sum(math.log(1 + x[1] / 100) for x in R)
    print("%-44s " % json.dumps(prm, sort_keys=True, ensure_ascii=False)[:44] + " ".join("%13s" % c for c in cells) + " | %+.1f" % ((math.exp(tot) - 1) * 100))
print("wf 고른 값:", json.dumps(pick, ensure_ascii=False))
S = DE.summary(rows, legs)
print("wf:", DE.fmt(S))
