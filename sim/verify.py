#!/usr/bin/env python3
"""검증(§4-37): 백테스트가 그날 뒤의 자료를 쓰지 않는지, 계산이 맞는지 처음부터 확인한다.

  python -m sim.verify          V2 · V4 · V5 · V6 · V9 (1 ~ 2분)
  python -m sim.verify --cut    + V1: 자료를 앞에서 끊고 오를 가능성을 다시 계산해 끊은 날 앞이 그대로인지(약 1분 30초, 인터넷 · numpy · scikit-learn)
  python -m sim.verify --web    + V3: 웹페이지 계산(web/out, 헤드리스 크롬)을 따로 짠 계산과 원 단위로 맞댄다(먼저 python -m web.build)

기준: '그날 아침에 판단할 때 그 뒤의 자료는 하나도 모른다.'
  V1 오를 가능성(pup2 등)은 자료를 2023-01-01 · 2024-07-01 · 2025-01-01 앞에서 끊고 다시 계산해도 그 앞 날짜의 값이 한 자리도 바뀌지 않아야 한다.
  V2 해마다의 기준(recal.json)은 그해 1월 1일 앞의 자료만으로 다시 골라도 같아야 한다.
  V3 웹페이지의 돈 계산(주 단위 · 늦게 사는 비용 · 손실 막기 · 세금 · CD · 단리 · 기간)을 규칙 설명대로 따로 짠 계산과 맞댄다.
  V4 자료: 날짜 순서 · 겹침 · 끝나지 않은 오늘 줄 · 저가 ≤ 시가 · 종가 ≤ 고가, 판단 파일의 밤사이 간격, 빠진 날, 1분봉과 일봉의 시가.
  V5 '과거에 잘 맞음' 등급을 앞 2년(2022 ~ 2023)만으로 매겼다면 뒤 3년(2024 ~ 2026)에도 통했는지.
  V6 늦게 사는 비용의 크기(SLIP_K, 2025-12 ~ 2026-12 1분봉에서 잰 값)를 바꾸면 기준과 결과가 흔들리는지.
  V9 틀(오를 가능성만 / 힘 비교를 더함 / 1부 모델 셋 / 매일 / 안 함)까지 해마다 앞의 해들로만 고르면 무엇을 골랐는지. 기준을 고르는 종목 묶음을 바꾸면.
"""
import argparse
import csv
import json
import math
import os
import re
import shutil
import statistics as stt
import subprocess
import tempfile

from sim import recal as RC

ROOT = RC.ROOT
DATA = RC.DATA
FEE, TAXR = 0.00015, 0.154
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def daily(c, folder="etf"):
    with open(os.path.join(DATA, folder, c + ".csv"), encoding="utf-8") as f:
        return {r["date"]: tuple(float(r[k]) for k in ("o", "h", "l", "c")) for r in csv.DictReader(f)}


def comp(sel, R, c, f=0.7, a="20220101", b="20261231"):
    E = 1.0
    for d in sel:
        if a <= d <= b and d in R[c]:
            E *= 1 + f * R[c][d] / 100
    return (E - 1) * 100


