#!/bin/bash
# 모의 주문기(키움 모의투자 서버 전용, docs/handoff.md §4-66). 사용자가 장날 아침에 손으로 띄운다(맥에는 자동 등록이 없다. 서버에서는 사용자가 hero-mock.timer를 등록했을 때만 저절로 뜬다, cloud/README.md).
#   ./live/run_mock.sh            가상 장부의 주문할 일을 모의 계좌에 따라 낸다(15:40에 스스로 끝난다)
#   ./live/run_mock.sh gen        일반(233740)만. pen이면 퇴직연금 구성(229200)만
# 그림자 매매(실전 등록 · 주문 없음)가 같이 돌고 있어야 한다: 주문기는 그 장부 파일을 읽기만 한다. 실시간 연결을 열지 않으므로 그림자 매매를 끊지 않는다.
# 기록: collect/data/shadow/mock_run_<날>.txt(이 스크립트의 출력) · mock_<날>.jsonl(주문 · 체결) · mock_state.json(낸 것 · 든 것)
# 끝난 값: 0 끝까지 돎 · 3 모의 등록이 없거나 모의 서버가 아님(다시 띄우지 않는다) · 4 이미 도는 것이 있음 · 그 밖은 죽음(15:40 전이면 10초 뒤 다시, 다섯 번까지)
# 키: 맥은 키체인의 모의 등록으로 뜬다. 키 저장소가 없는 서버는 모의 전용 키 파일(~/.config/hero_buysell/kiwoom_demo.env)만 읽어 뜬다 — 실전 키 이름은 이 프로세스에서 지운다(live/mock_env.sh).
# 멈추려면: collect/data/shadow/MOCK_OFF 파일을 만든다(아무것도 새로 내지 않는다). 새 매수만 막으려면 STOP(그림자 매매와 같이 쓴다).
set -u
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONPATH=.
D=$(date +%Y%m%d)
DIR=collect/data/shadow
mkdir -p "$DIR"
LOG="$DIR/mock_run_$D.txt"
ACC="${1:-gen,pen}"
say() { echo "$(date +%H:%M:%S) $1" | tee -a "$LOG"; }
[ -e "$DIR/MOCK_OFF" ] && { say "MOCK_OFF 파일이 있어 띄우지 않음"; exit 0; }
. live/mock_env.sh
mock_env || { say "${MOCK_ENV_WHY:-모의 전용 키 파일을 읽지 못함} — 띄우지 않음"; exit 3; }
[ "${MOCK_KEYS:-}" = env ] && say "모의 전용 키 파일로 띄움(실전 키 이름은 이 프로세스에서 지웠다)"
python3 -c "import sys; from live import preflight as p; sys.exit(0 if p.is_trading('$D') else 7)" 2>/dev/null
case $? in
  0) ;;
  7) say "오늘($D)은 장날이 아님 — 띄우지 않음"; exit 0 ;;
  *) say "달력을 읽지 못함 — 장날로 보고 띄운다" ;;                # 달력 확인이 고장 나도 주문기는 뜬다(휴장일이면 장부에 주문할 일이 없어 아무것도 내지 않는다)
esac
N=0
while :; do
  say "모의 주문기 띄움(계좌 $ACC)"
  uvx --from kwcli python -m live.mock run --acc "$ACC" 2>&1 | tee -a "$LOG"
  RC=${PIPESTATUS[0]}
  say "끝난 값 $RC"
  [ "$RC" = 0 ] || [ "$RC" = 2 ] || [ "$RC" = 3 ] || [ "$RC" = 4 ] && exit "$RC"
  N=$((N + 1))
  [ "$N" -ge 5 ] && { say "다섯 번 죽어 그만둠"; python3 -m live.notify crit "모의 주문기" "다섯 번 죽어 그만둠 — $LOG 를 본다" --key mock:dead > /dev/null 2>&1; exit "$RC"; }
  [ "$(date +%H%M)" -ge 1540 ] && exit "$RC"
  [ -e "$DIR/MOCK_OFF" ] && { say "MOCK_OFF 파일이 있어 다시 띄우지 않음"; exit 0; }
  sleep 10
done
