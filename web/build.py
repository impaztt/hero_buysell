#!/usr/bin/env python3
"""종목과 날짜를 골라 보는 웹페이지를 만든다(§4-24). 나만 보는 용도다: 만든 것(web/out/)은 저장소에 올리지 않는다.

  python -m web.build              collect/data의 자료 → web/out/index.html(브라우저로 바로 연다), web/out/data/*.js
  python -m web.build --open       만들고 나서 연다(macOS)
  python -m web.build --shadow     그림자 매매 자료(data/sh.js)와 틀만 다시(몇 초)

들어가는 자료
  collect/data/pup_233740.json     그날의 판단(오를 확률, 밤사이 간격) — sim/study_dayup.py
  collect/data/etf/                상장 ETF 목록과 일봉 — collect/naver_etf.py
  collect/data/kiwoom_min_<종목>.csv   하루 가격 그림에 쓰는 1분봉. web/watchlist.json의 관심 종목 가운데 받아 둔 것만 들어간다
  collect/data/today.json          오늘 장중의 값 — collect/naver_today.py(./morning.sh). 있으면 '오늘(장중)'이 같이 나온다

오늘(장중): 오를 확률 파일의 마지막 날에 아직 일봉이 없으면 그날을 '끝나지 않은 오늘'로 본다. 판단(한다 / 쉰다)과 그때까지의 값(시가 · 지금 값)만 보여 주고,
합계 · 쌓인 손익 · 돈 계산에는 넣지 않는다. 장이 끝난 뒤 ./daily.sh로 일봉을 받으면 보통 날이 된다.

화면(§4-32): 대시보드 / 종목(카드 · 목록) / 종목 상세. 맨 위 첫 줄은 계좌(퇴직연금 / 일반), 둘째 줄은 화면과 조건(기간 · 방식 · 돈)이며 조건은 모든 화면에 같이 적용된다.
  대시보드   작은 상태 카드 넷(판정 · 오를 가능성 · 힘 비교 · 내 종목 오늘) → 가운데 ★ 내 종목 성과(기간 단추, 숫자 칸, 가진 돈 · 판정 띠 · 그날 손익 · 줄어든 폭 그림)
             → 내 종목 오늘(시가에 몇 주씩) · 더 나아질 수 있는 것(다른 방식 · 남는 30% CD · 넣는 비율을 실제로 돌려 비교, 누르면 적용) → 내 종목별 성과 → 달별 수익률(§4-33)
  종목       찾기(띄어쓰기 · 대소문자 무시, 낱말 여러 개) · 구분 · 거래량 · ★만 · 순서, 카드(작은 그림 · 이 방식 · 줄어든 폭 · 오늘) 또는 목록. 누르면 상세, ☆로 내 종목 담기
  종목 상세  ◀ ▶와 찾기 칸으로 다른 종목. 숫자 칸, '가격과 들어간 날'(가격 · 판정 띠 · 그날 손익 막대 · 가진 돈을 한 가로축에, 범위 3개월 · 6개월 · 1년 · 전체), 누른 날의 카드(1분 그림), 달별 수익률, 날짜별 기록
오른쪽 종목 칸(넓은 화면에서 맨 위 아래에 붙고 그 안에서만 넘김, 좁은 화면에서는 본문 아래): 오늘의 판정, ★ 내 종목, 모든 종목 띠(이름 · 작은 그림 · 이 방식 · 오늘 · ☆),
  찾기 · 순서(잘 맞은 · 수익률 · 오늘 오른 · 거래 많은) · 거래량, 끝까지 넘기면 40개씩 더. 누르면 그 종목 상세. '종목' 화면에서는 숨긴다.
★ 내 종목(계좌마다 10개까지)과 조건은 브라우저(localStorage)에만 저장한다. 상세 · 대시보드의 돈 계산(sim)은 주 단위로 하고 sim/capital.py와 같은 값이 나오는지 맞춰 봤다. 카드 · 목록은 빠른 계산(quick, 주 단위 무시)이다.
퇴직연금 계좌는 이름으로 어림한 퇴직연금 가능 종목만, 주식형은 70%까지, 세금 없음. 남는 돈(1 − 넣는 비율)은 현금 또는 CD금리 ETF(459580, 날마다의 종가 등락, 수수료는 처음 한 번)로 둘 수 있다. 일반 계좌는 인버스를 뺀 모든 ETF, 해외 · 채권 · 원자재 · 기타형은 이익의 15.4%(어림).
화면의 이름: cal 보정(기본), calcap 보정 + 손실 막기, now 예전 조건. 전의 화면 틀은 web/template_v1.html(탭 여섯 개) · web/template_v2.html(보고서 형식)에 남겨 두었다(만들 때 쓰지 않는다).
규칙 셋(§4-35): cal 보정(오를 확률 ≥ 그해 기준, 해마다 sim/recal.py가 앞의 해들로 고름), calcap 보정 + 하루 손실 한도, now 예전 조건(0.434 + 힘 비교, 비교용).
만든 web/out/artifact.html과 data 폴더는 비공개 그림으로 올릴 때 쓴다(index.html로 올린다).
"""
import base64
import datetime
import json
import os
import struct
import subprocess
import sys

