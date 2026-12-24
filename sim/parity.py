#!/usr/bin/env python3
"""실시간 대 백테스트 일치 장부(팀 8 in-parity 초안, 주문 없음 · 키움에 붙지 않음 · 판정에 쓰지 않음).

그림자 매매가 실제 장중에 쓴 값(네 시가 · 오를 가능성 · 간격 · 기준 · 넣는 돈 · 밤 판정)을 장 뒤의 일봉 · 저장된 판단 값과 칸마다 맞대어
날마다 한 줄로 남긴다. live.shadow reconcile은 판정과 오를 가능성만 화면에 찍고 끝나지만, 여기서는
  · 어느 칸이 달랐는지(ETF 시가 · 지수 시가 · 전날 종가 · 오를 가능성 · 간격 · 넣는 돈 · 밤 판정 재료),
  · 그날이 기준 옆의 날이었는지(|오를 가능성 − a|, |간격 − g|),
  · 지난 날의 값이 나중에 바뀌었는지(판단 파일은 날마다 처음부터 다시 만든다 → 지난 실제 날을 날마다 다시 맞댄다)
를 collect/data/shadow/parity.json에 쌓고, 어긋난 날은 '!!' 줄로 알린다.

  python3 -m sim.parity                 그림자 매매 기록이 있는 모든 실제 날
  python3 -m sim.parity --day 20261223  하루만
  PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.parity --deep
                                        아침 준비 파일(fastpup_<날>.pkl)이 남아 있으면 그 재료 + 실시간의 네 시가로 다시 내서 실시간이 낸 값과 같은지,
                                        준비 파일의 간밤 값(미국 넷 · 환율)이 지금 파일(collect/data/long/)과 같은지도 본다
"""
import argparse
import bisect
import csv
import json
import os
import re
import statistics as stt
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sim import rethink as RT  # noqa: E402

DATA = os.path.join(ROOT, "collect", "data")
SH = os.path.join(DATA, "shadow")
OUT = os.path.join(SH, "parity.json")
DECIDE = ("233740", "122630")
IDX = {"kq": "KOSDAQ", "ks": "KOSPI"}
NEAR_A, NEAR_G = 0.01, 0.05              # 기준 옆으로 보는 거리(오를 가능성 · 간격)
TOL = {"pup2": 1e-4, "gap": 2e-3, "vol5": 2e-3, "w": 2e-3, "px": 0.5, "idx": 0.011, "kq5": 1e-6, "vix": 0.05}


def daily_of(code):
    """{날짜: (시, 고, 저, 종)} — live/shadow.py의 daily_of와 같은 순서(long/ 우선, 없으면 etf/)."""
    for path in (os.path.join(DATA, "long", code + ".csv"), os.path.join(DATA, "etf", code + ".csv")):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return {r["date"]: (float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])) for r in csv.DictReader(f)}
    return {}


def live_logs(day):
    """그날의 실시간 기록들(다시 켠 날은 여러 개). 시작한 순서로."""
    fs = [f for f in os.listdir(SH) if re.fullmatch(r"shadow_%s_live(_\d{6})?\.jsonl" % day, f)]
    return [os.path.join(SH, f) for f in sorted(fs)]              # "…_live.jsonl" < "…_live_HHMMSS.jsonl"


