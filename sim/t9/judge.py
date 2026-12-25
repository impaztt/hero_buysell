"""팀 9의 공통 채점기: 후보의 날마다 값(d,base,cand — 계좌 대비 %)을 같은 통계로 잰다. 주문 없음.

탐색자마다 재는 법이 다르면 서로 견줄 수 없어서, 후보는 모두 collect/data/team9/<역할>/<id>.csv로 남기고 여기서 같은 자로 잰다.

  python3 -m sim.t9.judge collect/data/team9/entry/*.csv                 # 전체 기간
  python3 -m sim.t9.judge 파일.csv --split 20250630 --tests 40           # 찾는 기간 / 그 뒤로 갈라, 돌린 시험 수를 감안한 문턱과 같이
  python3 -m sim.t9.judge 파일.csv --json out.json

내는 값(모두 후보 − 기준, 같은 날끼리 짝지어):
  합 차이 · 날마다 차이의 t · 차이가 난 날 수 · 붓스트랩(날을 다시 뽑기 1만 번) 95% 구간과 '차이 > 0'의 비율
  차이가 가장 컸던 10일을 뺀 합 차이 · 해마다 · 앞 절반 / 뒤 절반 · 가장 나쁜 날 · 가장 크게 줄었던 폭(날마다 %를 더한 선에서)
  돌린 시험이 N개일 때 우연히 넘기 쉬운 t(본페로니: 한쪽 5% / N)
  덜 흔들리는 후보에는 '같은 흔들림으로 줄인 기준'(기준의 넣는 돈만 한결같이 × k, k = 후보 ÷ 기준의 하루 표준편차)의 합 · 폭 · 가장 나쁜 날
    — '덜 잃는다'는 후보는 이 자보다 나아야 한다(돈만 줄여도 폭은 준다. 팀 9 셋째 바퀴의 반박자들이 찾은 빈 곳).
판정은 하지 않는다. 숫자만 낸다. 통과 기준은 docs/handoff.md §4-57 끝과 §4-65.
읽을 때: 바뀐 날이 30일 아래면 '좋았던 10일 빼기'는 이긴 날을 거의 다 지운다 — 3일 · 바뀐 날의 20%를 같이 본다.
비용만 바꾼 다시 셈처럼 날마다 차이가 거의 일정한 파일의 t는 뜻이 없다(t 39 같은 값이 나온다).
"""
import argparse
import csv
import glob
import json
import math
import random
import statistics as st
import sys