from sim import etf_scan as ES
from sim.capital import cap_series, capped, live_row, tier, weights  # noqa: F401 (capped · tier는 시험에서도 쓴다)
from sim import hold as H
from sim import lab as L
from sim import ride as RD
from sim import rsi_dip as DP
from sim import rethink as RT

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
CHUNK = 30


def p16(a):
    return base64.b64encode(struct.pack("<%dh" % len(a), *[(-32768 if v is None else max(-32767, min(32767, round(v * 100)))) for v in a])).decode()


def p24(a):
    b = bytearray()
    for v in a:
        n = 0 if v is None else max(0, min(0xFFFFFF, int(round(v))))
        b += bytes((n & 255, (n >> 8) & 255, (n >> 16) & 255))
    return base64.b64encode(bytes(b)).decode()


def dec24_for_test(b64):
    """p24를 되돌린다(시험용)."""
    raw = base64.b64decode(b64)
    return [raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16) for i in range(0, len(raw), 3)]


def p8(a):
    """0 ~ 2.55를 0.01 단위 1바이트로(늦게 사는 비용 %). 없는 날은 0."""
    return base64.b64encode(bytes(0 if v is None else max(0, min(255, round(v * 100))) for v in a)).decode()


def slip_series(days, daily, k=None, live_open=None):
    """날마다 '판정을 보고 9시 1분쯤 살 때' 시가보다 더 내는 몫(%): k × 직전 5일 평균 하루 폭 + 호가 반 칸(sim/recal.py의 slip, §4-36).
    live_open: 아직 일봉이 없는 마지막 날(오늘)의 시가. 주면 그날 값도 어제까지의 5일로 만든다."""
    from sim import recal as RC
    k = RC.SLIP_K if k is None else k
    ds = sorted(daily)
    pos = {d: i for i, d in enumerate(ds)}
    out = []
    for n, d in enumerate(days):
        if d not in pos:
            if live_open and n == len(days) - 1 and ds and d > ds[-1]:
                prev = ds[-5:]
                out.append(RC.slip(live_open, sum((daily[q][1] - daily[q][2]) / daily[q][0] for q in prev) / len(prev) * 100, k))
            else:
                out.append(None)
            continue
        j = pos[d]
        prev = ds[max(0, j - 5):j]
        vol5 = sum((daily[q][1] - daily[q][2]) / daily[q][0] for q in prev) / len(prev) * 100 if prev else 3.0
        out.append(RC.slip(daily[d][0], vol5, k))
    return out


def zone(d):
    return 2 if d >= "20261101" else 1 if d >= "20251201" else 0


def rule_stats(days, w, base):
    """규칙 하나의 요약: [합, 들어간 날, 이익 난 날 %, 가장 나쁜 날], 세 구간의 합과 날 수."""
    v = [(wi * (b - ES.FEE2)) if (wi and b is not None) else None for wi, b in zip(w, base)]
    x = [a for a in v if a is not None]
    z, zn = [0.0, 0.0, 0.0], [0, 0, 0]
    for d, a in zip(days, v):
        if a is not None:
            z[zone(d)] += a
            zn[zone(d)] += 1
    return {"s": [round(sum(x), 1), len(x), round(sum(a > 0 for a in x) / len(x) * 100) if x else 0, round(min(x), 1) if x else 0], "z": [round(a, 1) for a in z], "zn": zn}


def fit_grade(n, ng, go_sum, avg_go, t, unseen_sum, unseen_n):
    """지금 조건으로 고른 날이 이 종목에서 통했는지(과거 성적): 2 통함, 1 약함, 0 안 통함, -1 자료 짧음.
    통함    = 하는 날이 쉬는 날보다 뚜렷이 낫고(t ≥ 2), 하는 날 평균이 +0.1% 이상이고, 조건을 정할 때 보지 않은 기간(2025-01 ~ 11)의 합도 플러스.
    안 통함 = 하는 날의 합이 0 이하이거나 하는 날이 쉬는 날보다 못하다(t < 0).
    맞춘 기간이 들어 있는 과거 성적이다. '오늘' 화면의 종목별 표에서 판정 옆에 같이 보여 준다."""
    if n < 120 or ng < 20:
        return -1
    if go_sum <= 0 or t < 0:
        return 0
    return 2 if t >= 2 and avg_go >= 0.1 and unseen_n >= 20 and unseen_sum > 0 else 1


def load_live(data, days, R):
    """마지막 날이 아직 끝나지 않은 날(어느 종목에도 일봉이 없는 날)이면 → ({"t": 값의 시각, "open": 장중이면 1}, {종목: [시가, 고가, 저가, 지금 값, 거래량]}).
    끝난 날이면 (None, {}). 오늘 값 파일이 없거나 다른 날 것이면 판단만 나오도록 시각을 비운다."""
    if not days or any(x["oc"][-1] is not None for x in R):
        return None, {}
    path = os.path.join(data, "today.json")
    T = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    if T.get("date") != days[-1]:
        return {"t": "", "open": 0}, {}
    return {"t": T["time"], "open": int(bool(T.get("open")))}, T["q"]