def read_live(day):
    """실시간 기록에서 판정에 쓴 값들을 뽑는다. 판정은 그날 처음 나온 것(그 뒤의 기록은 이미 산 뒤다)."""
    x = {"opens": {}, "idx": {}, "dec": None, "early": None, "ready": None, "w": {}, "night": None, "alerts": [], "logs": 0}
    for p in live_logs(day):
        x["logs"] += 1
        with open(p, encoding="utf-8", errors="replace") as f:    # 지우지 못한 반쪽 줄이 한글 글자 가운데서 끊겨 있어도 줄을 꺼내다 죽지 않게(검토 8)
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                k = r.get("kind")
                if k == "start" and (r.get("decider_ready") or {}).get("ready"):
                    x["ready"] = x["ready"] or r["decider_ready"]
                elif k == "prepare_retry" and (r.get("ready") or {}).get("ready"):
                    x["ready"] = x["ready"] or r["ready"]
                elif k == "open" and r.get("code") not in x["opens"]:
                    x["opens"][r["code"]] = {"px": r.get("price"), "t": r.get("t"), "src": r.get("source") or "첫 체결"}
                elif k == "index_open" and r.get("name") not in x["idx"]:
                    x["idx"][r["name"]] = {"px": r.get("open"), "t": r.get("t"), "src": r.get("source")}
                elif k == "decision" and x["dec"] is None:
                    x["dec"] = r
                elif k == "early_decision" and x["early"] is None:
                    x["early"] = r
                elif k == "virtual_order" and r.get("side") == "매수" and r.get("code") not in x["w"]:
                    x["w"][r["code"]] = r.get("weight")
                elif k == "book_order" and r.get("w") is not None:
                    x["w"].setdefault(r.get("code"), r["w"])
                elif k == "book_night" and x["night"] is None:
                    x["night"] = {"go": r.get("go"), "reason": r.get("reason"), "t": r.get("t")}
                elif k == "alert":
                    x["alerts"].append(r.get("msg"))
    return x


def night_end(day, KQ, VX):
    """백테스트의 밤 B 판정(종가 · long/VIX.csv). → (산다?, 지수 등락 %, 기준 %, VIX, VIX 날짜) 또는 None"""
    kd, vk = sorted(KQ), sorted(VX)
    if day not in KQ:
        return None
    j = kd.index(day)
    i = bisect.bisect_left(vk, day) - 1
    if j < 6 or i < 0:
        return None
    w = stt.mean((KQ[k][1] - KQ[k][2]) / KQ[k][0] * 100 for k in kd[j - 5:j])
    z = (KQ[day][3] / KQ[kd[j - 1]][3] - 1) * 100
    return (z < -0.8 * w and VX[vk[i]][3] >= 20, z, -0.8 * w, VX[vk[i]][3], vk[i], w, KQ[kd[j - 1]][3])


