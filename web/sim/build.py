#!/usr/bin/env python3
"""수익 시뮬레이터 화면을 한 파일로 묶는다(비공개 그림 https://claude.ai/artifact/C8kzQWxoXv2tmkf2GswsZi).

  python3 -m web.sim.build        → web/out/sim.html (저장소에 올리지 않음)

화면: web/sim/head.html · body.html · app.js. 자료(collect/data/simpage/, 저장소에 없음):
  series2.json     지수 대용 19년 · 사팔사팔의 날마다 수익률(%)
  series_sapal.json  사팔사팔(최종 후보 · 처음 규칙 · 하루 멈춤)의 날마다 수익률. web/sim/build_sapal.py가 만든다. 있으면 series2.json의 사팔사팔 대신 쓴다
  etf_index.json   ETF 목록 · 날짜, chunks/eNN.json 종목별 날마다 수익률(web/sim/build_stocks.py가 낸 stocks_raw.json에서)
  밤 들기 비교(§4-55)는 sim/day_strats/t5_final.py를 그 자리에서 돌린다(sim/day_strats/t5_e3_size.py · t4_final.py가 필요)
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from web.sim import hold as H  # noqa: E402
HERE, DATA = os.path.dirname(os.path.abspath(__file__)), os.path.join(ROOT, "collect", "data")
SP = os.path.join(DATA, "simpage")

NEW = [   # (계좌, 구성, 비용 배수, 이름). 살아남은 것만(§4-55): 급락한 날 밤 들기의 크기와 노는 돈의 CD
    ("gen", dict(nf=0.5), 1.0, "일반 계좌 · 지금 추천(급락한 날 밤에 50%)"),
    ("gen", dict(nf=0.75), 1.0, "일반 계좌 · 밤을 75%로 키움"),
    ("gen", dict(nf=0.75), 2.0, "일반 계좌 · 밤을 75%로 키움, 비용을 두 배로"),
    ("pen", dict(nf=0.0, rest=False), 1.0, "퇴직연금 · 밤 없음(전의 추천)"),
    ("pen", dict(nf=0.5, rest=False), 1.0, "퇴직연금 · 급락한 날 밤에 50% 더함(새 추천)"),
    ("pen", dict(nf=0.5, rest=False), 2.0, "퇴직연금 · 급락한 날 밤에 50% 더함, 비용을 두 배로"),
    ("pen", dict(nf=0.5, rest=True), 1.0, "퇴직연금 · 밤 50% + 노는 돈 모두 CD금리 ETF"),
]


def new_items():
    os.environ["T5_ROLE"] = "verify"
    sys.path[:0] = [os.path.join(ROOT, "sim", "day_strats")]
    import t5_final as F
    out = []
    for i, (k, o, x, n) in enumerate(NEW):
        R = F.daily(k, "20220101", x=x, **o)                 # 2022-01-03부터(시험대 · 문서의 바탕 숫자와 같은 시작. 2019 ~ 2021년은 기준을 처음 배운 해라 넣지 않는다)
        note = "낮: 고른 날 9시 1분쯤 사서 종가에 팔기. 밤: 코스닥 지수가 크게 빠지고 미국 VIX가 20 이상인 날 장 끝에 사서 다음 날 시가에 팔기. 비용 · 수수료 포함" + (
            ", KODEX 코스닥150레버리지. 이 ETF의 이익에 붙을 수 있는 세금은 넣지 않음(실제 식으로 어림하면 5년에 몇천 원 아래)" if k == "gen" else ", KODEX 코스닥150, 30%는 늘 CD금리 ETF. '돈이 들어간 날'은 낮 · 밤에 산 날만 셉니다(CD 이자만 붙은 날은 빼고)")
        it = {"kind": "t4", "k": "t5_%d" % i, "acct": k, "n": n, "note": note, "d": sorted(R), "r": [round(R[d], 5) for d in sorted(R)]}
        if k == "pen":                                       # CD를 뺀 손익(돈이 들어간 날을 세는 데만 쓴다)
            B = F.daily(k, "20220101", x=x, **dict(o, keep=0.0, rest=False))
            it["a"] = [round(B.get(d, 0.0), 5) for d in sorted(R)]
        out.append(it)
    return out


def main():
    rd = lambda p: open(p, encoding="utf-8").read()
    J = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    series = json.load(open(os.path.join(SP, "series2.json"), encoding="utf-8"))
    sp = os.path.join(SP, "series_sapal.json")
    if os.path.exists(sp):                                   # 사팔사팔은 build_sapal.py가 만든 것으로(하루 멈춤 포함, 1분봉을 받은 날까지)
        series = [s for s in series if s["kind"] != "sapal"] + json.load(open(sp, encoding="utf-8"))
    series += new_items()
    last = max(s["d"][-1] for s in series)
    chunks = {str(int(os.path.basename(p)[1:-5])): json.load(open(p, encoding="utf-8")) for p in sorted(glob.glob(os.path.join(SP, "chunks", "e*.json")))}
    html = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<meta name="claude:search" content="국내 ETF 매매 방식을 시작 날짜와 금액으로 돌려 보는 수익 계산기. 종목 · 계좌 · 방식 · 복리 또는 원금 고정을 고르면 돈의 변화 그림, 달마다 · 날마다 손익 표가 나온다.">'
            '<style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}'
            'body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif}img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style>\n'
            + rd(os.path.join(HERE, "head.html")) + "\n</head><body>\n" + rd(os.path.join(HERE, "body.html"))
            + "\n<script>\nconst SERIES = " + J(series) + ";\nconst HOLD = " + J(H.table(last)) + ";\nconst ETF = " + rd(os.path.join(SP, "etf_index.json")).strip().rstrip(";") + ";\nconst ETF_DATA = " + J(chunks) + ";\n"
            + rd(os.path.join(HERE, "app.js")) + "</script>\n</body></html>\n")
    os.makedirs(os.path.join(ROOT, "web", "out"), exist_ok=True)
    p = os.path.join(ROOT, "web", "out", "sim.html")
    open(p, "w", encoding="utf-8").write(html)
    print("%s (%.1fMB, 구성 %d개)" % (p, len(html.encode()) / 1e6, len(series)))


if __name__ == "__main__":
    main()