def minute_file(code, days, go, daily, data):
    """관심 종목 하나의 날짜별 1분봉(종가 · 평균가)과 그날의 거래. 1분봉 파일이 없으면 None."""
    path = os.path.join(data, "kiwoom_min_%s.csv" % code)
    if not os.path.exists(path):
        return None
    tv = L.load_bars_tv(path)
    full = [d for d in sorted(tv) if len(tv[d]) >= 300 and d in daily]
    if not full:
        return None
    G = {d: RD.grid(tv[d]) for d in full}
    FE = RD.features(full, G)
    dl = sorted(daily)
    out = {}
    for d in full:
        if d not in days:
            continue
        o, h, l, c, v = daily[d]
        j = dl.index(d)
        prev = dl[max(0, j - 5):j]
        vol5 = sum((daily[x][1] - daily[x][2]) / daily[x][0] for x in prev) / len(prev) * 100 if prev else 5.0
        g = G[d]
        # 일봉(네이버)은 분배금을 반영해 고친 값이고 1분봉(키움)은 그날의 실제 값이라, 분배금을 주는 종목은 둘이 어긋난다. 그날의 실제 시가에 맞춘다.
        f = g[0][0] / o if o else 1.0
        o, c = g[0][0], c * f
        tick = 5 if o >= 2000 else 1
        base = (c / o - 1) * 100 - H.FEE2                             # 시가에 사서 종가에 팔기(손절 없이). 날짜별 표의 손익과 같은 값이다
        plus, legs = H.plan_bars(g, o, c, vol5, stop_k=0.75, vexit=(30, 1.0), reent=2, tick=tick)
        ride = RD.ride_bars(g, FE[d], c, vol5, **RD.DEFAULT)
        dip = DP.dip_day(g, FE[d], c, vol5)
        t0 = tv[d][0][0] // 60
        out[d] = {"t0": t0, "o": o, "cl": round(c), "c": p24(g[3]), "base": round(base, 3), "plus": round(plus, 3),
                  "tr": [[x["k_in"], round(x["buy"]), x["k_out"], round(x["sell"]), round(x["pct"], 3), x["why"]] for x in legs],
                  "ride": [round(sum(x["pct"] for x in ride), 3), len(ride)], "dip": [round(dip["pct"], 3), dip["buys"], dip["sells"], dip["wins"], dip["losses"]]}
    return out


def live_minutes(data, day):
    """오늘(끝나지 않은 날)의 1분 값(collect/naver_today.py가 네이버에서 받은 collect/data/today_min.json) → {종목: 하루 그림 자료}.
    모양은 minute_file의 한 날과 같다(t0 · o · cl · c). c는 지금까지의 1분 종가만(앞 값으로 채움), cl은 종가 동시호가(15:30)가 나왔으면 그 값, 아니면 지금 값.
    live 1, fin 1이면 장이 끝난 뒤다."""
    path = os.path.join(data, "today_min.json")
    if not os.path.exists(path):
        return {}
    T = json.load(open(path, encoding="utf-8"))
    if T.get("date") != day:
        return {}
    out = {}
    for code, bars in T.get("m", {}).items():
        late = any("1600" <= b[0] < "1700" for b in bars)                     # 1시간 늦게 여는 날(수능일)
        t0 = 600 if late else 540
        end = "1620" if late else "1520"
        keep = [b for b in bars if "%02d%02d" % divmod(t0, 60) <= b[0] < end and b[4] > 0]
        if not keep:
            continue
        mins = [int(b[0][:2]) * 60 + int(b[0][2:]) - t0 for b in keep]
        g, last, j = [], keep[0][4], 0
        for m in range(mins[-1] + 1):
            while j < len(keep) and mins[j] <= m:
                last = keep[j][4]
                j += 1
            g.append(last)
        auction = [b for b in bars if b[0] == ("1630" if late else "1530") and b[4] > 0]
        out[code] = {"t0": t0, "o": keep[0][1], "cl": auction[0][4] if auction else g[-1], "c": p24(g), "live": 1, "fin": int(bool(auction))}
    return out


def build_sapal(out_dir, data="collect/data"):
    """사팔사팔(§4-41) 자료: data/s_index.js(종목 목록 · 기본 설정 성적)와 data/s_<종목>.js(날마다의 체결 사건, sim.sapal.pack).
    국내는 실제 틱, 미국은 1분봉을 네 값으로 펼친 근사."""
    from sim import sapal as SP
    lst, files = [], 0
    items = [(c, nm, lev, grp, "kr") for c, (nm, lev, grp) in SP.KR.items()] + [(c, nm, lev, ("미국 인버스" if lev < 0 else "미국 %d배" % lev), "us") for c, (nm, lev) in SP.us_codes().items()]
    for code, nm, lev, grp, mk in items:
        days = SP.kr_days(code, data) if mk == "kr" else SP.us_days(code, data)
        if not days:
            continue
        if mk == "kr":
            rows = SP.run_days(days, 3, 5, 100, 0, "through", SP.KR_FEE)
        else:
            rows = SP.run_days(days, 0.1, 0.2, 100, 0, "through", SP.US_FEE, pct=True)
        sm = SP.summary(rows)
        lst.append({"c": code, "n": nm, "lev": lev, "grp": grp, "mk": mk, "tk": days[-1][1], "nd": len(days), "first": days[0][0], "last": days[-1][0],
                    "p0": round(days[-1][2][1][0] * days[-1][1], 4), "def": {k: round(v, 4) for k, v in sm.items()}})
        with open(os.path.join(out_dir, "s_%s.js" % code), "w", encoding="utf-8") as f:
            mins = SP.kr_minutes(code, data) if mk == "kr" else SP.us_minutes(code, data)
            f.write("window.SCH=window.SCH||{};window.SCH[%s]=%s;" % (json.dumps(code), json.dumps(SP.pack(days, mins), separators=(",", ":"))))
        files += 1
    with open(os.path.join(out_dir, "s_index.js"), "w", encoding="utf-8") as f:
        f.write("window.SAPAL=" + json.dumps({"made": datetime.date.today().isoformat(), "list": lst}, ensure_ascii=False, separators=(",", ":")) + ";")
    return files