def check_day(day, P, plan, deep=False):
    L = read_live(day)
    row = {"day": day, "checked": time.strftime("%Y-%m-%d %H:%M"), "bad": [], "note": []}
    bad, note = row["bad"], row["note"]
    d = L["dec"]
    if not L["logs"]:
        return None
    if d is None or d.get("failed") or (d.get("pup2") is None and d.get("source") != "gap"):
        row["live"] = {"go": bool(d and d.get("go")), "failed": True, "reason": (d or {}).get("reason", "판정 기록 없음")}
        note.append("실시간이 판정하지 못함: %s" % row["live"]["reason"])
    else:
        row["live"] = {k: d.get(k) for k in ("go", "pup2", "gz", "a", "g", "source", "latency_s", "t")}
        row["live"]["gap"], row["live"]["vol5"] = (d.get("fast") or {}).get("gap", d.get("gap")), (d.get("fast") or {}).get("vol5", d.get("vol5"))
    # ① 네 시가 대 일봉
    row["opens"] = {}
    for c in sorted(set(L["opens"]) | set(DECIDE)):
        D = daily_of(c)
        lv = (L["opens"].get(c) or {}).get("px")
        row["opens"][c] = {"live": lv, "daily": D.get(day, (None,))[0], "src": (L["opens"].get(c) or {}).get("src")}
        if lv is not None and day in D and abs(lv - D[day][0]) > TOL["px"]:
            bad.append("%s 시가: 실시간 %s ≠ 일봉 %s" % (c, lv, D[day][0]))
    for n, name in IDX.items():
        D = daily_of(name)
        lv = (L["idx"].get(n) or {}).get("px")
        row["opens"][n] = {"live": lv, "daily": D.get(day, (None,))[0], "src": (L["idx"].get(n) or {}).get("src")}
        if lv is not None and day in D and abs(lv - D[day][0]) > TOL["idx"]:
            bad.append("%s 지수 시가: 실시간 %s(%s) ≠ 일봉 %s" % (name, lv, row["opens"][n]["src"], D[day][0]))
    if not all(day in daily_of(c) for c in DECIDE):
        note.append("그날 일봉이 아직 없음(장중이거나 ./daily.sh 전)")
    # ② 전날 종가(아침 준비) 대 일봉
    for k, v in ((L["ready"] or {}).get("base") or {}).items():
        D = daily_of(IDX.get(k, k))
        ks = sorted(q for q in D if q < day)
        if ks and (ks[-1] != v[0] or abs(D[ks[-1]][3] - v[1]) > (TOL["idx"] if k in IDX else TOL["px"])):
            bad.append("%s 전날 종가: 아침 준비 %s %s ≠ 일봉 %s %s" % (k, v[0], v[1], ks[-1], D[ks[-1]][3]))
    # ③ 판정 대 저장된 판단 값(지금의 pup 파일 · 지금의 기준)
    p, prm = P.get(day), plan.get(day[:4])
    if p and p.get("pup2") is not None and prm:
        gz = p["gap"] / p["vol5"] if p.get("vol5") else 0.0
        row["stored"] = {"go": RT.go_b(p, prm), "pup2": p["pup2"], "gz": round(gz, 3), "gap": p["gap"], "vol5": p["vol5"], "a": prm["a"], "g": prm["g"]}
        row["near"] = {"a": round(p["pup2"] - prm["a"], 4), "g": round(gz - prm["g"], 3),
                       "flag": bool((abs(p["pup2"] - prm["a"]) <= NEAR_A and gz < prm["g"]) or (abs(gz - prm["g"]) <= NEAR_G and p["pup2"] < prm["a"]))}
        lv = row["live"]
        if lv.get("pup2") is not None:
            for k in ("pup2", "gap", "vol5"):
                if lv.get(k) is not None and abs(lv[k] - p[k]) > TOL[k]:
                    bad.append("%s: 실시간 %s ≠ 장 뒤 %s(차 %+.4f)" % (k, lv[k], p[k], lv[k] - p[k]))
            for k in ("a", "g"):
                if lv.get(k) is not None and abs(lv[k] - prm[k]) > 1e-9:
                    bad.append("기준 %s: 실시간 %s ≠ 지금 파일 %s" % (k, lv[k], prm[k]))
        if bool(lv.get("go")) != row["stored"]["go"]:
            bad.append("판정이 갈림: 실시간 %s · 장 뒤 %s" % ("산다" if lv.get("go") else "쉰다", "산다" if row["stored"]["go"] else "쉰다"))
    elif d is not None and d.get("pup2") is not None:
        lv = row["live"]
        row["near"] = {"a": round(lv["pup2"] - lv["a"], 4), "g": round((lv.get("gz") or 0) - lv["g"], 3),
                       "flag": bool((abs(lv["pup2"] - lv["a"]) <= NEAR_A and (lv.get("gz") or 0) < lv["g"]) or (abs((lv.get("gz") or 0) - lv["g"]) <= NEAR_G and lv["pup2"] < lv["a"]))}
        note.append("저장된 판단 값이 아직 없음(장 뒤 study_dayup 전)")
    if (row.get("near") or {}).get("flag"):
        note.append("기준 옆의 날(오를 가능성 − a = %+.4f, 간격 − g = %+.3f)" % (row["near"]["a"], row["near"]["g"]))
    if L["early"] and L["early"].get("go") is not None and d is not None and d.get("pup2") is not None and bool(L["early"]["go"]) != bool(d.get("go")):
        note.append("일찍 판정(ETF로 지수 어림)은 %s였다(오를 가능성 %s) — 기록용" % ("산다" if L["early"]["go"] else "쉰다", L["early"].get("pup2")))
    # ④ 넣는 돈
    row["w"] = {}
    for c, w in L["w"].items():
        D = daily_of(c)
        W = RT.vol_weights([day], {k: v for k, v in D.items() if k < day}, live_open=1.0)[0]
        row["w"][c] = {"live": w, "daily": None if W is None else round(W, 4)}
        if w is not None and W is not None and abs(w - W) > TOL["w"]:
            bad.append("%s 넣는 돈의 비율: 실시간 %.3f ≠ 일봉으로 다시 %.3f(어제 일봉이 없이 돌았는지 본다)" % (c, w, W))
    # ⑤ 밤 B: 15:19 판정 대 종가 판정, 아침 준비의 재료 대 일봉
    KQ, VX = daily_of("KOSDAQ"), daily_of("VIX")
    ne, ln, nr = night_end(day, KQ, VX), L["night"], (L["ready"] or {}).get("night") or {}
    row["night"] = {"live": ln, "end": None if ne is None else {"go": ne[0], "z": round(ne[1], 3), "thr": round(ne[2], 3), "vix": round(ne[3], 2), "vix_day": ne[4]}, "prep": nr or None}
    if ne is not None and ln is not None and ln.get("go") is not None and bool(ln["go"]) != bool(ne[0]):
        bad.append("밤 B가 갈림: 15:19 판정 %s(%s) · 종가 판정 %s(코스닥 %+.2f%%, 기준 %.2f%%, VIX %.2f)" % ("산다" if ln["go"] else "안 산다", ln.get("reason"), "산다" if ne[0] else "안 산다", ne[1], ne[2], ne[3]))
    if ne is not None and ln is None and ne[0]:
        note.append("종가로는 밤 B인데 실시간 밤 판정 기록이 없음")
    if nr.get("vix") is not None:
        kd, vk = sorted(q for q in KQ if q < day), sorted(q for q in VX if q < day)
        if kd and vk:
            k5 = stt.mean((KQ[k][1] - KQ[k][2]) / KQ[k][0] * 100 for k in kd[-5:])
            if abs(k5 - nr["kq5"]) > TOL["kq5"] or abs(KQ[kd[-1]][3] - nr["kq_prev"]) > TOL["idx"]:
                bad.append("밤 판정 재료(코스닥): 아침 준비 폭 %.4f · 전날 종가 %s ≠ 일봉 %.4f · %s" % (nr["kq5"], nr["kq_prev"], k5, KQ[kd[-1]][3]))
            if vk[-1] == nr.get("vix_day") and (abs(VX[vk[-1]][3] - nr["vix"]) > TOL["vix"] or (VX[vk[-1]][3] >= 20) != (nr["vix"] >= 20)):
                bad.append("VIX %s: 아침 준비(네이버) %.2f ≠ long/VIX.csv(야후) %.2f%s" % (vk[-1], nr["vix"], VX[vk[-1]][3], " — 20을 사이에 두고 갈림" if (VX[vk[-1]][3] >= 20) != (nr["vix"] >= 20) else ""))
            elif vk[-1] != nr.get("vix_day"):
                note.append("VIX 날짜: 아침 준비 %s · long/VIX.csv %s(파일이 아직 간밤 줄을 받지 않음)" % (nr.get("vix_day"), vk[-1]))
    # ⑥ 아침에 판정 서버가 쓴 간밤 값(준비 줄의 inputs — patch/sim/fastpup.py.diff를 넣은 뒤의 날부터 있다) 대 지금 파일
    ins = (L["ready"] or {}).get("inputs")
    if ins:
        row["inputs"] = {"sha": ins.get("sha"), "made": ins.get("made")}
        inputs_check(day, ins["last"], bad, note)
    # ⑦ 아침 준비 파일로 다시(모델이 있어야 한다)
    if deep:
        deep_check(day, L, row, have_inputs=bool(ins))
    return row


