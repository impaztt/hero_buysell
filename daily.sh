#!/bin/bash
# 장이 끝난 뒤(15:40 이후) 한 번 돌린다: 그날 자료를 받고, 판단 값 · 장부 · 웹페이지를 새로 만든다.
#   ./daily.sh            전부
#   ./daily.sh --no-web   웹페이지는 만들지 않는다
# 키움 키는 kiwoomcli setup으로 등록해 둔 것을 쓴다. 약 10분 걸린다(관심 종목 1분봉이 대부분).
set -uo pipefail
cd "$(dirname "$0")"
STEP=""; FAIL=""
step() { STEP="$1"; echo; echo "== $(date +%H:%M) $1"; }
trap 'FAIL="$FAIL
  - $STEP"' ERR                                      # 한 단계가 실패해도 뒤는 돌지만, 어떤 단계가 옛 자료로 돌았는지 끝에 알린다(2026-12-22 고침)
[ "$(date +%u)" -le 5 ] && [ "$(date +%H%M)" -lt 1540 ] && [ "$(date +%H%M)" -ge 0800 ] && echo "!! 아직 15:40 전입니다. 오늘 값이 덜 끝난 채로 들어갑니다. 장이 끝난 뒤에 다시 돌리세요."

step "틱(두 종목, 이틀치)"
uvx --from kwcli python collect/kiwoom_tick_test.py 122630 2 | tail -4
uvx --from kwcli python collect/kiwoom_tick_test.py 233740 2 | tail -4

step "사팔사팔 국내 틱(레버리지 · 인버스 넷, 이틀치)"
for c in 233160 114800 252670 251340; do uvx --from kwcli python collect/kiwoom_tick_test.py $c 2 | tail -1; done

step "사팔사팔 미국 1분봉(야후, 최근 약 30일을 받아 쌓음)"
python3 collect/yahoo_minute.py | tail -3

step "관심 종목 1분봉(이미 받은 날 뒤만)"
for c in $(python3 -c "import json; print(' '.join(x['code'] for x in json.load(open('web/watchlist.json', encoding='utf-8'))['codes']))"); do
  printf '%s ' "$c"; uvx --from kwcli python collect/kiwoom_minute.py "$c" --recent | sed -n 1p
done

step "지수 1분봉(코스피 · 코스닥, §4-54 밤 판정의 15:19 값)"
for c in 001 101; do uvx --from kwcli python collect/kiwoom_index_minute.py $c | sed -n 1p; done

step "ETF 목록과 일봉(네이버 공개 시세, 2019-11부터 · 15:40 전에는 오늘 줄을 저장하지 않음)"
python3 collect/naver_etf.py --all | tail -1

step "지수 · VIX 일봉(네이버, 밤 층 판정과 시험대가 씀 · VIX는 S&P500 거래일에 맞춤)"
python3 collect/naver_index.py

step "새 정보(§4-55): 프로그램매매 · 투자자별 순매수 · 1시간봉 · 해외(판단에는 아직 쓰지 않음, 쌓기만)"
uvx --from kwcli python collect/kiwoom_program.py | tail -4
for i in KOSDAQ FUT KOSPI; do python3 collect/newinfo.py flow $i 20260101 | tail -1; done
python3 collect/newinfo.py world | tail -2; python3 collect/newinfo.py hour | sed -n 1p | cut -c1-120
python3 collect/newinfo.py etfday | tail -1      # 추천 구성 계산(sim/day_strats/t5_final.py · 수익 시뮬레이터)이 읽는 일봉. 빠지면 그 숫자가 조용히 낡는다(팀 7 감사 A2)

step "오를 확률"
PYTHONPATH=. uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python sim/study_dayup.py collect/data | tail -2 | cut -c1-160

step "보정 기준(해마다 앞의 해들로 다시 고름, §4-35)"
python3 -m sim.recal | sed -n '1p;$p' | cut -c1-200

step "새 기본 규칙의 기준(크게 오른 시작 · 해마다 앞의 해들로, §4-39)"
python3 -m sim.rethink | sed -n -e '1,4p' -e '/못박은/p' | cut -c1-200      # 못박은 기준(PIN)과 그 경고 줄은 표 뒤에 찍히므로 따로 보인다

step "자료 점검(추천 구성이 읽는 파일이 새것이고 서로 맞는가 · 지난 값이 바뀌었는가. '확인'이 있으면 끝에 알린다)"
python3 -m sim.datacheck --net

step "장부"
python3 -m sim.ledger