# ── V1 ──
def v1_cut():
    cur = jload(os.path.join(DATA, "pup_233740.json"))
    ok = True
    for cut in ("20230101", "20240701", "20250101"):
        out = tempfile.mkdtemp()
        subprocess.run(["uv", "run", "--quiet", "--with", "numpy==2.5.5", "--with", "scikit-learn==1.10.0", "python", "sim/study_dayup.py", out, cut],
                       cwd=ROOT, env=dict(os.environ, PYTHONPATH="."), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        part = jload(os.path.join(out, "pup_233740.json"))
        shutil.rmtree(out, ignore_errors=True)
        ds = sorted(d for d in part if d in cur)
        bad = {k: sum(1 for d in ds if part[d].get(k) != cur[d].get(k)) for k in ("pup2", "pup", "pup_gb", "pup_lr", "gap", "gap_other", "gap_diff", "vol5")}
        n2 = sum(1 for d in ds if part[d].get("pup2") is not None)
        good = not any(bad.values()) and len(ds) == len(part)
        ok &= good
        print("   %s 앞에서 끊음: %d일(오를 가능성이 있는 날 %d) %s %s" % (cut, len(ds), n2, "모두 같음" if good else "다름!", "" if good else bad))
    return ok


# ── V2 ──
def v2_th(P, R, days):
    TH = {k: float(v) for k, v in jload(os.path.join(DATA, "recal.json"))["th"].items()}
    pup = {d: P[d]["pup2"] for d in days}
    ok = True
    for y in sorted(TH):
        tr = [d for d in days if d < y + "0101"]
        t = RC.pick(tr, {d: pup[d] for d in tr}, {c: {d: v for d, v in R[c].items() if d < y + "0101"} for c in R}, RC.BASKET).get(y)
        ok &= t == TH[y]
        print("   %s: 그해 앞의 자료로만 고른 기준 %s · 파일 %s %s" % (y, t, TH[y], "같음" if t == TH[y] else "다름!"))
    return ok


def v2b_plan():
    from sim import rethink as RT
    P, days, gz, day, night, vol5, above = RT.material()
    J = jload(os.path.join(DATA, "rethink.json"))
    eff, full, pins = J["params"]["B"], (J.get("picked") or J["params"])["B"], J.get("pinned") or {}     # 못박은 해는 '고른 값'(picked)을 다시 확인한다
    ok = True
    for y in sorted(full):
        tr = [d for d in days if d < y + "0101"]
        got = RT.plan(P, tr, gz, day, night, above)["B"].get(y)
        same = got is not None and got["a"] == full[y]["a"] and got["g"] == full[y]["g"]
        ok &= same
        print("   %s: 앞의 자료로만 고른 값 %s · 파일 a %.2f g %s %s%s" % (y, "a %.2f g %s" % (got["a"], got["g"]) if got else None, full[y]["a"], full[y]["g"], "같음" if same else "다름!",
                                                       "" if y not in pins else " · 실제로 쓰는 값은 사용자가 못박은 a %.2f g %s" % (eff[y]["a"], eff[y]["g"])))
        if y in pins and y <= days[-1][:4]:
            print("      !! %s년은 이미 지나간 날이 있는데 못박혀 있다(과거 성적이 고른 값과 다르다)" % y)
    return ok


# ── V3 ──
CASES = [["a", "pen", ["229200"], 70, "real", 0, 1, 0, "cal", None, "flat"], ["b", "pen", ["229200"], 70, "open", 0, 1, 0, "cal", None, "flat"],
         ["c", "gen", ["233740"], 100, "real", 0, 1, 1, "cal", None, "flat"], ["d", "pen", ["229200", "091160", "396500"], 70, "real", 1, 1, 0, "cal", None, "flat"],
         ["e", "gen", ["133690"], 100, "real", 0, 1, 1, "cal", None, "flat"], ["f", "gen", ["233740"], 100, "real", 0, 0, 1, "cal", None, "flat"],
         ["g", "pen", ["229200"], 70, "real", 0, 1, 0, "calcap", None, "flat"], ["h", "gen", ["233740"], 100, "open", 0, 1, 1, "now", None, "flat"],
         ["i", "pen", ["229200"], 70, "real", 0, 1, 0, "cal", ["20250102", "20251128"], "flat"], ["j", "gen", ["133690", "233740"], 60, "real", 1, 1, 1, "cal", None, "flat"],
         ["k", "gen", ["233740"], 100, "real", 0, 1, 1, "cal2", None, "flat"], ["l", "gen", ["233740"], 100, "real", 0, 1, 1, "cal2", None, "vol"],
         ["m", "pen", ["229200", "091160"], 70, "real", 1, 1, 0, "cal2", None, "vol"], ["n", "pen", ["229200"], 70, "open", 0, 0, 0, "cal2", ["20250102", "20251128"], "vol"]]


def weights_indep(D, webround):
    """넣는 돈의 비율을 규칙 설명대로 따로: min(1, 그해 앞의 두 해 '직전 5일 평균 하루 폭'의 가운데 값 ÷ 그날의 직전 5일 평균 하루 폭), 앞 두 해 값이 60개 안 되면 1."""
    dl = sorted(D)
    v5 = {}
    for j in range(5, len(dl)):
        v5[dl[j]] = sum((D[q][1] - D[q][2]) / D[q][0] * 100 for q in dl[j - 5:j]) / 5
    med = {}
    out = {}
    for d in dl:
        y = int(d[:4])
        if y not in med:
            v = sorted(x for q, x in v5.items() if y - 2 <= int(q[:4]) < y)
            med[y] = (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2) if len(v) >= 60 else None
        w = 1.0 if not med[y] or d not in v5 else min(1.0, med[y] / v5[d])
        out[d] = (round(w * 100) / 100 or 1.0) if webround else w
    return out


def money(P, TH, days, acct, codes, frac, exec_, cd, comp_, tax, rule, rg, webround=True, size="flat"):
    """웹페이지 계산을 규칙 설명대로 따로 짠 것: 하는 날마다 '가진 돈 × 넣는 비율'을 종목에 똑같이 나눠 주 단위로 산다.
    현실(real)은 시가 × (1 + 늦게 사는 비용)에 사고, 종가(손실 막기는 한도 가격)에 판다. 수수료는 사고팔 때 각 0.015%."""
    tabs = {x["code"]: x["tab"] for x in jload(os.path.join(DATA, "etf", "list.json"))}
    PB = {y: v for y, v in jload(os.path.join(DATA, "rethink.json"))["params"]["B"].items()}
    go = ((lambda d: P[d]["pup2"] >= 0.434 and P[d]["gap_diff"] >= -0.132) if rule == "now" else
          (lambda d: d[:4] in PB and (P[d]["pup2"] >= PB[d[:4]]["a"] or P[d]["gap"] / P[d]["vol5"] >= PB[d[:4]]["g"])) if rule == "cal2" else (lambda d: P[d]["pup2"] >= TH[d[:4]]))
    tick = lambda o: 5 if o >= 2000 else 1                      # noqa: E731
    D = {c: daily(c) for c in codes}
    WV = {c: weights_indep(D[c], webround) for c in codes} if size == "vol" else None
    CDp = daily("459580") if cd else None
    f = min(frac, 70 if acct == "pen" and any(tabs[c] != 6 for c in codes) else 100) / 100
    use_cd, tax = cd and f < 1, acct == "gen" and tax
    ra, rb = rg or (days[0], days[-1])
    first = min(min(d for d in days if d in D[c]) for c in codes)
    ds = [d for d in days if ra <= d <= rb and d >= first]
    sl = {}
    for c in codes:
        dl = sorted(D[c])
        sl[c] = {}
        for j, d in enumerate(dl):
            prev = dl[max(0, j - 5):j]
            vol5 = sum((D[c][q][1] - D[c][q][2]) / D[c][q][0] for q in prev) / len(prev) * 100 if prev else 3.0
            v = RC.SLIP_K * vol5 + 0.5 * tick(D[c][d][0]) / D[c][d][0] * 100
            sl[c][d] = (vol5, round(v, 2) if webround else v)
    S = 1000e4
    E = S - (S * (1 - f) * FEE if use_cd else 0)
    peak, mdd, n = S, 0.0, 0
    for k, d in enumerate(ds):
        av = [c for c in codes if d in D[c]]
        day = 0.0
        if go(d) and av:
            per = min(E, (E if comp_ else S) * f) / len(av)
            bought = False
            for c in av:
                o0, _, lo, cl = D[c][d]
                if webround:
                    o0, cl = round(o0), round(cl)
                o = o0 * (1 + sl[c][d][1] / 100) if exec_ == "real" else o0
                sell = cl
                if rule == "calcap":
                    line = min(0.75 * sl[c][d][0], 5.0)
                    if (lo / D[c][d][0] - 1) * 100 <= -line:
                        kk = -line - tick(D[c][d][0]) / D[c][d][0] * 100
                        sell = round(o0 * (1 + (round(kk, 2) if webround else kk) / 100) / tick(o0)) * tick(o0)
                sh = math.floor(per * (WV[c][d] if WV else 1.0) / (o * (1 + FEE)))
                if sh <= 0:
                    continue
                cost, got = sh * o, sh * sell
                gross = got - cost
                tx = gross * TAXR if tax and tabs[c] not in (1, 2, 3) and gross > 0 else 0.0
                day += gross - (cost + got) * FEE - tx
                bought = True
            n += bought
        if use_cd:
            base = (CDp[ds[k - 1]][3] if ds[k - 1] in CDp else None) if k else (CDp[d][0] if d in CDp else None)
            if d in CDp and base:
                c1, b1 = (round(CDp[d][3]), round(base)) if webround else (CDp[d][3], base)
                g = (E if comp_ else S) * (1 - f) * (c1 / b1 - 1)
                day += g * (1 - TAXR) if tax and g > 0 else g
        E += day
        peak = max(peak, E)
        mdd = min(mdd, (E / peak - 1) * 100)
    return {"E": E, "n": n, "mdd": mdd}


def v3_web(P, TH):
    page = os.path.join(ROOT, "web", "out", "index.html")
    if not os.path.exists(CHROME) or not os.path.exists(page):
        print("   크롬 또는 web/out/index.html이 없어 건너뜀(python -m web.build 먼저)")
        return None
    core = open(os.path.join(ROOT, "web", "out", "data", "core.js"), encoding="utf-8").read()
    K = json.loads(core[core.index("=") + 1:].rstrip(";"))
    days = K["days"][:-1] if K.get("live") else K["days"]
    tmp = tempfile.mkdtemp()
    shutil.copytree(os.path.join(ROOT, "web", "out", "data"), os.path.join(tmp, "data"))
    js = ("<pre id=\"vout\"></pre><script>window.addEventListener('load', () => setTimeout(async () => { const out = {};"
          "for (const [id, acct, codes, frac, exec, cd, comp, tax, rule, rg, size] of %s) { st.acct = acct; st.rule = rule; Object.assign(st.A[acct], { frac, exec, cd, comp, tax, size, start: 1000 }); SIMS.clear();"
          "const R = await sim(codes, rg || [DAYS[0], DAYS[END - 1]], {}); out[id] = { E: R.E, n: R.on.length, mdd: R.mdd }; }"
          "document.getElementById('vout').textContent = JSON.stringify(out); }, 2500));</script>") % json.dumps(CASES)
    with open(page, encoding="utf-8") as f:
        open(os.path.join(tmp, "v.html"), "w", encoding="utf-8").write(f.read().replace("</body>", js + "</body>"))
    r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--allow-file-access-from-files", "--user-data-dir=" + os.path.join(tmp, "prof"),
                        "--virtual-time-budget=40000", "--dump-dom", "file://" + os.path.join(tmp, "v.html") + "#pen-dash"], capture_output=True, text=True, timeout=300)
    shutil.rmtree(tmp, ignore_errors=True)
    m = re.search(r'<pre id="vout">(.*?)</pre>', r.stdout, re.S)
    if not m or not m.group(1).strip():
        print("   웹페이지에서 값을 못 받음")
        return False
    import html
    W = json.loads(html.unescape(m.group(1)))
    ok = True
    for cs in CASES:
        k, acct, codes, frac, ex, cd, cmp_, tax, rule, rg, size = cs
        a = money(P, TH, days, acct, codes, frac, ex, cd, cmp_, tax, rule, rg, True, size)
        b = money(P, TH, days, acct, codes, frac, ex, cd, cmp_, tax, rule, rg, False, size)
        w = W[k]
        d1, d2 = (a["E"] / w["E"] - 1) * 100, (b["E"] / w["E"] - 1) * 100
        good = abs(d1) < 0.02 and a["n"] == w["n"] and abs(d2) < 0.2
        ok &= good
        label = "%s %s %d%% %s%s%s %s%s%s" % (acct, "+".join(codes), frac, ex, " CD" if cd else "", "" if cmp_ else " 단리", rule, " 출렁임" if size == "vol" else "", " 2025-01~11" if rg else "")
        print("   %s %-40s 웹 %13s원 | 따로 짠 계산(같은 반올림) %+.4f%% · 반올림 없음 %+.4f%% | 산 날 %d/%d %s" % (k, label, format(round(w["E"]), ","), d1, d2, a["n"], w["n"], "" if good else "← 어긋남!"))
    return ok