SH_KEEP = ("code", "name", "go", "open_tick", "close_tick", "day_ret", "ret_0901", "ret_0905", "buy", "buy_t", "qty", "blocked", "sell", "sell_t",
           "shadow_ret", "sim_ret", "diff_ret_pp", "real_slip_pct", "sim_slip_pct", "pnl_krw", "max_drawdown_pct", "problem", "sim_from")


SH_TARGETS = (("233740", 1.0), ("229200", 0.7))


def _sh_end(path):
    """그림자 매매 기록(jsonl)의 마지막 'end' 줄(그날의 요약). 아직 돌고 있으면 None."""
    end = None
    for line in open(path, encoding="utf-8", errors="replace"):
        if '"kind": "end"' in line:
            try:
                end = json.loads(line)
            except ValueError:                                                  # 죽으면서 쓰다 만 줄
                pass
    return end


def _sh_real(d):
    """진짜 판정인가. '판정 못 함 → 쉰다'(판정 서버 · 지수 시가 · 옛 자료 · 시가를 받지 못함)는 아니다: 뒤에 진짜 판정이 나오면 그것을 보인다."""
    r = (d or {}).get("reason") or ""
    return bool(d) and d.get("go") is not None and not d.get("failed") and "판정 못 함" not in r and "체결이 하나도" not in r


def _sh_is_live(tag):
    """실제 장중 기록의 이름인가: shadow_<날>_live.jsonl(그날 처음 뜬 프로세스) · shadow_<날>_live_<시분초>.jsonl(장중에 죽어 다시 뜬 프로세스)."""
    return tag == "_live" or (tag.startswith("_live_") and len(tag) == 12 and tag[6:].isdigit())


SH_BLOCKED_DROP = ("buy", "buy_t", "sell", "sell_t", "shadow_ret", "diff_ret_pp", "real_slip_pct", "pnl_krw", "max_drawdown_pct")


def _sh_rows(e):
    """그날의 종목별 요약. 막혀서 한 주도 사지 않은 가상 매수(수량 0)는 산 날로 세지 않는다(값을 비우고 까닭만 남김)."""
    out = []
    for r in (e or {}).get("rows", []):
        x = {k: r[k] for k in SH_KEEP if r.get(k) is not None}
        if r.get("blocked") and not r.get("qty"):
            for k in SH_BLOCKED_DROP:
                x.pop(k, None)
            x["blk"] = " · ".join(r["blocked"])
        out.append(x)
    return out


def _sh_cover(shdir, day, data, codes):
    """실시간으로 받은 체결 거래량 ÷ 일봉 거래량(%). 원본 기록이나 그날 일봉이 없으면 빈 값."""
    rec = os.path.join(shdir, "live_record_%s.jsonl" % day)
    if not os.path.exists(rec):
        return {}
    got = {}
    for line in open(rec, encoding="utf-8", errors="replace"):
        if '"0B"' not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        for d in o.get("data") or []:
            q = (d.get("values") or {}).get("15")
            if d.get("type") == "0B" and q:
                c = (d.get("item") or "")[:6]
                try:
                    got[c] = got.get(c, 0) + abs(int(q))
                except ValueError:
                    pass
    out = {}
    for c in codes:
        p = os.path.join(data, "etf", c + ".csv")
        if c not in got or not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8"):
            f = line.strip().split(",")
            if f[0] == day and len(f) > 5 and float(f[5]) > 0:
                out[c] = round(got[c] / float(f[5]) * 100, 1)
    return out


def _sh_dec(e):
    d = (e or {}).get("decision") or {}
    return {k: d.get(k) for k in ("go", "reason", "pup2", "gz", "a", "g", "latency_s", "took_ms", "source")} | {"t": (e or {}).get("t_decision")}


SH_VIP = ("한도는", "닿음", "모두 팔고", "넘겨 들고", "다시 적음", "맞추지 못함", "끝내지 못한 주문", "일봉 종가", "적지 못한 알림")   # '손실 한도를 잴 수 없다'(끊길 때마다 나온다)는 넣지 않는다
SH_VIP_ETC = ("장부 오류", "장부를 끈다", "장부를 열지 못해")       # 장부가 아니라 실시간 프로그램이 적는 알림(alert) 가운데 남길 것: 장부가 꺼진 뒤의 알림 여섯에 밀려 사라졌다(검토 6)


