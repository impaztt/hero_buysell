"""팀 9 둘째 바퀴 · pensionops · H7의 얼린 운용 규칙: 10시 전에 살 수 없는 사람은 낮 층을 버리고 밤 B + CD만 한다. 주문 없음.

  얼린 값: base = 지금 추천(229200 낮 0.7 × vw + 밤 B 0.5 × vw + CD 30%)에서 낮 층을 '10:00의 실제 값 + 한 칸'에 산 것(1시간봉, 일봉 시가에 맞춤)
           cand = 낮 층 없이 밤 B 0.5 × vw + CD 30%(노는 70%는 현금 그대로)                                         ← FROZEN
  python3 -m sim.t9.r2_pensionops_nightonly --from 20231221 --to 20250630 --csv 파일     # run(a, b) → [(날, base, cand)] 계좌 대비 %
  python3 -m sim.t9.r2_pensionops_nightonly --cdall …                                    # 참고: cand의 노는 돈을 모두 CD로(판 돈을 그날 바로 쓸 수 있다는 가정)

1시간봉은 2023-12-21부터 있다. 그 앞은 돌릴 수 없다. 10:00 값이 없는 산 날은 9시 1분 모델 값으로 남는다(그런 날 수를 같이 찍는다).
탐색자는 2025-06-30까지만 돈다(일봉 잠금). 검증자는 T9_ROLE=verify로 2025-07-01 ~ 를 한 번 돌린다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from sim.t9 import r2_pensionops_lib as P  # noqa: E402
from sim.t9 import r2_pensionops_late as LT  # noqa: E402

FROZEN = {"T": "1000", "cand": dict(day=0.0, nf=0.5, keep=0.3, rest=False)}


def px10(a, b):
    G = LT.buy_days(P.CODE, a, b)
    HP = LT.hpaths(P.CODE, G)
    px = {}
    for g in G:
        B = HP.get(g["d"])
        if not B or len(B) < 5:
            continue
        v = {x[0]: x[4] for x in B}
        if FROZEN["T"] in v:
            px[g["d"]] = min(g["h"], max(g["l"], v[FROZEN["T"]])) + g["tk"]
    return px, len(G)


def run(a="20231221", b="99999999", cdall=False):
    a = max(a, "20231221")
    b = P.clamp(b, P.LOCK_DAY)
    px, ng = px10(a, b)
    base = P.compose(a, b, late_px=px)
    cand = P.compose(a, b, **dict(FROZEN["cand"], rest=True) if cdall else FROZEN["cand"])
    run.note = "산 날 %d 가운데 10:00 값이 있는 날 %d" % (ng, len(px))
    return [(d, base[d], cand[d]) for d in sorted(base)]


def main():
    cdall = "--cdall" in sys.argv
    if cdall:
        sys.argv.remove("--cdall")
    rows = P.cli(lambda a, b: run(a, b, cdall), "20231221", P.LOCK_DAY)
    if rows:
        B, C = {r[0]: r[1] for r in rows}, {r[0]: r[2] for r in rows}
        sb, sc = P.stats(B), P.stats(C)
        print("%s · 복리 합: 기준(10시에 사는 지금 추천) %+.1f%%(폭 %.1f, 최악일 %.2f) → 후보(밤 B + CD%s) %+.1f%%(폭 %.1f, 최악일 %.2f)" % (
            run.note, sb["합"], sb["폭"], sb["최악일"], " 전부" if cdall else " 30%", sc["합"], sc["폭"], sc["최악일"]))


if __name__ == "__main__":
    main()
