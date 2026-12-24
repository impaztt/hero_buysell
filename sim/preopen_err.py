#!/usr/bin/env python3
"""9시 전 예상체결가의 오차와 실제 '9시 1분 비용'을 날마다 잰다(§4-60, 팀 7의 R8 · R9를 새 날로 가리는 재료) — 주문 없음.

그림자 매매가 받아 둔 원본(collect/data/shadow/live_record_<날>.jsonl)만 읽는다. 판정 · 가상 주문에는 쓰지 않는다.

  P(t)        장 시작 30초 · 10초 · 1초 전에 마지막으로 받은 예상체결가(0H)와 그 값의 나이(초)
  O, t_open   그 종목의 첫 체결(시가 단일가)과 장 시작 뒤 몇 초에 찍혔나
  e(t)        (P(t) ÷ O − 1) × 100 (%)와 호가 칸 수
  지수 어림    229200 · 122630의 P(10초 전)로 어림한 지수 시가(live/shadow.py의 EST 식) ÷ 실제 첫 지수 값 − 1
  9시 1분 비용  판정 순간 · 그 5초 뒤 · 30초 뒤, 장 시작 30초 · 60초 뒤의 매도 1호가 ÷ O − 1. 가정(0.027 × 5일 폭 + 반 칸)과 견줌
  --judge     P(10초 전)만으로 9시 전에 판정했다면(지금 모델 + 지수는 ETF 어림) → 실제 판정과 같은가, 확실한 날인가 띠 안인가(a ± 0.04 · g ± 0.2)
              그날의 준비 파일(fastpup_<날>.pkl)이 있어야 하고 numpy · scikit-learn이 필요하다.

20일이 쌓였을 때의 판정 식은 자료가 쌓이기 전에(12-23 하루만 본 채) docs/handoff.md §4-60에 R8b로 못박아 두었다(RULE).
이 프로그램은 재기만 하고 판정하지 않는다: 오차의 크기(RMS) 하나로는 가를 수 없다(반 칸만 낮게 치우쳐도 지고, 문턱을 정하는 것은 ETF가 아니라 지수 시가의 오차다 — 팀 7 반박 검증).
새 날의 손익으로는 판단하지 않는다(20일에 사는 날은 약 3일).

  python3 -m sim.preopen_err                 받아 둔 모든 날을 다시 재고 쌓인 요약을 낸다
  python3 -m sim.preopen_err --day 20261223  하루만
  PYTHONPATH=. uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.preopen_err --judge
"""
import argparse
import glob
import json
import math
import os
import pickle
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SH = os.path.join(ROOT, "collect", "data", "shadow")
OUT = os.path.join(SH, "preopen_err.json")
CODES = ("233740", "122630", "229200", "069500")
USED = ("233740", "122630", "229200")                          # 본 판정(team7/c-preopen/s2_sim.py)이 읽는 세 종목. 코스닥 지수 어림(EST)이 229200의 예상체결가를 쓴다
INDEX = {"101": "kq", "001": "ks"}
EST = {"kq": ("229200", 0.746), "ks": ("122630", 0.463)}       # live/shadow.py와 같은 값(지수 간격 ≈ 배수 × ETF 간격)
MARKS = (30, 10, 1)                                            # 장 시작 몇 초 전
SLIP_K = 0.027                                                 # 가정한 9시 1분 비용 = SLIP_K × 5일 폭 + 반 칸(sim/recal.py)
BAND = (0.04, 0.2)                                             # R8b의 띠(§4-60에 못박음): 오를 가능성 a ± 0.04, 간격 g ± 0.2
RULE = {"need_days": 20, "more_days": 40, "bias_floor": -0.05}   # R8b(§4-60): 20일 뒤에 본 판정. 치우침(평균 − 2 × 표준오차)이 −0.05%(반 칸)보다 위여야 하고, 못 가리면 40일까지


def sec(hms):
    return int(hms[:2]) * 3600 + int(hms[2:4]) * 60 + int(hms[4:6])


def tick(p):
    return 1 if p < 2000 else 5


def num(v):
    """키움 값('+4495', '--524', ' 91112') → 크기(부호 없는 수). 못 읽으면 None."""
    try:
        return abs(float(str(v).replace("+", "").replace("--", "-").strip()))
    except (TypeError, ValueError):
        return None


def signed(v):
    try:
        s = str(v).strip().replace("--", "-")
        return float(s.replace("+", ""))
    except (TypeError, ValueError):
        return None