def _sh_live(paths, day, shdir):
    """장중 기록에서 연결 · 시가 · 판정 · 가상 주문의 흐름을 뽑는다(끝나기 전에도). paths: 그날의 기록(하나, 또는 이름순으로 여럿).
    장중에 죽어 다시 뜬 날에는 기록이 여럿이다(팀 8 검토): 이어서 읽는다. 시가 · 지수 시가는 먼저 본 프로세스의 것, 판정은 먼저 난 진짜 판정
    (뒤에 뜬 프로세스가 시가 칸으로 다시 한 판정으로 덮지 않는다. '판정 못 함'은 덮는다), 주문 · 알림 · 끊김은 이어 붙이고, 끝났는지와 종목별 요약은
    마지막 프로세스의 것이다. 앞의 프로세스가 산 날은 partial이다(그날의 온 값은 장 뒤 맞대기가 다시 셈한다): 마지막 프로세스는 앞에서 산 것을 모른다 →
    그 요약에는 판 기록이 없거나, 있으면 다시 뜬 프로세스가 늦게 또 산 것의 값이다(검토 3 B2)."""
    paths = [paths] if isinstance(paths, str) else list(paths)
    x = {"day": day, "src": "live", "drops": 0, "first_try": None, "conn": None, "late": None, "opens": {}, "idx": {}, "dec": None, "orders": [], "alerts": [], "last": None}
    gaps, dec_n, dec_real, own, held = [], None, False, {}, set()
    for n, path in enumerate(paths):
        first = None
        for line in open(path, encoding="utf-8", errors="replace"):
            try:
                r = json.loads(line)
            except ValueError:                                                  # 죽으면서 쓰다 만 마지막 줄
                continue
            k, t = r.get("kind"), r.get("t")
            if t:
                x["last"], first = t, first or t
            if k == "market_event":
                ty = r.get("type")
                if ty == "disconnected":
                    x["drops"] += 1
                    x["first_try"] = x["first_try"] or t
                elif ty == "connected" and not x["conn"]:
                    x["conn"] = t
                    x["first_try"] = x["first_try"] or t
            elif k == "late_start":
                if not any(m < n for m in own.values()):                        # 앞의 프로세스가 시가를 받았으면 '시가를 놓친 날'이 아니다(다시 뜬 프로세스는 늘 늦게 붙는다)
                    x["late"] = t
            elif k == "open":
                if own.setdefault(("o", r["code"]), n) == n:
                    x["opens"][r["code"]] = {"t": t, "price": r.get("price"), "src": r.get("source")}
            elif k == "index_open":
                if own.setdefault(("i", r["name"]), n) == n:
                    x["idx"][r["name"]] = r.get("open")
            elif k == "decision":
                if dec_n in (None, n) or not dec_real:
                    x["dec"], dec_n, dec_real = {kk: r.get(kk) for kk in ("go", "reason", "pup2", "gz", "a", "g", "latency_s", "took_ms", "source")} | {"t": t}, n, _sh_real(r)
            elif k == "virtual_order":
                x["orders"].append({kk: r.get(kk) for kk in ("code", "side", "qty", "price_assumed", "allowed", "blocked_by")} | {"t": t})
                if r.get("allowed") and n < len(paths) - 1:
                    held.add(r.get("code"))
            elif k in ("alert", "book_alert"):                                  # 장부의 알림(한도 · 체결을 받지 못함)도 같이
                x["alerts"].append({"t": t, "msg": r.get("msg"), "book": k == "book_alert"})
            elif k == "gap":
                gaps.append((r.get("code"), r.get("frm") or t, int(r.get("sec") or 0), bool(r.get("stop"))))
        if n:
            x.setdefault("restarts", []).append(first or "%s:%s:%s" % (path[-12:-10], path[-10:-8], path[-8:-6]))
    # 프로그램의 알림(끊김 · 다시 붙음 등)은 많은 날 수십 개라 마지막 여섯 개만 둔다. 장부의 알림은 남긴다: 아침에 한 번 나오는
    # '팔았어야 할 날을 넘겨 들고 있음' · '끝 돈을 다시 적음'이 뒤의 알림에 밀려 화면에서 사라졌다(검토 4 a5). 장부 것도 너무 많으면 앞 10 · 뒤 20개만
    bk = [i for i, al in enumerate(x["alerts"]) if al.pop("book")]
    etc = [i for i in range(len(x["alerts"])) if i not in set(bk)]
    vip = [i for i in bk if any(w in (x["alerts"][i].get("msg") or "") for w in SH_VIP)] + [i for i in etc if any(w in (x["alerts"][i].get("msg") or "") for w in SH_VIP_ETC)]   # 잘려도 남기는 알림(한도 · 넘겨 들고 있음 · 다시 적음 · 맞추지 못함): 끊김이 많은 날 가운데에 묻혀 잘렸다(검토 5)
    keep = set((bk if len(bk) <= 30 else bk[:10] + bk[-20:]) + vip + etc[-6:])
    x["alerts"] = [al for i, al in enumerate(x["alerts"]) if i in keep]
    path = paths[-1]
    base = SH_TARGETS[0][0]                                                     # 끊김은 기준 종목으로 센다(다른 종목도 같은 연결이다)
    mine = [g for g in gaps if g[0] == base]
    if mine:
        x["gap_n"], x["gap_min"], x["gap_max"], x["gap_at"] = len(mine), round(sum(g[2] for g in mine) / 60), max(g[2] for g in mine), mine[0][1]
        x["gap_stop"] = any(g[3] for g in gaps if g[0] in [c for c, _ in SH_TARGETS])
    e = _sh_end(path)
    x["done"] = e is not None
    if e:
        if (e.get("decision") or {}).get("reason") and (dec_n in (None, len(paths) - 1) or not dec_real):
            x["dec"] = _sh_dec(e)                                               # 끝 요약의 판정은 마지막 프로세스의 것이다: 앞의 프로세스가 낸 진짜 판정을 덮지 않는다
        x["rows"] = _sh_rows(e)
        x["theme"] = {k: v for k, v in (e.get("theme_eod") or {}).items() if k != "rows"} or None
        x["no_close"], x["halted"] = e.get("no_close"), e.get("halted")
    if held:                                                                    # 앞의 프로세스가 산 것을 마지막 프로세스는 모른다(판 기록이 없거나, 늦게 또 산 것의 기록이다)
        x["partial"] = True
    rc = os.path.join(shdir, "shadow_%s_reconcile.jsonl" % day)              # 장 뒤 맞대기(받은 원본을 저장된 판단 값으로 다시)
    if os.path.exists(rc):
        e2 = _sh_end(rc)
        if e2:
            x["dec2"], x["rows2"] = _sh_dec(e2), _sh_rows(e2)
    if x["done"]:
        cv = _sh_cover(shdir, day, os.path.dirname(shdir), [c for c, _ in SH_TARGETS])
        if cv:
            x["cover"], x["cover_min"] = cv, min(cv.values())
    run = os.path.join(shdir, "run_%s.txt" % day)
    if os.path.exists(run):
        for line in open(run, encoding="utf-8", errors="replace"):
            if line.startswith("== "):
                x["started"] = line[3:11]
                break
    return x


