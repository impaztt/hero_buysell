#!/bin/bash
# 평일 장중 그림자 매매(주문 없음, docs/handoff.md §4-46). launchd가 평일 08:35에 띄운다(live/install_shadow.sh로 설치).
#   1. 1초 판정 모델을 미리 배운다(sim.fastpup --prepare, 약 10초)
#   2. 키움 실시간 시세에 붙어 그날의 판정 · 가상 매수 · 가상 매도를 기록한다(live.shadow live, 15:40까지)
# 기록: collect/data/shadow/run_<날>.txt(이 스크립트의 출력), shadow_<날>_live.jsonl, summary_<날>_live.json, live_record_<날>.jsonl
# 멈추려면: collect/data/shadow/OFF 파일을 만든다(그날부터 띄우지 않음). 새 가상 매수만 막으려면 collect/data/shadow/STOP.
set -u
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONPATH=.
D=$(date +%Y%m%d)
DIR=collect/data/shadow
mkdir -p "$DIR"
LOG="$DIR/run_$D.txt"
EXTRA=""
if [ -n "${SHADOW_UNTIL:-}" ]; then                                 # 시험: SHADOW_UNTIL=HHMMSS ./live/run_shadow.sh (주말 · 시각 검사를 건너뜀)
  EXTRA="--test --until $SHADOW_UNTIL"
else
  [ "$(date +%u)" -ge 6 ] && { echo "$(date +%T) 주말이라 돌리지 않음" >> "$LOG"; exit 0; }
  [ -f "$DIR/OFF" ] && { echo "$(date +%T) OFF 파일이 있어 돌리지 않음" >> "$LOG"; exit 0; }
  [ "$(date +%H%M)" -ge 1540 ] && { echo "$(date +%T) 장이 끝난 뒤라 돌리지 않음(맥이 잠들어 있다가 깬 경우)" >> "$LOG"; exit 0; }
fi
pgrep -f "live.shadow live" > /dev/null && { echo "$(date +%T) 이미 돌고 있음" >> "$LOG"; exit 0; }
{
  echo "== $(date +%T) 1초 판정 준비"
  uv run --quiet --with numpy --with scikit-learn python -W ignore -m sim.fastpup --prepare 2>&1 | tail -2
  echo "== $(date +%T) 그림자 매매 시작(주문 없음, 시세만 받음)"
  caffeinate -i uvx --from kwcli python -m live.shadow live $EXTRA
  echo "== $(date +%T) 끝. 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile)."
} >> "$LOG" 2>&1
