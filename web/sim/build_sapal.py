#!/usr/bin/env python3
"""수익 시뮬레이터의 사팔사팔 자료(§4-52 · §4-62). 1분봉 시험대(sim/sapal_min.py)로 레버리지 셋을 날마다 돌린다.

  python3 -m web.sim.build_sapal        → collect/data/simpage/series_sapal.json (약 10초, 저장소에 없음)
  python3 -m web.sim.build_sapal --table  하루 멈춤을 얹었을 때의 표만 찍는다(파일을 쓰지 않음)

종목마다: 최종 후보(k_final) 묶음 1 · 5 · 10 · 20%, 처음 규칙(m_base), 하루 멈춤 여섯(x_daystop), 사는 날에만 둘(§4-63: 날 고르기 규칙이 '산다'인 날만 남기고 쉬는 날은 0).
web/sim/build.py는 이 파일이 있으면 series2.json의 사팔사팔 대신 이것을 쓴다(없으면 전의 것, 2026-12-21까지).
"""
import json
import os
import sys
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import sapal_min as B  # noqa: E402

SP = os.path.join(ROOT, "collect", "data", "simpage")
STR = os.path.join(ROOT, "sim", "sapal_strats")
NAME = {"233740": "KODEX 코스닥150레버리지", "233160": "TIGER 코스닥150 레버리지", "122630": "KODEX 레버리지"}
G = "사팔사팔 · 1분봉(2025-12 ~)"
N_K, N_B = "살아남은 규칙 아님(새 날로 지켜볼 후보). 묶음 하나 = 계좌 %d%%, 100%% 한도", "3칸 반등에 사서 +5칸, 묶음 1%"
N_S = "살아남은 규칙 아님. %s에 하루 멈춤을 얹은 것: %s. 판단은 1분봉이 끝날 때, 파는 값은 그 분 종가 − 1칸"
N_G = "살아남은 규칙 아님. 날 고르기 규칙(오를 가능성 · 크게 오른 시작)이 '산다'라고 한 날에만 사팔사팔을 하고 쉬는 날은 하지 않음. 판정은 9시 시가 뒤에 나온다"
BASE, K20 = ("m_base.py", {}), ("k_final.py", {"size": 20})


def variants(code):
    """(열쇠, 이름, 설명, 전략 파일, 매개변수). 열쇠의 둘째 토막은 종목 번호, 첫 글자는 화면의 평(app.js의 CMT)을 고른다."""
    n = NAME[code]
    out = [("k_%s_%d" % (code, z), "%s · 최종 후보(깊은 과매도 + 바구니) · 묶음 %d%%" % (n, z), N_K % z, "k_final.py", {"size": z}) for z in (1, 5, 10, 20)]
    out.append(("b_%s" % code, "%s · 처음 규칙(비교)" % n, N_B, "m_base.py", {}))
    T = lambda x: "그날 손익(평가 포함)이 +%.1f%%에 닿으면 전부 팔고 그날 끝" % x
    C = lambda y: "그날 손익(평가 포함)이 −%.1f%%에 닿으면 전부 팔고 그날 끝" % y
    for key, lab, (f, ip), tk, ct in (
            ("u_%s_b05", "처음 규칙 + 하루 +0.5%% 벌면 그만", BASE, 0.5, None), ("u_%s_b01", "처음 규칙 + 하루 +0.1%% 벌면 그만", BASE, 0.1, None),
            ("d_%s_b05", "처음 규칙 + 하루 −0.5%% 잃으면 그만", BASE, None, 0.5), ("w_%s_b0505", "처음 규칙 + 벌면 +0.5%% · 잃으면 −0.5%% 그만", BASE, 0.5, 0.5),
            ("u_%s_k05", "최종 후보 묶음 20%% + 하루 +0.5%% 벌면 그만", K20, 0.5, None), ("d_%s_k05", "최종 후보 묶음 20%% + 하루 −0.5%% 잃으면 그만", K20, None, 0.5)):
        what = " · ".join(x for x in (T(tk) if tk else "", C(ct) if ct else "") if x)
        out.append((key % code, "%s · %s" % (n, lab % ()), N_S % ("처음 규칙(묶음 1%)" if f == "m_base.py" else "최종 후보(묶음 20%)", what), "x_daystop.py", {"inner": f, "inner_params": ip, "take": tk, "cut": ct}))
    return out


def run(a):
    code, f, prm = a
    m = B.load_strategy(os.path.join(STR, f))
    p = dict(getattr(m, "PARAMS", {}), **prm)
    D = B.load_code(code)
    rows = []
    for d in sorted(D):
        if d >= "20251201":
            s = m.make(p)
            pnl, tr = B.run_day(s, B.Day(code, d, D[d]), D)
            rows.append((d, pnl, getattr(s, "hit", None), len(tr)))
    return rows