def _sh_book(shdir):
    """가상 계좌 장부(live/book.py, 주문 없음)의 지금 상태를 화면용으로 줄인다. 장부가 없으면 None."""
    p = os.path.join(shdir, "book_live.json")
    if not os.path.exists(p):
        return None
    try:
        s = json.load(open(p, encoding="utf-8"))
        acc = {}
        for k, a in s["acc"].items():
            eq = a.get("eq") or []
            acc[k] = {"cash": round(a["cash"]), "keep": round(a["keep"]), "eq0": round(a.get("eq0") or 0), "n_days": len(eq), "eq": eq[-120:],
                      "cap0": round(s["cap"]) if s.get("cap") else (round(eq[0][1] / (1 + eq[0][2] / 100)) if eq else round(a.get("eq0") or 0)),
                      "legs": [{"leg": n, "qty": g["qty"], "buy": round(g["buy"], 2), "mark": g.get("mark"), "day": g["day"]} for n, g in a["legs"].items()],
                      "trades": a["trades"][-40:], "halted": a.get("halted"), "low": a.get("low"),
                      "orders": [{"id": i, "side": o["side"], "qty": o.get("filled", o["qty"]), "how": o["how"], "st": o["st"], "px": o.get("px"), "why": o.get("why")} for i, o in a["orders"].items()]}
        try:                                                            # 멈춤 규칙 알림(알리기만 함, live/alerts.py). 못 만들어도 장부 칸은 그린다
            from live import alerts
            watch = alerts.check(s)
        except Exception:
            watch = None
        return {"day": s.get("day"), "start": s.get("start"), "night": s.get("night"), "acc": acc, "watch": watch}
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError):
        return {"error": "장부 파일을 읽지 못했습니다"}


def build_shadow(out_dir, data="collect/data"):
    """그림자 매매(§4-47) 화면 자료: data/sh.js. 실제 장중 기록(live)과 받아 둔 틱으로 다시 흘려 본 연습(replay)."""
    shdir = os.path.join(data, "shadow")
    live, rep, lat, logs = [], [], [], {}
    if os.path.isdir(shdir):
        for f in sorted(os.listdir(shdir)):
            if not f.startswith("shadow_"):
                continue
            day, tag = f[7:15], f[15:].replace(".jsonl", "")
            if _sh_is_live(tag):                                                # 장중에 죽어 다시 뜬 날은 기록이 여럿이다(이름순 = 뜬 순서)
                logs.setdefault(day, []).append(os.path.join(shdir, f))
            elif tag == "_replay":
                e = _sh_end(os.path.join(shdir, f))
                if e:
                    with open(os.path.join(shdir, f), encoding="utf-8") as fh:
                        lat.append(json.loads(fh.readline()).get("latency_s"))
                    rep.append({"day": day, "src": "replay", "dec": _sh_dec(e), "rows": _sh_rows(e)})
    live = [_sh_live(ps, day, shdir) for day, ps in sorted(logs.items())]
    done = {x["day"] for x in live if x.get("done")}
    rep = [x for x in rep if x["day"] not in done]                              # 실제로 돈 날은 연습에서 뺀다(같은 날을 두 번 세지 않게)
    lat = sorted({v for v in lat if v is not None})
    sh = {"made": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "targets": [list(t) for t in SH_TARGETS], "live": live, "replay": rep,
          "replay_latency_s": lat[0] if len(lat) == 1 else ("%s ~ %s" % (lat[0], lat[-1]) if lat else None), "gate": {"slip": 0.4, "diff": 0.4},
          "book": _sh_book(shdir)}
    with open(os.path.join(out_dir, "sh.js"), "w", encoding="utf-8") as f:
        f.write("window.SHADOW=" + json.dumps(sh, ensure_ascii=False, separators=(",", ":")) + ";")
    return len(live), len(rep)