def v3s_sapal():
    """사팔사팔: 웹페이지의 계산(spRun)을 sim.sapal.run_days(= signal_sim.run)와 맞댄다."""
    from sim import sapal as SP
    page = os.path.join(ROOT, "web", "out", "index.html")
    if not os.path.exists(CHROME) or not os.path.exists(os.path.join(ROOT, "web", "out", "data", "s_index.js")):
        print("   크롬 또는 사팔사팔 자료가 없어 건너뜀")
        return None
    cases = [["233740", {}, dict(up=3, g=5, n_lots=100, stop=0, fill="through", fee=SP.KR_FEE)],
             ["122630", {"up": 5, "g": 6, "stop": 10, "lots": 20}, dict(up=5, g=6, n_lots=20, stop=10, fill="through", fee=SP.KR_FEE)],
             ["TQQQ", {}, dict(up=0.1, g=0.2, n_lots=100, stop=0, fill="through", fee=0.0007, pct=True)],
             ["SQQQ", {"upP": 0.2, "gP": 0.3, "fill": "touch", "usFee": 0.25}, dict(up=0.2, g=0.3, n_lots=100, stop=0, fill="touch", fee=0.0025, pct=True)],
             ["233740", {"nb": {"vwap_hi": 0, "quiet": 0.4, "rsi5": 70, "vwap_lo": 2}}, dict(up=3, g=5, n_lots=100, stop=0, fill="through", fee=SP.KR_FEE)],
             ["122630", {"nb": {"vwap_hi": 0, "drop30": 1, "late": 300}}, dict(up=3, g=5, n_lots=100, stop=0, fill="through", fee=SP.KR_FEE)],
             ["233160", {"nb": {"ema_hi": 0.3, "bb_hi": 1, "macd_dn": 0, "stoch_hi": 80, "near_hi": 0.1, "jump5": 1}}, dict(up=3, g=5, n_lots=100, stop=0, fill="through", fee=SP.KR_FEE)]]
    # 30분 고점 돌파 타기(§4-45의 f4_brk2): 웹 = sim.sapal_eval + sim/sapal_strats/f4_brk2.py. 국내 종목 모두(팀이 고른 값) + 값을 바꾼 둘
    B0 = {"W": 30, "b": 0.6, "k": 4, "kt": 3, "fair": 1}
    for c in SP.KR:
        cases.append([c, {"strat": "brk", "brk": B0}, dict(brk={}, cons=True)])
    cases.append(["233740", {"strat": "brk", "brk": dict(B0, W=60, fair=0), "fill": "touch"}, dict(brk={"W": 3600, "fair": 0}, cons=False)])
    cases.append(["122630", {"strat": "brk", "brk": dict(B0, b=0.3, k=2, kt=5)}, dict(brk={"b": 0.3, "k": 2.0, "kt": 5}, cons=True)])
    tmp = tempfile.mkdtemp()
    shutil.copytree(os.path.join(ROOT, "web", "out", "data"), os.path.join(tmp, "data"))
    js = ("<pre id=\"vout\"></pre><script>window.addEventListener('load', () => setTimeout(async () => { const out = {};"
          "for (const [ix, [c, prm]] of %s.entries()) { Object.assign(st.sp, { up: 3, g: 5, stop: 0, upP: 0.1, gP: 0.2, stopP: 0, lots: 100, fill: 'through', usFee: 0.07, strat: 'base', brk: { W: 30, b: 0.6, k: 4, kt: 3, fair: 1 } }, prm); st.sp.fon = {}; st.sp.flt = {};"
          "for (const k in (prm.nb || {})) { st.sp.fon[k] = true; st.sp.flt[k] = prm.nb[k]; } SPR.clear();"
          "const R = await spRun(c); out[ix] = { sum: R.sum, n: R.rows.length, buys: R.buys, wr: R.wr, days: R.rows.map(r => r.pct), nT: R.nT }; }"
          "document.getElementById('vout').textContent = JSON.stringify(out); }, 2500));</script>") % json.dumps([[c, prm] for c, prm, _ in cases])
    with open(page, encoding="utf-8") as f:
        open(os.path.join(tmp, "v.html"), "w", encoding="utf-8").write(f.read().replace("</body>", js + "</body>"))
    r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--allow-file-access-from-files", "--user-data-dir=" + os.path.join(tmp, "prof"),
                        "--virtual-time-budget=60000", "--dump-dom", "file://" + os.path.join(tmp, "v.html") + "#sapal"], capture_output=True, text=True, timeout=300)
    shutil.rmtree(tmp, ignore_errors=True)
    m = re.search(r'<pre id="vout">(.*?)</pre>', r.stdout, re.S)
    if not m or not m.group(1).strip():
        print("   웹페이지에서 값을 못 받음")
        return False
    import html
    W = json.loads(html.unescape(m.group(1)))
    ok = True
    from sim import sapal_top as ST
    for ix, (c, prm, kw) in enumerate(cases):
        if "brk" in kw:                                                     # 돌파 타기: 시험대(sapal_eval)의 날마다 손익과 맞댄다
            from sim import sapal_eval as E
            m = E.load_strategy(os.path.join(ROOT, "sim", "sapal_strats", "f4_brk2.py"))
            pr = dict(m.PARAMS, **kw["brk"])
            res = E.evaluate(lambda: m.make(pr), E.load([c], "all"), 100, kw["cons"]).get(c)
            w = W[str(ix)]
            if res is None:
                print("   %-7s 돌파 타기 %-30s 시험대에 자료 없음 | 웹 %d일" % (c, json.dumps(prm["brk"]), w["n"]))
                ok &= w["n"] == 0
                continue
            pd = [r[1] for r in res["days"]]
            nt = sum(r[2] for r in res["days"]) / 100
            dmax = max(abs(a - b) for a, b in zip(pd, w["days"])) if len(pd) == len(w["days"]) else float("inf")
            good = len(pd) == w["n"] and dmax < 1e-9 and abs(nt - w["nT"]) < 1e-9
            ok &= good
            print("   %-7s 돌파 타기 %-44s 시험대 %+.6f%% · %d일 · 매매 %g번 | 웹 %+.6f%% · %d일 · %d번 · 날마다 가장 큰 차 %.1e %s" % (c, json.dumps(prm["brk"]) + (" 낙관적" if not kw["cons"] else ""), res["sum"], len(pd), nt, w["sum"], w["n"], w["nT"], dmax, "" if good else "← 어긋남!"))
            continue
        days = SP.kr_days(c) if c in SP.KR else SP.us_days(c)
        if prm.get("nb"):                                                   # 사지 않는 조건을 켠 경우: sapal_top.run_skip + sapal.Feats
            mins, flt = SP.kr_minutes(c), {k: (-v if k in ("vwap_lo", "drop30") else v) for k, v in prm["nb"].items()}
            pr = [ST.run_skip(day, kw["up"], kw["g"], kw["n_lots"], 0, kw["fill"], kw["fee"], SP.nobuy(SP.Feats(day, mins[d]), flt)) for d, tk, day in days]
            sm = {"sum": sum(r[0] for r in pr), "days": len(pr), "buys": sum(r[1] for r in pr) / len(pr)}
        else:
            sm = SP.summary(SP.run_days(days, **kw))
        w = W[str(ix)]
        good = abs(sm["sum"] - w["sum"]) < 1e-6 and sm["days"] == w["n"] and abs(sm["buys"] - w["buys"]) < 1e-6
        ok &= good
        print("   %-7s %-40s 파이썬 %+.6f%% · %d일 · 하루 %.2f번 | 웹 %+.6f%% · %d일 · %.2f번 %s" % (c, json.dumps(prm, ensure_ascii=False), sm["sum"], sm["days"], sm["buys"], w["sum"], w["n"], w["buys"], "" if good else "← 어긋남!"))
    return ok


