#!/bin/bash
# 장이 끝난 뒤(15:40 이후) 한 번 돌린다: 그날 자료를 받고, 판단 값 · 장부 · 웹페이지를 새로 만든다.
#   ./daily.sh            전부
#   ./daily.sh --no-web   웹페이지는 만들지 않는다
# 키움 키는 kiwoomcli setup으로 등록해 둔 것을 쓴다. 약 10분 걸린다(관심 종목 1분봉이 대부분).
set -u
cd "$(dirname "$0")"
step() { echo; echo "== $(date +%H:%M) $1"; }

step "틱(두 종목, 이틀치)"
uvx --from kwcli python collect/kiwoom_tick_test.py 122630 2 | tail -4
uvx --from kwcli python collect/kiwoom_tick_test.py 233740 2 | tail -4

step "사팔사팔 국내 틱(레버리지 · 인버스 넷, 이틀치)"
for c in 233160 114800 252670 251340; do uvx --from kwcli python collect/kiwoom_tick_test.py $c 2 | tail -1; done

step "사팔사팔 미국 1분봉(야후, 최근 약 30일을 받아 쌓음)"
python3 collect/yahoo_minute.py | tail -3

step "관심 종목 1분봉(이미 받은 날 뒤만)"
for c in $(python3 -c "import json; print(' '.join(x['code'] for x in json.load(open('web/watchlist.json', encoding='utf-8'))['codes']))"); do
  printf '%s ' "$c"; uvx --from kwcli python collect/kiwoom_minute.py "$c" --recent | head -1
done

step "ETF 목록과 일봉(네이버 공개 시세, 2019-11부터 · 15:40 전에는 오늘 줄을 저장하지 않음)"
python3 collect/naver_etf.py --all | tail -1

step "오를 확률"
PYTHONPATH=. uv run --quiet --with numpy --with scikit-learn python sim/study_dayup.py collect/data | tail -2 | cut -c1-160

step "보정 기준(해마다 앞의 해들로 다시 고름, §4-35)"
python3 -m sim.recal | sed -n '1p;$p' | cut -c1-200

step "새 기본 규칙의 기준(크게 오른 시작 · 해마다 앞의 해들로, §4-39)"
python3 -m sim.rethink | sed -n '1,4p' | cut -c1-200

step "장부"
python3 -m sim.ledger

step "그림자 매매 맞대기(§4-46, 오늘 받은 실시간 원본 → 일봉 · 저장된 판단 값)"
python3 -m live.shadow reconcile --day "$(date +%Y%m%d)" | grep -v '^   기록:'

step "사팔사팔 후보 지켜보기(§4-45, 2026-12-18 뒤의 새 날만 · 종목 평균 합)"
printf '장 끝 들고 가기(3%%)  '; python3 -m sim.sapal_eval sim/sapal_strats/f1_close.py --params '{"thr": 3.0}' --after 20261218 | tail -1
printf '30분 고점 돌파 타기   '; python3 -m sim.sapal_eval sim/sapal_strats/f4_brk2.py --after 20261218 | tail -1
printf '다른 지수 보고 거르기 '; python3 -m sim.sapal_eval sim/sapal_strats/f5_xskip.py --params '{"g": 6, "win": 1200}' --after 20261218 | tail -1

if [ "${1:-}" != "--no-web" ]; then
  step "웹페이지"
  python3 -m web.build
  echo "열기: open web/out/index.html"
fi