step "그림자 매매 맞대기(§4-46, 오늘 받은 실시간 원본 → 일봉 · 저장된 판단 값)"
for f in collect/data/shadow/live_record_2*.jsonl; do                # 아직 맞대지 않은 날을 모두(자정이 넘어 돌리거나 하루 건너뛴 경우)
  d=$(basename "$f" .jsonl); d=${d#live_record_}
  { [ "$d" = "$(date +%Y%m%d)" ] || [ ! -f "collect/data/shadow/shadow_${d}_reconcile.jsonl" ]; } || continue
  python3 -m live.shadow reconcile --day "$d" | grep -v '^   기록:'
done

step "실시간 대 백테스트 일치 장부(실제 날마다 네 시가 · 오를 가능성 · 간격 · 넣는 돈 · 밤 판정을 장 뒤 값과 칸마다, 지난 날도 다시 · 주문 없음)"
PYTHONPATH=. uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -W ignore -m sim.parity --deep | tail -40 | cut -c1-220      # '!!' 줄이 어긋난 칸이다. collect/data/shadow/parity.json에 쌓는다

step "달력 표시(배당락일 · 미국 휴장 뒤 · 긴 휴장 뒤): 표시가 붙은 날은 판단 값 두 벌을 적는다(기록만, 판정 · 장부는 공식 값)"
PYTHONPATH=. uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -W ignore -m sim.calflags --record      # collect/data/shadow/calflags.json에 쌓는다(2027-12 말에 한 번 본다)

step "사팔사팔 후보 지켜보기(§4-45, 2026-12-18 뒤의 새 날만 · 종목 평균 합)"
printf '장 끝 들고 가기(3%%)  '; python3 -m sim.sapal_eval sim/sapal_strats/f1_close.py --params '{"thr": 3.0}' --after 20261218 | tail -1
printf '30분 고점 돌파 타기   '; python3 -m sim.sapal_eval sim/sapal_strats/f4_brk2.py --after 20261218 | tail -1
printf '다른 지수 보고 거르기 '; python3 -m sim.sapal_eval sim/sapal_strats/f5_xskip.py --params '{"g": 6, "win": 1200}' --after 20261218 | tail -1

step "사팔사팔 최종 후보 지켜보기(§4-52, 2026-12-22 뒤의 새 날만 · 1분봉 · 묶음 하나 = 계좌 1% · 주문 없음)"
echo '최종 후보(깊은 과매도에서만 사서 한꺼번에 팖)'; python3 -m sim.sapal_min sim/sapal_strats/k_final.py --from 20261222 | tail -3 | cut -c1-200      # 잠근 기간(~ 12-21)을 본 뒤 고치지 않았다. 규칙을 고치면 이 날짜를 그날로 옮긴다
echo '처음 규칙(같은 날 · 비교)'; python3 -m sim.sapal_min sim/sapal_strats/m_base.py --from 20261222 | tail -3 | cut -c1-200
echo "사는 날 / 쉬는 날로 나눠(§4-63, 날마다)"; python3 -m sim.sapal_buyday --new 20261222 | cut -c1-200

step "새 자리 지켜보기(§4-54, 2026-12-22 뒤의 새 날만 · 주문 없음)"
python3 -m sim.newseat | tail -14
python3 -m live.alerts            # 멈춤 규칙 알림(가상 장부의 고점 대비 · 낮 거래 누적 검사). 알리기만 한다(§4-59)

if [ -e collect/data/shadow/mock_state.json ]; then
  step "모의 주문 맞대기(§4-66, 모의 서버에 낸 주문 대 가상 장부 · 읽기만 · 손익은 실제 수수료로 다시 셈)"
  python3 -m live.mock report || true
fi

step "9시 전 예상체결가의 오차와 실제 9시 1분 비용(§4-60, 20일 쌓아 R8 · R9를 가림 · 주문 없음)"
PYTHONPATH=. uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -W ignore -m sim.preopen_err --judge | tail -24 | cut -c1-200

if [ "${1:-}" != "--no-web" ]; then
  step "웹페이지"
  python3 -m web.build
  echo "열기: open web/out/index.html"
fi

step "내일 아침에 필요한 것(전원 · 자료 · 그해의 기준 · 디스크 — 읽기만, 나쁘면 알림)"
python3 -m live.preflight --stage eve --notify || true

if [ -n "$FAIL" ]; then
  echo; echo "!! 실패한 단계가 있습니다. 그 자료를 쓰는 뒤 단계는 옛 자료로 돌았습니다:$FAIL"
  python3 -m live.notify warn "장 뒤 묶음(daily.sh)" "실패한 단계가 있음:$(echo "$FAIL" | tr '\n' ' ')" --key daily --source daily > /dev/null 2>&1 || true
  exit 1
fi
echo; echo "모든 단계가 끝났습니다."