def read(day):
    """원본 한 날 → {"oh": {종목: [(초, 값, 수량)]}, "tr": {종목: [(초, 값, 매도호가, 시가 칸)]}, "ix": {이름: [(초, 값, 전일비)]}, "sched": 장 시작 초, "prev": {종목: 전날 종가}}"""
    p = os.path.join(SH, "live_record_%s.jsonl" % day)
    R = {"oh": {c: [] for c in CODES}, "tr": {c: [] for c in CODES}, "ix": {n: [] for n in INDEX.values()}, "sched": None, "prev": {}}
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8", errors="replace") as f:
        for l in f:
            if '"0H"' not in l and '"0B"' not in l and '"0J"' not in l and '"0s"' not in l:
                continue
            try:
                e = json.loads(l)
            except ValueError:
                continue
            for x in e.get("data") or []:
                ty, v, item = x.get("type"), x.get("values") or {}, str(x.get("item") or "")[:6]
                t = str(v.get("20") or "")
                if len(t) != 6 or not t.isdigit():
                    continue
                if ty == "0s":
                    if str(v.get("215")) == "3" and R["sched"] is None:
                        R["sched"] = sec(t)
                elif ty == "0H" and item in R["oh"]:
                    px = num(v.get("10"))
                    if px:
                        R["oh"][item].append((sec(t), px, num(v.get("13")) or 0))
                        ch = signed(v.get("11"))
                        if ch is not None and item not in R["prev"]:
                            R["prev"][item] = px - ch
                elif ty == "0B" and item in R["tr"]:
                    px = num(v.get("10"))
                    if px and str(v.get("290") or "") not in ("1", "3"):       # 장 전 · 장 뒤 시간외(290 = 1 · 3)는 시가가 아니다. 늦게 여는 날에는 장 전 시간외가 09:30 ~ 09:40에 온다(팀 8 rollover)
                        R["tr"][item].append((sec(t), px, num(v.get("27")), num(v.get("16"))))
                        ch = signed(v.get("11"))
                        if ch is not None and item not in R["prev"]:
                            R["prev"][item] = px - ch
                elif ty == "0J" and item in INDEX:
                    px, ch = num(v.get("10")), signed(v.get("11"))
                    if px:
                        R["ix"][INDEX[item]].append((sec(t), px, ch, num(v.get("16"))))
    return R


def shadow_logs(day, sh=None):
    """그날의 그림자 매매 기록들(이름순 = 뜬 순서). 장중에 죽어 다시 뜬 날에는 shadow_<날>_live_<시분초>.jsonl 이 더 있다."""
    sh = SH if sh is None else sh
    try:
        names = sorted(os.listdir(sh))
    except OSError:
        return []
    head = "shadow_%s_live" % day
    return [os.path.join(sh, x) for x in names
            if x == head + ".jsonl" or (x.startswith(head + "_") and x.endswith(".jsonl") and len(x) == len(head) + 13 and x[len(head) + 1:-6].isdigit())]


def _real(e):
    """진짜 판정 줄인가('판정 못 함 → 쉰다' · 오류 줄이 아닌가)."""
    r = e.get("reason") or ""
    return e.get("go") is not None and not e.get("failed") and "판정 못 함" not in r and "체결이 하나도" not in r


def shadow_log(day, sh=None):
    """그림자 매매 기록에서 판정 · 일찍 판정 줄. 기록이 여럿인 날(다시 뜬 날)은 먼저 나온 것을 쓴다:
    뒤에 뜬 프로세스가 시가 칸으로 다시 한 판정이 아니라 그날 실제로 따른 판정이다. 다만 '판정 못 함'은 뒤에 나온 진짜 판정으로 바꾼다."""
    out = {}
    for p in shadow_logs(day, sh):
        with open(p, encoding="utf-8", errors="replace") as f:
            for l in f:
                try:
                    e = json.loads(l)
                except ValueError:
                    continue
                k = e.get("kind")
                if k in ("decision", "early_decision") and (k not in out or (not _real(out[k]) and _real(e))):
                    out[k] = e
    return out


def daily_open(code, day):
    """일봉 파일의 그날 시가(체결을 받지 않는 종목 · 늦게 붙은 날에 쓴다). 장 뒤 daily.sh가 받은 뒤에만 있다."""
    p = os.path.join(ROOT, "collect", "data", "etf", code + ".csv")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        for l in f:
            if l.startswith(day):
                try:
                    return float(l.split(",")[1]) or None
                except (IndexError, ValueError):
                    return None
    return None


