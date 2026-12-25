"""팀 9 셋째 바퀴 검증 · legs: 얼린 쪽의 '까닭'을 잠근 기간에 대 본다(8번 선). 규칙을 고르지 않는다. 주문 없음.

  x9b의 까닭: 10시에 이익인 P 날의 남은 하루(10시 → 종가)는 마이너스다. 틀렸다면 G 날에도 같은 규칙이 통해야 한다.
  pg10의 까닭: PG 날은 10시 뒤 되돌린다. 틀렸다면 G만인 날도 되돌려야 한다.
  python3 -m sim.t9.r3_legs_why
"""
from sim.t9 import r3_legs_core as C

LOCK = ("20260102", "20261224")


def rest(code="233740"):
    """잠근 기간 산 날마다 (d, leg, 10시에 이익인가, 10시 → 종가 %(넣은 돈 대비, 비용 없이), w)."""
    H = C.hours(code)
    out = []
    for g in C.bought(code, 1.0, *LOCK):
        v = C.val_at(H, g)
        if not v:
            continue
        out.append((g["d"], g["leg"], v[0] >= g["px"], (g["c"] / v[0] - 1) * 100, g["w"]))
    return out


def ms(xs):
    return "%d일 평균 %+.3f%%(t %+.2f, 오른 날 %d)" % (len(xs), sum(xs) / len(xs) if xs else 0.0, C.tstat(xs), sum(x > 0 for x in xs))


def main():
    R = rest()
    for nm, lo, hi in (("잠근 기간 전체", "20260101", "20261231"), ("상반기", "20260101", "20260630"), ("하반기", "20260701", "20261231")):
        S = [r for r in R if lo <= r[0] <= hi]
        print("[%s] 10시 → 종가(233740, 넣은 돈 대비 %%, 비용 없이)" % nm)
        for leg in ("P", "PG", "G"):
            print("   %-2s 모두            %s" % (leg, ms([r[3] for r in S if r[1] == leg])))
            print("   %-2s 10시에 이익인 날  %s" % (leg, ms([r[3] for r in S if r[1] == leg and r[2]])))
            print("   %-2s 10시에 손실인 날  %s" % (leg, ms([r[3] for r in S if r[1] == leg and not r[2]])))
    print("[같은 규칙을 다른 다리에] 잠근 기간 · 233740 · 계좌 대비")
    for nm, kw in (("x9b 규칙을 G만인 날에(10시에 이익이면)", dict(legs=("G",), k=0.0)), ("x9b 규칙을 PG 날에(10시에 이익이면)", dict(legs=("PG",), k=0.0)),
                   ("pg10 규칙을 G만인 날에(조건 없이 10시)", dict(legs=("G",), k=None)), ("pg10 규칙을 P만인 날에(조건 없이 10시)", dict(legs=("P",), k=None))):
        rows, _ = C.apply(a=LOCK[0], b=LOCK[1], **kw)
        print("   %-36s %s" % (nm, C.brief(rows)))


if __name__ == "__main__":
    main()