def table():
    X = B.load_strategy(os.path.join(STR, "x_daystop.py"))
    V = [(None, "T", None)] + [(x, m, None) for x in (0.1, 0.3, 0.5) for m in ("T", "R")] + [(None, "T", y) for y in (0.3, 0.5, 1.0)] + [(0.5, "T", 0.5)]
    lab = lambda t, m, y: " · ".join(x for x in ((("벌면 그만 +%.1f" if m == "T" else "실현 +%.1f면 새로 안 삼") % t) if t else "", ("잃으면 그만 −%.1f" % y) if y else "") if x) or "그대로"
    jobs = [(c, "x_daystop.py", {"inner": f, "inner_params": ip, "take": t, "mode": m, "cut": y}) for (f, ip) in (BASE, K20) for c in NAME for (t, m, y) in V]
    with Pool(max(2, (os.cpu_count() or 4) - 2)) as pool:
        R = pool.map(run, jobs, chunksize=1)
    i = 0
    for (f, ip) in (BASE, K20):
        for c in NAME:
            print("\n%s · %s (%d일, 계좌 대비 %%)" % ("처음 규칙(묶음 1%)" if f == "m_base.py" else "최종 후보(묶음 20%)", NAME[c], len(R[i])))
            for (t, m, y) in V:
                rows = R[i]; i += 1
                v = [r[1] for r in rows]
                print("  %-28s 합 %+7.2f%% · 가장 나쁜 날 %+6.2f%% · 손실일 %3d · 벌어서 멈춘 날 %3d · 잃어서 멈춘 날 %3d" % (
                    lab(t, m, y), sum(v), min(v), sum(x < -1e-9 for x in v), sum(r[2] == "take" for r in rows), sum(r[2] == "cut" for r in rows)))
    assert (X.FEE, X.MAX_LOTS) == (B.FEE, B.MAX_LOTS)


def main():
    X = B.load_strategy(os.path.join(STR, "x_daystop.py"))
    assert (X.FEE, X.MAX_LOTS) == (B.FEE, B.MAX_LOTS), "x_daystop.py의 수수료 · 묶음 수가 시험대와 다르다"
    if "--table" in sys.argv:
        return table()
    items = [(c, v) for c in NAME for v in variants(c)]
    with Pool(max(2, (os.cpu_count() or 4) - 2)) as pool:
        R = pool.map(run, [(c, v[3], v[4]) for c, v in items], chunksize=1)
    out = [{"kind": "sapal", "k": v[0], "g": G, "n": v[1], "note": v[2], "d": [r[0] for r in rows], "r": [round(r[1], 5) for r in rows]} for (c, v), rows in zip(items, R)]
    from sim.sapal_buyday import go_days                      # 사는 날에만(§4-63): 같은 날마다 손익에서 쉬는 날을 0으로
    GO, by = go_days(), {x["k"]: x for x in out}
    for c in NAME:
        for src, key, lab in (("b_%s" % c, "s_%s_b" % c, "처음 규칙 · 사는 날에만"), ("k_%s_20" % c, "s_%s_k20" % c, "최종 후보 묶음 20% · 사는 날에만")):
            x = by[src]
            out.append({"kind": "sapal", "k": key, "g": G, "n": "%s · %s" % (NAME[c], lab), "note": N_G, "d": x["d"], "r": [r if GO.get(d) else 0.0 for d, r in zip(x["d"], x["r"])]})
    os.makedirs(SP, exist_ok=True)
    json.dump(out, open(os.path.join(SP, "series_sapal.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("사팔사팔 %d가지 · %s ~ %s · 사는 날 %d일" % (len(out), out[0]["d"][0], out[0]["d"][-1], sum(bool(GO.get(d)) for d in out[0]["d"])))
    old = os.path.join(SP, "series2.json")                              # 전의 자료(만드는 프로그램이 없던 때의 것)와 겹치는 날이 같은지
    if os.path.exists(old):
        O = {x["k"]: dict(zip(x["d"], x["r"])) for x in json.load(open(old, encoding="utf-8")) if x["kind"] == "sapal"}
        bad = n = 0
        for x in out:
            for d, r in zip(x["d"], x["r"]):
                if x["k"] in O and d in O[x["k"]]:
                    n += 1
                    bad += abs(O[x["k"]][d] - r) > 2e-4
        print("전의 자료와 겹치는 %d칸 가운데 다른 칸 %d" % (n, bad))


if __name__ == "__main__":
    main()