def last_before(rows, t):
    """rows = [(초, …)] 시각 순 → t 이하의 마지막 줄."""
    hit = None
    for r in rows:
        if r[0] > t:
            break
        hit = r
    return hit


def sched_of(day, R):
    """장 시작 시각(초). 장 시작 알림(0s 215=3)이 있으면 그 값, 없으면(늦게 붙은 날) 달력으로 — 그림자 매매의 session_shift와 같은 식.
    첫 체결 시각으로 어림하지 않는다(9시에 연 날인데 10시쯤 붙으면 '10시에 연 날'이 되어 늦게 붙은 표시와 비용이 틀린다)."""
    if R["sched"]:
        return R["sched"]
    first = min((v[0][0] for v in R["tr"].values() if v), default=None)
    if first is None or first < 10 * 3600 - 300:                # 09:55 앞에 체결이 있으면 9시에 연 날(그림자 매매의 가름과 같다)
        return 9 * 3600
    if any(10 * 3600 - 600 <= x[0] < 10 * 3600 for v in R["oh"].values() for x in v):
        return 10 * 3600                                        # 9시 50분대의 예상체결가가 있으면 10시에 여는 날
    try:
        from live import shadow as SD
        prev = max((d for d in SD.daily_of("233740") if d < day), default=None)
        return 9 * 3600 + SD.session_shift(day, prev)[0]
    except Exception:
        return 10 * 3600 if first >= 10 * 3600 - 5 else 9 * 3600