def write_html():
    body = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    # 비공개 그림 서버는 완전한 문서만 받는다(2026-12-22부터). 머리말은 전에 서버가 붙여 주던 것과 같게 둔다.
    open(os.path.join(OUT, "artifact.html"), "w", encoding="utf-8").write(
        '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<meta name="claude:search" content="국내 ETF를 고른 날 시가에 사서 종가에 파는 방식의 매매 대시보드. '
        '오늘의 판정, 종목별 과거 손익과 날짜별 기록, 돈으로 돌려 본 결과, 사팔사팔 시험과 그림자 매매 기록을 보여 준다.">'
        '<style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);'
        'padding-bottom:env(safe-area-inset-bottom,0px)}html{scroll-padding-top:env(safe-area-inset-top,0px)}'
        'body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif}img{max-width:100%}'
        '[hidden]:not([hidden=until-found i]){display:none!important}</style></head><body>' + body + "</body></html>")
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(
        '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body>' + body + "</body></html>")


def load_th(data):
    """보정 규칙의 해마다의 기준(sim/recal.py가 만든 collect/data/recal.json). 없으면 받아 둔 긴 일봉으로 그 자리에서 고르고, 그것도 없으면 0.55."""
    path = os.path.join(data, "recal.json")
    if os.path.exists(path):
        return {y: float(v) for y, v in json.load(open(path, encoding="utf-8"))["th"].items()}
    try:
        from sim import recal as RC
        P = json.load(open(os.path.join(data, "pup_233740.json"), encoding="utf-8"))
        R = RC.day_returns(RC.BASKET)
        ds = [d for d in sorted(P) if P[d].get("pup2") is not None and all(d in R[c] for c in RC.BASKET[:2])]
        return RC.pick(ds, {d: P[d]["pup2"] for d in ds}, R, RC.BASKET)
    except (OSError, KeyError):
        print("보정 기준(recal.json)이 없어 모든 해를 0.55로 둔다. python -m sim.recal 을 먼저 돌린다.")
        return {str(y): 0.55 for y in range(2019, 2031)}