def fx_file():
    p = os.path.join(DATA, "long", "USDKRW.csv")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return {r["date"]: float(r["c"]) for r in csv.DictReader(f)}


def inputs_check(day, last, bad, note):
    """last: {이름: [날짜, 시, 고, 저, 종]} · fx는 [날짜, 값]. 미국 값은 판정이 네이버, 파일이 야후라 종가만(0.02%, VIX 0.3%) 본다."""
    for n, name, tol in (("233740", "233740", 0), ("122630", "122630", 0), ("kq", "KOSDAQ", 0), ("ks", "KOSPI", 0),
                         ("nq", "NASDAQ", 0.0002), ("sox", "SOX", 0.0002), ("spx", "SPX", 0.0002), ("vix", "VIX", 0.003)):
        if n not in last:
            continue
        D, k = daily_of(name), last[n][0]
        ks = sorted(q for q in D if q < day)
        if not ks or ks[-1] < k:
            note.append("%s: 아침의 마지막 줄 %s이 지금 파일(%s까지)에 아직 없음" % (name, k, ks[-1] if ks else "없음"))
        elif ks[-1] > k:
            bad.append("%s: 아침에는 %s까지만 있었다(지금 파일은 %s까지) — 하루 옛 자료로 판정" % (name, k, ks[-1]))
        elif tol == 0 and any(abs(a - b) > 0.011 for a, b in zip(last[n][1:5], D[k])):
            bad.append("%s %s 줄: 아침 %s ≠ 지금 파일 %s" % (name, k, last[n][1:5], list(D[k])))
        elif tol and (abs(last[n][4] / D[k][3] - 1) > tol or (n == "vix" and (last[n][4] >= 20) != (D[k][3] >= 20))):
            bad.append("%s %s 종가: 아침(네이버) %.2f ≠ 지금 파일(야후) %.2f" % (name, k, last[n][4], D[k][3]))
    F = fx_file()
    if "fx" in last and F:
        k, v = last["fx"]
        ks = sorted(q for q in F if q < day)
        if ks and ks[-1] > k:
            bad.append("환율: 아침에는 %s까지만 있었다(지금 파일은 %s까지)" % (k, ks[-1]))
        elif k in F and abs(F[k] - v) > 0.05:
            (note if k == max(F) else bad).append("환율 %s: 아침 %.2f ≠ long/USDKRW.csv %.2f%s" % (k, v, F[k], "(파일의 마지막 줄은 저녁에 받은 값이라 다음 날 고쳐진다)" if k == max(F) else ""))


