"""k2 여러 설정을 시험대로 한꺼번에 돌린다(순수 파이썬, 프로세스 4개).
  SAPAL_MIN_LOCK=20260630 python3 sim/sapal_strats/k2_run.py <전략.py> '<설정 목록 json>' [--split 20260331]
설정마다 종목별로 전체(12 ~ 06) · 앞(~split) · 뒤(split 뒤) 성적을 한 줄씩. 결과는 collect/data/sapal_team3/k2/runs.jsonl에도 붙인다.
"""
import json
import os
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from sim import sapal_min as SM  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "collect", "data", "sapal_team3", "k2")


def one(args):
    path, prm, split = args
    assert os.environ.get("SAPAL_MIN_LOCK"), "잠금 없이 돌리지 않는다"
    m = SM.load_strategy(path)
    P = dict(getattr(m, "PARAMS", {}), **prm)
    res = SM.evaluate(lambda: m.make(P), None, "20251201", os.environ["SAPAL_MIN_LOCK"])
    out = {}
    for c, rows in res.items():
        a = [r for r in rows if r[0] <= split]
        b = [r for r in rows if r[0] > split]
        out[c] = {"all": SM.profile(rows), "fit": SM.profile(a), "new": SM.profile(b)}
    return prm, out


def fmt(p):
    return "합%+6.2f 하루%+.3f 최악%+.2f 마%3d 안%3d +.3↑%3d 매%4d 이%4.0f%% 묶%+.3f" % (
        p["sum"], p["mean"], p["worst"], p["neg"], p["zero"], p["ge0.3"], p["trades"], p["win"], p["per_lot"])


def main():
    path, cfgs = sys.argv[1], json.loads(sys.argv[2])
    split = "20260331"
    if "--split" in sys.argv:
        split = sys.argv[sys.argv.index("--split") + 1]
    with Pool(4) as pool:
        res = pool.map(one, [(path, c, split) for c in cfgs])
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "runs.jsonl"), "a", encoding="utf-8") as f:
        for prm, out in res:
            f.write(json.dumps({"strategy": os.path.basename(path), "params": prm, "split": split, "res": out}, ensure_ascii=False) + "\n")
    for prm, out in res:
        print(json.dumps(prm, ensure_ascii=False))
        for c, o in out.items():
            print("   %s 전체 %s | 앞 묶%+.3f 합%+.2f 매%d | 뒤 묶%+.3f 합%+.2f 매%d" % (
                c, fmt(o["all"]), o["fit"]["per_lot"], o["fit"]["sum"], o["fit"]["trades"], o["new"]["per_lot"], o["new"]["sum"], o["new"]["trades"]))


if __name__ == "__main__":
    main()