def measure(day, judge=False):
    R = read(day)
    if R is None:
        return None
    if not any(R["oh"].values()) and not any(R["tr"].values()) and not any(R["ix"].values()):
        return None                                             # 아무 시세도 오지 않은 날(휴장일에 자동 실행된 기록)은 '원본 N일'에 넣지 않는다(팀 8 rollover)
    sched = sched_of(day, R)                                    # 늦게 여는 날(수능일 · 새해 첫날)은 10시
    row = {"day": day, "sched": "%02d:%02d:%02d" % (sched // 3600, sched % 3600 // 60, sched % 60), "codes": {}, "idx": {}, "cost": {}}
    for c in CODES:
        oh = [x for x in R["oh"][c] if x[0] <= sched + 40]
        tr = [x for x in R["tr"][c] if x[0] >= sched]
        d = {"n0h": len([x for x in oh if x[0] < sched]), "prev": R["prev"].get(c)}
        if oh:
            d["first0h"] = oh[0][0] - sched
        if tr:
            d["open"], d["t_open"] = tr[0][3] or tr[0][1], tr[0][0] - sched
            if d["t_open"] > 120:                               # 늦게 붙은 날: 시가 값은 맞지만 찍힌 때는 모른다
                d["late"] = True
        else:
            o = daily_open(c, day)
            if o:
                d["open"], d["open_src"] = o, "일봉"
        for m in MARKS:
            h = last_before(oh, sched - m)
            if h and h[0] >= sched - 660:                       # 예상체결가는 장 시작 앞 10분에만 나온다. 그보다 옛 값은 쓰지 않는다
                d["p%d" % m], d["age%d" % m], d["q%d" % m] = h[1], sched - m - h[0], h[2]
                if d.get("open"):
                    d["e%d" % m] = round((h[1] / d["open"] - 1) * 100, 4)
                    d["k%d" % m] = round((h[1] - d["open"]) / tick(d["open"]), 1)
        row["codes"][c] = d
    for name, (c, k) in EST.items():
        ix = [x for x in R["ix"][name] if x[0] >= sched]
        d, cd = {}, row["codes"][c]
        if ix:
            d["open"], d["t_open"] = ix[0][3] or ix[0][1], ix[0][0] - sched
            if ix[0][2] is not None:
                d["prev"] = round(ix[0][1] - ix[0][2], 2)
        if d.get("prev") and cd.get("prev") and cd.get("p10"):
            d["est10"] = round(d["prev"] * math.exp(k * math.log(cd["p10"] / cd["prev"])), 2)
            if d.get("open"):
                d["err10"] = round((d["est10"] / d["open"] - 1) * 100, 4)
        if d.get("prev") and cd.get("prev") and cd.get("open") and d.get("open"):        # 실제 ETF 시가로 어림했을 때(그림자 매매의 '일찍 판정'이 쓰는 값)
            d["err_open"] = round((d["prev"] * math.exp(k * math.log(cd["open"] / cd["prev"])) / d["open"] - 1) * 100, 4)
        row["idx"][name] = d
    L = shadow_log(day)
    dec, early = L.get("decision"), L.get("early_decision")
    t_dec = None
    if dec:
        t_dec = sec(dec["t"].replace(":", "")) if dec.get("t") else None
        row["dec"] = {k: dec.get(k) for k in ("go", "pup2", "gz", "a", "g", "latency_s")}
        row["dec"]["t"] = dec.get("t")
        row["dec"]["vol5"] = (dec.get("fast") or {}).get("vol5") or dec.get("vol5")
    if early and "go" in early:
        row["early"] = {k: early.get(k) for k in ("go", "pup2", "gz", "sure", "at")}
    vol5 = (row.get("dec") or {}).get("vol5")
    for c in ("233740", "229200"):
        cd, tr = row["codes"][c], [x for x in R["tr"][c] if x[0] >= sched and x[2]]
        if not cd.get("open") or not tr or cd.get("late"):
            continue
        d = {}
        for nm, t in (("dec", t_dec), ("dec5", t_dec and t_dec + 5), ("dec30", t_dec and t_dec + 30), ("s30", sched + 30), ("s60", sched + 60)):
            h = t and last_before(tr, t)
            if h and t - h[0] <= 20:                            # 20초 넘게 값이 없으면(끊김) 비워 둔다
                d[nm] = round((h[2] / cd["open"] - 1) * 100, 4)
        if vol5 and c == "233740":
            d["assumed"] = round(SLIP_K * vol5 + tick(cd["open"]) / 2 / cd["open"] * 100, 4)
        row["cost"][c] = d
    if judge and dec and dec.get("a") is not None:
        row["judge"] = _judge(day, row, dec)
    return row


def clear(pup2, gz, a, g):
    """9시 전 값으로 본 그날: "buy"(확실히 삼) · "rest"(확실히 쉼) · "wait"(띠 안 → 9시 뒤 실제 값으로 판정). 팀 7 c-preopen의 '섞은 방식'과 같은 식.
    확실히 삼 = pup2 ≥ a + 0.04 또는 gz ≥ g + 0.2. 확실히 쉼 = pup2 < a − 0.04 그리고 gz < g − 0.2. g를 안 쓰는 해(g ≥ 90)는 pup2만 본다."""
    has_g = g is not None and g < 90 and gz is not None
    if pup2 >= a + BAND[0] or (has_g and gz >= g + BAND[1]):
        return "buy"
    if pup2 < a - BAND[0] and (not has_g or gz < g - BAND[1]):
        return "rest"
    return "wait"


def _judge(day, row, dec):
    """P(10초 전)만으로 9시 전에 판정했다면. 실패하면 까닭만."""
    p = os.path.join(SH, "fastpup_%s.pkl" % day)
    if not os.path.exists(p):
        return {"why": "준비 파일 없음"}
    need = {"233740": row["codes"]["233740"].get("p10"), "122630": row["codes"]["122630"].get("p10"),
            "kq": row["idx"]["kq"].get("est10"), "ks": row["idx"]["ks"].get("est10")}
    if not all(need.values()):
        return {"why": "10초 전 예상체결가가 없음"}
    try:
        from sim import fastpup
        with open(p, "rb") as f:
            prep = pickle.load(f)
        r = fastpup.predict(prep, day, need)
    except Exception as e:
        return {"why": "%s: %s" % (type(e).__name__, str(e)[:80])}
    if r.get("pup2") is None:
        return {"why": r.get("why") or "값을 못 냄"}
    a, g = dec["a"], dec["g"]
    gz = r["gap"] / r["vol5"] if r.get("vol5") else None
    go = r["pup2"] >= a or (g is not None and g < 90 and gz is not None and gz >= g)
    c = clear(r["pup2"], gz, a, g)
    return {"go": bool(go), "pup2": r["pup2"], "gz": gz and round(gz, 3), "clear": c, "band": c == "wait", "same": bool(go) == bool(dec.get("go"))}


def rms(v):
    return math.sqrt(sum(x * x for x in v) / len(v)) if v else None


def se(v):
    """평균의 표준오차. 두 개가 안 되면 None."""
    return st.stdev(v) / math.sqrt(len(v)) if len(v) >= 2 else None


def good_days(rows, limit=None):
    """등록한 판정(§4-60 R8b)에 드는 날: 10초 전 예상체결가의 오차가 본 판정이 읽는 세 종목(USED) 모두 있는 날. limit이 있으면 앞에서부터 그만큼만."""
    g = [d for d in sorted(rows) if all(rows[d]["codes"][c].get("e10") is not None for c in USED)]
    return g if limit is None else g[:limit]


def summary(rows):
    """쌓인 날들의 요약(문장 줄 목록)과 빠른 가름."""
    out, days = [], sorted(rows)
    good = good_days(rows)
    out.append("9시 전 예상체결가: 원본 %d일 · 10초 전 값이 있는 날 %d일(%s ~ %s)" % (len(days), len(good), good[0] if good else "-", good[-1] if good else "-"))
    for c in CODES:
        for m in MARKS:
            v = [rows[d]["codes"][c]["e%d" % m] for d in days if rows[d]["codes"][c].get("e%d" % m) is not None]
            if v:
                out.append("  %s %2d초 전: %d일 · 치우침 %+.3f%%%s · RMS %.3f%% · |오차| 가운데 %.3f%% · 가장 큼 %.3f%%" % (
                    c, m, len(v), st.mean(v), "" if se(v) is None else "(±%.3f)" % se(v), rms(v), st.median(abs(x) for x in v), max(abs(x) for x in v)))
    for n in ("kq", "ks"):
        v = [rows[d]["idx"][n]["err10"] for d in days if rows[d]["idx"][n].get("err10") is not None]
        w = [rows[d]["idx"][n]["err_open"] for d in days if rows[d]["idx"][n].get("err_open") is not None]
        if v or w:
            out.append("  지수 시가 어림(%s, 문턱을 정하는 쪽): 10초 전 예상값으로 %s · 실제 ETF 시가로 RMS %s(%d일)" % (
                {"kq": "코스닥", "ks": "코스피"}[n], "-" if not v else "치우침 %+.3f%% · RMS %.3f%%(%d일)" % (st.mean(v), rms(v), len(v)), "-" if not w else "%.3f%%" % rms(w), len(w)))
    t = [rows[d]["codes"]["233740"]["t_open"] for d in days if rows[d]["codes"]["233740"].get("t_open") is not None and not rows[d]["codes"]["233740"].get("late")]
    if t:
        out.append("  233740 시가가 찍힌 때: 장 시작 뒤 %d ~ %d초(가운데 %d초) · 60초 넘은 날 %d일(그런 날은 9시 전 주문이 늦게 체결된다)" % (min(t), max(t), st.median(t), sum(x > 60 for x in t)))
    for buy in (True, False):
        ds = [d for d in days if (rows[d].get("dec") or {}).get("go") is buy and rows[d]["cost"].get("233740")]
        for nm, lab in (("dec5", "판정 5초 뒤"), ("s30", "시작 30초 뒤"), ("s60", "시작 60초 뒤")):
            v = [rows[d]["cost"]["233740"][nm] for d in ds if rows[d]["cost"]["233740"].get(nm) is not None]
            a = [rows[d]["cost"]["233740"]["assumed"] for d in ds if rows[d]["cost"]["233740"].get(nm) is not None and rows[d]["cost"]["233740"].get("assumed") is not None]
            if v:
                out.append("  9시 1분 비용(233740, %s, %s): %d일 평균 %+.3f%%%s" % ("사는 날" if buy else "쉬는 날", lab, len(v), st.mean(v), "" if len(a) != len(v) else " · 가정 %.3f%%" % st.mean(a)))
    J = [rows[d]["judge"] for d in days if "same" in (rows[d].get("judge") or {})]
    if J:
        out.append("  9시 전에 판정했다면(지금 모델 + 지수는 ETF 어림): %d일 가운데 실제 판정과 같음 %d일 · 띠 밖 %d일(그 가운데 다름 %d일)" % (
            len(J), sum(x["same"] for x in J), sum(not x["band"] for x in J), sum(not x["band"] and not x["same"] for x in J)))
    E = [rows[d].get("early") for d in days if rows[d].get("early") and rows[d].get("dec")]
    if E:
        same = sum(bool(rows[d]["early"]["go"]) == bool(rows[d]["dec"]["go"]) for d in days if rows[d].get("early") and rows[d].get("dec"))
        out.append("  그림자 매매의 '일찍 판정'(ETF 시가로 지수 어림): %d일 가운데 실제 판정과 같음 %d일" % (len(E), same))
    need, more, floor = RULE["need_days"], RULE["more_days"], RULE["bias_floor"]
    if len(good) < need:
        out.append("  등록한 판정(§4-60 R8b)까지: %d / %d일. 그 전에는 재기만 한다(오차의 크기 하나로 가르지 않는다)" % (len(good), need))
        return out

    def bias(ds):
        b = [rows[d]["codes"]["233740"]["e10"] for d in ds]
        return st.mean(b), st.mean(b) - 2 * se(b)
    first = good[:need]                                         # 등록: '첫 20거래일'. 그 뒤에 쌓인 날은 본 판정에 넣지 않는다
    m, lo = bias(first)
    line = "  %d일이 쌓였다(첫 %d일 %s ~ %s) → §4-60 R8b의 식으로 본 판정을 돌릴 때다(이 %d일의 오차를 2022 ~ 2026년에 다시 넣기). 233740 치우침 %+.3f%%, 평균 − 2 × 표준오차 %+.3f%% %s %.2f%%" % (
        need, need, first[0], first[-1], need, m, lo, ">" if lo > floor else "≤", floor)
    if lo <= floor and len(good) < more:
        line += " → 치우침을 못 가렸다. %d일까지 더 쌓는다(지금 %d일. 그 사이 ① ~ ⑤는 다시 보지 않는다)" % (more, len(good))
    elif lo <= floor:
        m2, lo2 = bias(good[:more])
        line += " → 첫 %d일로 다시: 치우침 %+.3f%%, 평균 − 2 × 표준오차 %+.3f%% %s %.2f%%" % (more, m2, lo2, ">" if lo2 > floor else "≤", floor)
    out.append(line)
    return out


def table(rows, path):
    """본 판정이 읽는 표(팀 7 c-preopen의 R8_ERRFILE 모양): day,e233740,e122630,e229200,e069500 (%, 10초 전 예상체결가 ÷ 시가 − 1).
    요약이 '20일'로 세는 날과 같은 날(good_days), 등록한 대로 첫 20일만 적는다. 본 판정이 읽지 않는 069500은 값이 없으면 비워 둔다."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("day," + ",".join("e" + c for c in CODES) + "\n")
        for d in good_days(rows, RULE["need_days"]):
            v = [rows[d]["codes"][c].get("e10") for c in CODES]
            f.write(d + "," + ",".join("" if x is None else "%.4f" % x for x in v) + "\n")
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description="9시 전 예상체결가의 오차와 실제 9시 1분 비용(주문 없음)")
    ap.add_argument("--day", help="하루만 다시 잰다(기본: 받아 둔 모든 날)")
    ap.add_argument("--judge", action="store_true", help="10초 전 값으로 9시 전에 판정했다면도 낸다(numpy · scikit-learn 필요)")
    a = ap.parse_args()
    rows = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as f:
                rows = json.load(f)
        except ValueError:
            rows = {}
    days = [a.day] if a.day else sorted(os.path.basename(p)[12:20] for p in glob.glob(os.path.join(SH, "live_record_2*.jsonl")))
    for d in days:
        r = measure(d, a.judge)
        if r is None:
            continue
        old = (rows.get(d) or {}).get("judge")
        if old and (not a.judge or ("same" in old and "same" not in (r.get("judge") or {"why": ""}))):
            r["judge"] = old                                    # 판정 칸은 --judge로 돌린 값을 지우지 않는다(다시 돌린 것이 실패했을 때도: 준비 파일 없음 · numpy 없음)
        rows[d] = r
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    os.replace(tmp, OUT)
    table(rows, os.path.join(SH, "preopen_err.csv"))
    for d in days[-3:]:
        r = rows.get(d)
        if not r:
            continue
        c = r["codes"]["233740"]
        print("%s 233740: 예상체결가 %s개 · 10초 전 %s → 시가 %s(%s초 뒤) · 오차 %s%s%s" % (
            d, c.get("n0h"), "-" if c.get("p10") is None else format(c["p10"], ",.0f"), "-" if c.get("open") is None else format(c["open"], ",.0f"), "늦게 붙음, ?" if c.get("late") else c.get("t_open", "-"),
            "-" if c.get("e10") is None else "%+.3f%%(%+.0f칸)" % (c["e10"], c["k10"]),
            "" if not r.get("dec") else " · 판정 %s(%s)" % ("산다" if r["dec"]["go"] else "쉰다", r["dec"].get("t")),
            "" if "same" not in (r.get("judge") or {}) else " · 9시 전에 판정했다면 %s%s" % ("산다" if r["judge"]["go"] else "쉰다", "" if r["judge"]["same"] else "(다름)")))
    for l in summary(rows):
        print(l)


if __name__ == "__main__":
    main()