def build(data="collect/data", start="20220101"):     # 2022년 1월부터(§4-34). 오를 확률은 2019년부터 있고, 일봉은 collect/naver_etf.py가 2021-11부터 받는다
    TH = load_th(data)
    PB = RT.load_plan(data)                                                                                             # 새 기본(§4-39): 오를 가능성 ≥ a 또는 간격 ≥ g × 하루 폭
    days, gc, R = ES.scan(data, start, go_fn=lambda d, v: RT.go_b(v, PB.get(d[:4])))                                   # 종목마다의 통계('과거에 잘 맞음')는 새 기본으로
    P = json.load(open(os.path.join(data, "pup_233740.json"), encoding="utf-8"))
    go = [w == 1.0 for w in weights(days, P, "now")]                                                                    # 예전 조건(비교용)
    wc2 = [int(g) for g in gc]
    gcal = [TH.get(d[:4]) is not None and P[d]["pup2"] >= TH[d[:4]] for d in days]                                      # 보정(§4-35 · §4-36)
    watch = [x["code"] for x in json.load(open(os.path.join(HERE, "watchlist.json"), encoding="utf-8"))["codes"]]
    os.makedirs(os.path.join(OUT, "data"), exist_ok=True)
    for f in os.listdir(os.path.join(OUT, "data")):
        os.remove(os.path.join(OUT, "data", f))
    R.sort(key=lambda x: -x["amt"])
    lst, chunks, nmin = [], {}, 0
    w1, wc = weights(days, P, "now"), [1.0 if g else 0.0 for g in gcal]
    live, Q = load_live(data, days, R)
    LM = live_minutes(data, days[-1]) if live else {}
    for n, x in enumerate(R):
        daily = ES.load_daily(os.path.join(data, "etf", x["code"] + ".csv"))
        dl = sorted(daily)
        kcap = cap_series(days, x["oc"], daily)                      # 하루 손실 한도를 넣은 낮 등락
        rs = {"cal2": rule_stats(days, wc2, x["oc"]), "cal": rule_stats(days, wc, x["oc"]), "calcap": rule_stats(days, wc, kcap), "now": rule_stats(days, w1, x["oc"])}
        o = [daily[d][0] if (d in daily and v is not None) else None for d, v in zip(days, x["oc"])]
        c = [daily[d][3] if (d in daily and v is not None) else None for d, v in zip(days, x["oc"])]
        first = next(d for d, v in zip(days, x["oc"]) if v is not None)
        j = dl.index(first)
        k = n // CHUNK
        hi = [(daily[d][1] / daily[d][0] - 1) * 100 if (d in daily and v is not None and daily[d][0] > 0) else None for d, v in zip(days, x["oc"])]
        lo = [(daily[d][2] / daily[d][0] - 1) * 100 if (d in daily and v is not None and daily[d][0] > 0) else None for d, v in zip(days, x["oc"])]
        chunks.setdefault(k, {})[x["code"]] = {"o": p24(o), "c": p24(c), "k": p16(kcap), "hi": p16(hi), "lo": p16(lo), "pc": daily[dl[j - 1]][3] if j else 0}
        has_min = False
        if x["code"] in watch:
            m = minute_file(x["code"], set(days), go, daily, data) or {}
            if x["code"] in LM:
                m[days[-1]] = LM[x["code"]]
            if m:
                has_min = True
                nmin += 1
                with open(os.path.join(OUT, "data", "m_%s.js" % x["code"]), "w", encoding="utf-8") as f:
                    f.write("window.MCH=window.MCH||{};window.MCH[%s]=%s;" % (json.dumps(x["code"]), json.dumps({"days": m}, ensure_ascii=False, separators=(",", ":"))))
        lst.append({"c": x["code"], "n": x["name"], "t": x["tab"], "p": int(x["pension"]), "l": int(x["lev"]), "f": x["first"], "nd": x["n"], "ng": x["ng"], "go": round(x["go"], 1), "rest": round(x["rest"], 1),
                    "every": round(x["every"], 1), "bh": round(x["bh"], 1), "win": round(x["win"]), "worst": round(x["worst"], 1), "amt": round(x["amt"], 1), "r": rs,
                    "k": k, "m": int(has_min), "oc": p16(x["oc"]), "sl": p8(slip_series(days, daily, live_open=(Q.get(x["code"]) or [None])[0])), "vw": p8(RT.vol_weights(days, daily, live_open=(Q.get(x["code"]) or [None])[0])), "ag": round(x["avg_go"], 2), "ar": round(x["avg_rest"], 2), "tv": round(x["t"], 1),
                    "fg": fit_grade(x["n"], x["ng"], x["go"], x["avg_go"], x["t"], rs["cal2"]["z"][0], rs["cal2"]["zn"][0])})
        if x["code"] in Q:
            lv = live_row(Q[x["code"]], {d: v for d, v in daily.items() if d < days[-1]})
            if lv:
                lst[-1]["lv"] = lv
                lst[-1]["lvh"] = [Q[x["code"]][1], Q[x["code"]][2]]              # 오늘의 고가 · 저가(하루 카드의 1분 자료가 없을 때)
    for k, body in chunks.items():
        with open(os.path.join(OUT, "data", "p_%02d.js" % k), "w", encoding="utf-8") as f:
            f.write("window.PCH=window.PCH||{};window.PCH[%d]=%s;" % (k, json.dumps(body, separators=(",", ":"))))
    dec = {"p": [P[d]["pup2"] for d in days], "g": [P[d]["gap"] for d in days], "k": [P[d]["gap_other"] for d in days], "d": [P[d]["gap_diff"] for d in days], "z": [round(P[d]["gap"] / P[d]["vol5"], 3) if P[d].get("vol5") else 0 for d in days]}
    first = "233740" if any(x["c"] == "233740" for x in lst) else lst[0]["c"]
    core = {"built": datetime.date.today().isoformat(), "first": first, "days": days, "go": [int(g) for g in go], "wc": [int(w) for w in wc], "wc2": wc2, "pb": PB, "th": TH, "dec": dec, "live": live, "list": lst}
    with open(os.path.join(OUT, "data", "core.js"), "w", encoding="utf-8") as f:
        f.write("window.CORE=" + json.dumps(core, ensure_ascii=False, separators=(",", ":")) + ";")
    nsp = build_sapal(os.path.join(OUT, "data"), data)
    build_shadow(os.path.join(OUT, "data"), data)
    write_html()
    size = sum(os.path.getsize(os.path.join(OUT, "data", f)) for f in os.listdir(os.path.join(OUT, "data")))
    print("%s ~ %s %d거래일(새 기본으로 하는 날 %d일 · 보정 %d일 · 예전 조건 %d일), 종목 %d개, 하루 그림이 있는 종목 %d개, 사팔사팔 종목 %d개, 자료 %.1fMB(파일 %d개) → %s" % (
        days[0], days[-1], len(days), sum(gc), sum(gcal), sum(go), len(lst), nmin, nsp, size / 1e6, len(os.listdir(os.path.join(OUT, "data"))), os.path.join(OUT, "index.html")))
    if live:
        say = {1.0: "한다(시가에 산다)", 0.5: "절반만 한다", 0.0: "쉰다(사지 않는다)"}
        print("오늘 %s%s: 새 기본 %s · 보정 규칙 %s(오를 확률 %.2f, 올해 기준 %.2f 이상) · 예전 조건 %s | 오늘 값이 있는 종목 %d개. 합계에는 넣지 않았다" % (
            days[-1], " %s 기준(%s)" % (live["t"], "장중" if live["open"] else "장 끝") if live["t"] else "(가격 자료 없음)", say[float(wc2[-1])], say[wc[-1]], dec["p"][-1], TH.get(days[-1][:4], float("nan")), say[w1[-1]], sum("lv" in x for x in lst)))


if __name__ == "__main__":
    if "--shadow" in sys.argv:                                         # 그림자 매매 자료(data/sh.js)와 틀만 다시(몇 초). 장중 · 장 뒤에 그림자 매매 화면만 새로 볼 때
        nl, nr = build_shadow(os.path.join(OUT, "data"))
        write_html()
        print("그림자 매매: 실제 %d일 · 연습 %d일 → %s" % (nl, nr, os.path.join(OUT, "data", "sh.js")))
    else:
        build()
    if "--open" in sys.argv:
        subprocess.run(["open", os.path.join(OUT, "index.html")])