def load(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                rows.append((r["d"].replace("-", "")[:8], float(r["base"]), float(r["cand"])))
            except (KeyError, ValueError):
                continue
    return sorted(rows)


def mdd(xs):
    peak = cum = worst = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


def norm_ppf(p):
    """표준정규 분위수(아클람 근사, 오차 1e-9 안)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    if p < 0.02425:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - 0.02425:
        return -norm_ppf(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def t_needed(n_tests, alpha=0.05):
    """시험을 n_tests번 돌렸을 때, 그 가운데 가장 좋은 것이 우연만으로 넘기 어려운 t(한쪽, 본페로니)."""
    return norm_ppf(1 - alpha / max(1, n_tests))


def one(rows, boot=10000, seed=0):
    if not rows:
        return None
    b, c = [r[1] for r in rows], [r[2] for r in rows]
    df = [y - x for x, y in zip(b, c)]
    n = len(df)
    m = sum(df) / n
    sd = st.stdev(df) if n > 1 else 0.0
    t = m / (sd / math.sqrt(n)) if sd > 0 else 0.0
    rnd = random.Random(seed)
    sums = sorted(sum(df[rnd.randrange(n)] for _ in range(n)) for _ in range(boot)) if boot else []
    order = sorted(range(n), key=lambda i: -df[i])
    drop = set(order[:10])
    changed = sum(abs(x) > 1e-9 for x in df)
    k20 = max(1, int(round(0.2 * changed)))                      # 바뀐 날이 적은 후보(예: 8일)는 10일을 빼면 이긴 날이 다 지워진다
    years = {}
    for (d, x, y) in rows:
        e = years.setdefault(d[:4], [0, 0.0, 0.0])
        e[0] += 1; e[1] += x; e[2] += y
    h = n // 2
    sb, sc = (st.stdev(b), st.stdev(c)) if n > 1 else (0.0, 0.0)
    k = sc / sb if sb > 0 else 1.0
    eq = [k * x for x in b]                                      # 같은 흔들림으로 줄인(늘린) 기준
    return {"eq_k": k, "eq_sum": sum(eq), "eq_mdd": mdd(eq), "eq_worst": min(eq), "n": n, "from": rows[0][0], "to": rows[-1][0], "base": sum(b), "cand": sum(c), "diff": sum(df), "t": t, "changed": sum(abs(x) > 1e-9 for x in df),
            "ci": [sums[int(0.025 * boot)], sums[int(0.975 * boot) - 1]] if sums else None, "p_pos": sum(s > 0 for s in sums) / boot if sums else None,
            "diff_ex10": sum(x for i, x in enumerate(df) if i not in drop), "top10_days": [rows[i][0] for i in order[:10]],
            "diff_ex3": sum(df) - sum(df[i] for i in order[:3]), "diff_ex20pct": sum(df) - sum(df[i] for i in order[:k20]), "k20": k20,
            "worst_base": min(b), "worst_cand": min(c), "mdd_base": mdd(b), "mdd_cand": mdd(c),
            "half": [sum(df[:h]), sum(df[h:])], "years": {y: {"n": e[0], "base": e[1], "cand": e[2], "diff": e[2] - e[1]} for y, e in sorted(years.items())}}


def judge(rows, split=None, tests=1, boot=10000):
    out = {"all": one(rows, boot), "t_needed": t_needed(tests), "tests": tests}
    if split:
        out["find"] = one([r for r in rows if r[0] <= split], boot)
        out["after"] = one([r for r in rows if r[0] > split], boot)
    return out


F = lambda x, w=7, p=2: ("%+*.*f" % (w, p, x)).replace("-", "−")


def line(name, s):
    if not s:
        return "  %-10s (날 없음)" % name
    return "  %-10s %4d일 %s~%s · 기준 %s%% → 후보 %s%% · 차이 %s%%p (t %s, 바뀐 날 %d) · 95%% %s ~ %s · 차이>0 %3.0f%% · 좋은 10일 빼면 %s(3일 %s · 바뀐 날의 20%%인 %d일 %s) · 가장 나쁜 날 %s → %s · 줄어든 폭 %s → %s · 앞/뒤 %s / %s" % (
        name, s["n"], s["from"][2:], s["to"][2:], F(s["base"]), F(s["cand"]), F(s["diff"]), F(s["t"], 5, 1), s["changed"], F(s["ci"][0], 6, 1), F(s["ci"][1], 6, 1), 100 * s["p_pos"],
        F(s["diff_ex10"]), F(s["diff_ex3"]), s["k20"], F(s["diff_ex20pct"]), F(s["worst_base"], 6), F(s["worst_cand"], 6), F(s["mdd_base"], 6, 1), F(s["mdd_cand"], 6, 1), F(s["half"][0], 6, 1), F(s["half"][1], 6, 1))


def line_eq(s):
    """덜 흔들리는 후보일 때만: 돈만 한결같이 줄인 기준과 견준다."""
    if not s or s["eq_k"] >= 0.98:
        return None
    return "             같은 흔들림으로 줄인 기준(넣는 돈 × %.2f): 합 %s%% · 줄어든 폭 %s · 가장 나쁜 날 %s  ←  후보 %s%% · %s · %s" % (
        s["eq_k"], F(s["eq_sum"]), F(s["eq_mdd"], 6, 1), F(s["eq_worst"], 6), F(s["cand"]), F(s["mdd_cand"], 6, 1), F(s["worst_cand"], 6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--split", help="이 날까지 찾는 기간, 그 뒤는 따로")
    ap.add_argument("--tests", type=int, default=1, help="이 후보를 고르느라 돌린 시험 수")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {}
    for pat in a.files:
        for path in sorted(glob.glob(pat)) or [pat]:
            try:
                rows = load(path)
            except OSError as e:
                print(path, "읽지 못함:", e)
                continue
            j = out[path] = judge(rows, a.split, a.tests)
            print(path)
            print(line("전체", j["all"]))
            if line_eq(j["all"]):
                print(line_eq(j["all"]))
            if a.split:
                print(line("찾는 기간", j["find"]))
                print(line("그 뒤", j["after"]))
            if j["all"]:
                print("  해마다 차이: " + " · ".join("%s %s(%d일)" % (y, F(v["diff"], 6, 1), v["n"]) for y, v in j["all"]["years"].items())
                      + "  |  시험 %d번이면 우연히 넘기 어려운 t ≥ %.2f" % (a.tests, j["t_needed"]))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