def deep_check(day, L, row, have_inputs=False):
    import pickle
    from sim import fastpup as FP
    bad, note, d = row["bad"], row["note"], L["dec"]
    path = FP.path_for(day)
    if not os.path.exists(path):
        note.append("아침 준비 파일이 없음")
        return
    made = os.path.getmtime(path)
    row["prep_made"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(made))
    if time.strftime("%Y%m%d%H%M", time.localtime(made)) > day + "0930":
        note.append("아침 준비 파일이 판정 뒤(%s)에 다시 만들어졌다 — 그날 아침의 재료는 남아 있지 않다" % row["prep_made"])
    prep = pickle.load(open(path, "rb"))
    if d is not None and d.get("pup2") is not None and all(k in L["opens"] for k in DECIDE) and (d.get("idx_open") or {}).get("kq"):
        q = FP.predict(prep, day, {DECIDE[0]: L["opens"][DECIDE[0]]["px"], DECIDE[1]: L["opens"][DECIDE[1]]["px"], "kq": d["idx_open"]["kq"], "ks": d["idx_open"]["ks"]})
        row["redo"] = {"pup2": q.get("pup2"), "gap": q.get("gap"), "vol5": q.get("vol5")}
        if q.get("pup2") is None or abs(q["pup2"] - d["pup2"]) > TOL["pup2"]:
            bad.append("아침 준비 파일 + 실시간의 네 시가로 다시 내면 %s(실시간은 %s)" % (q.get("pup2"), d["pup2"]))
    if have_inputs:                                              # 간밤 값은 실시간 기록의 inputs로 이미 봤다(준비 파일은 나중에 덮일 수 있다)
        return
    # 준비 파일의 간밤 값 대 지금 파일(미국은 네이버 대 야후라 종가만, 0.02% 넘게 다르면)
    for n, name in (("nq", "NASDAQ"), ("sox", "SOX"), ("spx", "SPX"), ("vix", "VIX"), ("kq", "KOSDAQ"), ("ks", "KOSPI")):
        S, D = prep["EXT"][n][0], daily_of(name)
        for k in [q for q in prep["EXT"][n][1] if q < day][-6:]:
            if k in D and abs(S[k][3] / D[k][3] - 1) > (0.003 if n == "vix" else 0.0002):
                bad.append("%s %s 종가: 아침 준비 %.2f ≠ 지금 파일 %.2f" % (name, k, S[k][3], D[k][3]))
        last = [q for q in prep["EXT"][n][1] if q < day][-1]
        if n in ("nq", "sox", "spx", "vix") and last not in D:
            note.append("%s %s 줄이 지금 파일에 아직 없음" % (name, last))
    F = fx_file()
    if F:
        for k in [q for q in prep["FXK"] if q < day][-6:]:
            if k in F and abs(prep["FX"][k] - F[k]) > 0.05:
                (note if k == max(F) else bad).append("환율 %s: 아침 준비 %.2f ≠ long/USDKRW.csv %.2f%s" % (k, prep["FX"][k], F[k], "(파일의 마지막 줄은 저녁에 받은 값이라 다음 날 고쳐진다)" if k == max(F) else ""))