# ── V4 ──
def v4_data(P):
    from collect.naver_etf import unfinished_day
    from sim import lab as L
    today = unfinished_day()
    bad, worst = {"순서": 0, "겹침": 0, "끝나지 않은 오늘 줄": 0, "0 이하": 0}, 0.0
    for folder in ("etf", "long"):
        for fn in os.listdir(os.path.join(DATA, folder)):
            if not fn.endswith(".csv"):
                continue
            with open(os.path.join(DATA, folder, fn), encoding="utf-8") as f:
                rows = [(r["date"],) + tuple(float(r.get(k) or r["c"]) for k in "ohlc") for r in csv.DictReader(f)]      # 환율은 종가만 있다
            ds = [r[0] for r in rows]
            bad["순서"] += ds != sorted(ds)
            bad["겹침"] += len(set(ds)) != len(ds)
            bad["끝나지 않은 오늘 줄"] += bool(today) and today in ds
            for d, o, h, lo, c in rows:
                if d < "2004":                                             # 지수의 1990년대 줄 몇 개는 원래 값이 이상하다. 계산은 2004년부터만 쓴다
                    continue
                if min(o, h, lo, c) <= 0:
                    bad["0 이하"] += 1
                    break
                worst = max(worst, (max(o, c) - h) / o * 100, (lo - min(o, c)) / o * 100)
    print("   일봉 파일: %s · 저가 · 고가 어긋남 가장 큰 것 %.3f%%(분배금 보정 반올림)" % (bad, worst))
    A = daily("233740", "long")
    ds = sorted(A)
    prev = {ds[i]: A[ds[i - 1]][3] for i in range(1, len(ds))}
    dif = sum(1 for d in ds if d in P and d in prev and P[d].get("gap") is not None and abs(P[d]["gap"] - math.log(A[d][0] / prev[d]) * 100) > 0.01)
    last = max(d for d in P if d in A)
    miss = [d for d in ds if "20190102" <= d <= last and (d not in P or P[d].get("pup2") is None)]
    print("   판단 파일: 밤사이 간격이 일봉으로 다시 잰 값과 다른 날 %d일 · 2019 ~ %s 거래일 중 오를 가능성이 없는 날 %d일" % (dif, last, len(miss)))
    W = [x["code"] for x in jload(os.path.join(ROOT, "web", "watchlist.json"))["codes"]]
    same, diff = [], []
    for c in W:
        p = os.path.join(DATA, "kiwoom_min_%s.csv" % c)
        if not os.path.exists(p):
            continue
        tv, D = L.load_bars_tv(p), daily(c)
        dd = [d for d in tv if d in D and len(tv[d]) >= 300]
        (diff if sum(abs(tv[d][0][1] - D[d][0]) > 0.5 for d in dd) > len(dd) // 2 else same).append(c)
    print("   1분봉(키움) 첫 값 = 일봉(네이버) 시가: %d종목 같음, %d종목 다름(분배금을 주는 종목: 네이버 일봉은 고친 값, %s)" % (len(same), len(diff), " ".join(diff)))
    from sim import datacheck as DC                 # 마지막 날 · 같은 것끼리 · VIX · 지난 값이 바뀌었는가(팀 8). 지문 파일은 고치지 않는다
    ok2, lines = DC.run(DATA, save=False)
    for s in lines:
        print("   " + s)
    return not any(bad.values()) and worst < 0.5 and dif == 0 and not miss and ok2      # 분배금 보정 반올림: 1천 원대 종목의 2019 ~ 2020년에 0.27%까지(TIGER 200 건설)


# ── V5 ──
def v5_grade():
    from sim import etf_scan as ES
    from web import build as WB
    TH = {k: float(v) for k, v in jload(os.path.join(DATA, "recal.json"))["th"].items()}
    days, gc, R = ES.scan(DATA, "20220101", go_fn=lambda d, v: TH.get(d[:4]) is not None and v.get("pup2", 0) >= TH[d[:4]])
    end = len(days) - 1 if all(x["oc"][-1] is None for x in R) else len(days)
    rows = []
    for x in R:
        if x["first"] != days[0]:
            continue
        sl = WB.slip_series(days, ES.load_daily(os.path.join(DATA, "etf", x["code"] + ".csv")))
        def part(a, b, cost):
            g = [x["oc"][i] - ES.FEE2 - ((sl[i] or 0) if cost else 0) for i in range(end) if a <= days[i] <= b and x["oc"][i] is not None and gc[i]]
            r = [x["oc"][i] - ES.FEE2 - ((sl[i] or 0) if cost else 0) for i in range(end) if a <= days[i] <= b and x["oc"][i] is not None and not gc[i]]
            se = math.sqrt(stt.variance(g) / len(g) + stt.variance(r) / len(r)) if len(g) > 2 and len(r) > 2 else 0
            return g, r, ((stt.mean(g) - stt.mean(r)) / se if se > 0 else 0.0)
        gA, rA, tA = part("20220101", "20231231", False)
        gB, _, _ = part("20240101", "20261231", True)
        grade = -1 if len(gA) + len(rA) < 120 or len(gA) < 20 else 0 if sum(gA) <= 0 or tA < 0 else 2 if tA >= 2 and stt.mean(gA) >= 0.1 else 1
        rows.append((grade, sum(gA), sum(gB), x["name"], x["tab"]))
    print("   2022-01부터 있던 종목 %d개. 앞 2년으로 매긴 등급 → 뒤 3년 하는 날의 합(늦게 사는 비용 뺌)" % len(rows))
    for g, nm in ((2, "잘 맞음"), (1, "보통"), (0, "안 맞음")):
        s = [r for r in rows if r[0] == g]
        if s:
            print("      %-5s %4d개 | 가운데 값 %+6.1f%% · 플러스인 종목 %3.0f%%" % (nm, len(s), stt.median(r[2] for r in s), sum(r[2] > 0 for r in s) / len(s) * 100))
    top = sorted(rows, key=lambda r: -r[1])[:20]
    print("      앞 2년 위 20개 → 뒤 3년 가운데 값 %+.1f%%, 플러스 %d/20 (그 가운데 코스닥150 레버리지 %d개)" % (stt.median(r[2] for r in top), sum(r[2] > 0 for r in top), sum("코스닥150" in r[3] and "레버리지" in r[3] for r in top)))
    good = [r for r in rows if r[0] == 2]
    return bool(good) and stt.median(r[2] for r in good) > 0


# ── V6 · V9 ──
def returns_k(codes, k):
    out = {}
    for c in codes:
        D = RC.load(c)
        ds = sorted(D)
        out[c] = {}
        for j, d in enumerate(ds):
            prev = ds[max(0, j - 5):j]
            vol5 = stt.mean((D[q][1] - D[q][2]) / D[q][0] * 100 for q in prev) if prev else 3.0
            out[c][d] = (D[d][3] / D[d][0] - 1) * 100 - RC.FEE2 - RC.slip(D[d][0], vol5, k)
    return out


def v6_slip(P, days):
    SH = ("233740", "229200", "091160", "122630", "069500")
    pup = {d: P[d]["pup2"] for d in days}
    R27, R40 = returns_k(SH, RC.SLIP_K), returns_k(SH, 0.04)
    ok = True
    for k in (0.0, 0.016, 0.027, 0.035, 0.045):
        th = RC.pick(days, pup, returns_k(RC.BASKET, k), RC.BASKET)
        sel = [d for d in days if d[:4] in th and pup[d] >= th[d[:4]]]
        res = [(comp(sel, R27, c), comp(sel, R40, c)) for c in SH]
        ok &= all(a > 0 and b > 0 for a, b in res[:3])
        print("   %.3f로 고르면 기준 %s | 2022 ~ 2026 산 날 %d | %s" % (k, " ".join("%s:%.2f" % (y[2:], v) for y, v in th.items() if y >= "2022"), sum(d >= "20220101" for d in sel),
                                                              " ".join("%s %+.0f/%+.0f%%" % (c, a, b) for c, (a, b) in zip(SH, res))))
    print("   (결과는 비용을 0.027 / 0.04로 잡은 값, 70% 복리)")
    return ok


def v9_struct(P, R, days):
    SH = ("233740", "229200", "091160", "122630", "069500")
    pup = {d: P[d]["pup2"] for d in days}
    TH = {k: float(v) for k, v in jload(os.path.join(DATA, "recal.json"))["th"].items()}
    cands = [("pup2≥%.3g" % a, (lambda a: lambda d: pup[d] >= a)(a)) for a in RC.GRID]
    cands += [("pup2≥%.3g & 힘≥%.2f" % (a, g), (lambda a, g: lambda d: pup[d] >= a and (P[d].get("gap_diff") or 0) >= g)(a, g)) for a in RC.GRID for g in (-0.3, -0.132, 0.0, 0.13)]
    for key, nm in (("pup", "1부 비슷한 날"), ("pup_lr", "1부 로지스틱"), ("pup_gb", "1부 부스팅")):
        cands += [("%s≥%.3g" % (nm, a), (lambda a, key: lambda d: P[d].get(key) is not None and P[d][key] >= a)(a, key)) for a in RC.GRID]
    cands += [("매일", lambda d: True), ("안 함", lambda d: False)]
    mean = {d: stt.mean([R[c][d] for c in RC.BASKET if d in R[c]]) for d in days}
    years = sorted({d[:4] for d in days})
    chosen, sel = {}, []
    for k, y in enumerate(years):
        if k < RC.MIN_YEARS:
            continue
        tr = [d for d in days if d[:4] in years[:k]]
        best = max(cands, key=lambda c: round(sum(mean[d] for d in tr if c[1](d)), 9))
        chosen[y] = best[0]
        sel += [d for d in days if d[:4] == y and best[1](d)]
    cur = [d for d in days if d[:4] in TH and pup[d] >= TH[d[:4]]]
    print("   후보 %d가지 가운데 해마다 고른 틀: %s" % (len(cands), " · ".join("%s %s" % (y, v) for y, v in chosen.items())))
    for nm, s in (("틀까지 해마다 고름", sel), ("지금 보정 규칙", cur)):
        print("   %-12s 산 날 %d | %s" % (nm, sum(d >= "20220101" for d in s), " ".join("%s %+.1f%%" % (c, comp(s, R, c)) for c in SH)))
    print("   기준을 고르는 종목 묶음을 바꾸면(2022 ~ 2026, 70% 복리):")
    for nm, B in (("지금(코스닥 · 반도체 다섯)", RC.BASKET), ("233740 하나", ["233740"]), ("반도체 둘", ["091160", "091230"]), ("코스피 쪽 셋", ["122630", "069500", "102110"])):
        th = RC.pick(days, pup, R, B)
        s = [d for d in days if d[:4] in th and pup[d] >= th[d[:4]]]
        print("      %-22s 기준 %s | %s" % (nm, " ".join("%s:%.2f" % (y[2:], v) for y, v in th.items() if "2022" <= y <= "2026"), " ".join("%s %+.0f%%" % (c, comp(s, R, c)) for c in SH)))
    dy = sorted({d[:4] for d in set(sel) ^ set(cur)})
    print("   사는 날이 지금 규칙과 다른 해: %s" % (" ".join(dy) or "없음"))
    return not [y for y in dy if y >= "2022"]                              # 성적으로 말하는 기간은 2022년부터다


def main():
    ap = argparse.ArgumentParser(description="백테스트가 그날 뒤의 자료를 쓰지 않는지, 계산이 맞는지 검증한다")
    ap.add_argument("--cut", action="store_true", help="V1: 자료를 끊고 오를 가능성을 다시 계산(약 1분 30초)")
    ap.add_argument("--web", action="store_true", help="V3: 웹페이지 계산을 따로 짠 계산과 맞댐(헤드리스 크롬)")
    ap.add_argument("--only", default="", help="이것만: V1,V2,V2b,V3,V3s,V4,V5,V6,V9 (쉼표로. 나눠서 동시에 돌릴 때. V1은 --cut, V3 · V3s는 --web 없이도 된다)")
    a = ap.parse_args()
    only = {x for x in a.only.split(",") if x}
    P = jload(os.path.join(DATA, "pup_233740.json"))
    TH = {k: float(v) for k, v in jload(os.path.join(DATA, "recal.json"))["th"].items()}
    R = RC.day_returns(RC.SHOW, real=True)
    days = [d for d in sorted(P) if P[d].get("pup2") is not None and all(d in R[c] for c in ("233740", "229200"))]
    res = {}
    steps = [("V1 오를 가능성이 뒤의 자료를 쓰지 않는가", v1_cut, a.cut), ("V2 해마다의 기준이 뒤의 자료를 쓰지 않는가", lambda: v2_th(P, R, days), True),
             ("V2b 새 기본 규칙의 두 기준도 그런가", v2b_plan, True),
             ("V3 웹페이지 계산 = 따로 짠 계산", lambda: v3_web(P, TH), a.web),
             ("V3s 사팔사팔 웹 계산 = signal_sim", v3s_sapal, a.web), ("V4 자료", lambda: v4_data(P), True),
             ("V5 '잘 맞음' 등급이 뒤에도 통하는가", v5_grade, True), ("V6 늦게 사는 비용의 크기", lambda: v6_slip(P, days), True),
             ("V9 틀까지 해마다 고르면", lambda: v9_struct(P, R, days), True)]
    for name, fn, on in steps:
        if name.split()[0] not in only if only else not on:
            continue
        print("\n" + name)
        res[name] = fn()
    print("\n요약")
    for name, v in res.items():
        print("   %-34s %s" % (name, "건너뜀" if v is None else "통과" if v else "확인 필요"))


if __name__ == "__main__":
    main()