def main():
    ap = argparse.ArgumentParser(description="실시간 대 백테스트 일치 장부(주문 없음)")
    ap.add_argument("--day")
    ap.add_argument("--deep", action="store_true", help="아침 준비 파일로 다시 낸다(numpy · scikit-learn 필요)")
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args()
    P = json.load(open(os.path.join(DATA, "pup_233740.json"), encoding="utf-8"))
    plan = RT.load_plan(DATA)
    days = [a.day] if a.day else sorted({m.group(1) for f in os.listdir(SH) for m in [re.match(r"shadow_(\d{8})_live", f)] if m})
    old = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    n_bad = 0
    for day in days:
        row = check_day(day, P, plan, a.deep)
        if row is None:
            continue
        prev = old.get(day)
        if prev and prev.get("stored") and row.get("stored") and (prev["stored"]["go"] != row["stored"]["go"] or abs(prev["stored"]["pup2"] - row["stored"]["pup2"]) > TOL["pup2"]):
            row["bad"].append("지난번 맞댄 뒤 저장된 값이 바뀜: 오를 가능성 %s → %s, 판정 %s → %s" % (prev["stored"]["pup2"], row["stored"]["pup2"], prev["stored"]["go"], row["stored"]["go"]))
        row["first_checked"] = (prev or {}).get("first_checked") or row["checked"]
        row["stored_first"] = (prev or {}).get("stored_first") or row.get("stored")
        old[day] = row
        lv, st_ = row.get("live") or {}, row.get("stored") or {}
        print("%s  실시간 %s(오를 가능성 %s · 간격 %s) | 장 뒤 %s(%s · %s) | %s" % (
            day, "산다" if lv.get("go") else "쉰다", lv.get("pup2"), lv.get("gz"), "-" if not st_ else ("산다" if st_["go"] else "쉰다"), st_.get("pup2"), st_.get("gz"),
            "어긋남 %d" % len(row["bad"]) if row["bad"] else "같음"))
        for m in row["bad"]:
            print("   !! " + m)
        for m in row["note"]:
            print("      " + m)
        n_bad += bool(row["bad"])
    if not a.no_save:
        tmp = OUT + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False, indent=1)
        os.replace(tmp, OUT)
    print("일치 장부: %d일 가운데 어긋난 날 %d%s" % (len(days), n_bad, "" if a.no_save else " → " + OUT))
    return n_bad


if __name__ == "__main__":
    main()
