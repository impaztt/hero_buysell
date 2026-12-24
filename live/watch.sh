#!/bin/bash
# 지킴이(팀 8 ops). 등록하면 launchd가 1분마다 띄운다(사용자가 직접: ./live/install_shadow.sh --watch). 등록하지 않아도 손으로 돌릴 수 있다.
# 읽고 알리기만 한다: 주문 없음 · 키움에 붙지 않음 · 그림자 매매를 띄우거나 끄지 않는다(죽었을 때 다시 띄우는 것은 live/run_shadow.sh가 한다).
#   08:19 ~ 08:34  띄우기 전 점검 한 번(live.preflight --stage early) + 08:36까지 잠 막기(충전기가 있을 때만 듣는다)
#   08:50 ~ 08:59  뜬 뒤 점검 한 번(--stage late): 프로그램이 떴는가, 시세를 받는가, 판정 준비가 됐는가 → 09:00 전에 손쓸 수 있게
#   08:36 ~ 15:40  1분마다 '지금 받고 있는가'(live.health). 나쁘면 알림(같은 일은 10분에 한 번), 풀리면 한 번
#   18:30 ~ 23:59  저녁에 한 번: 다음 장 날 아침에 필요한 것(--stage eve) — 그때까지 ./daily.sh 를 안 돌렸으면 알린다. ./daily.sh 끝에서도 부른다
# 기록: collect/data/shadow/preflight_<날>_<단계>.txt, watch_<날>.txt · 알림: collect/data/shadow/notify.jsonl + 맥 알림
set -u
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONPATH=.
[ "$(date +%u)" -ge 6 ] && exit 0
HM=$(date +%H%M)
{ [ "$HM" -lt 0819 ] || { [ "$HM" -ge 1541 ] && [ "$HM" -lt 1830 ]; }; } && exit 0
D=$(date +%Y%m%d)
DIR=collect/data/shadow
mkdir -p "$DIR"
once() {                                                            # once <단계>: 오늘 아직 안 했으면 참(표시 파일을 남긴다)
  [ -f "$DIR/preflight_${D}_$1.txt" ] && return 1
  : > "$DIR/preflight_${D}_$1.txt"
}
if [ "$HM" -lt 0835 ]; then
  if once early; then
    caffeinate -is -t 1020 &                                        # 08:37쯤까지 깨어 있게(깨우기 예약으로 08:20:30에 깬 맥이 08:35 전에 다시 잠들지 않도록). 배터리 + 덮개 닫힘이면 못 막는다
    python3 -m live.preflight --stage early --notify > "$DIR/preflight_${D}_early.txt" 2>&1
  fi
  exit 0
fi
if [ "$HM" -ge 0850 ] && [ "$HM" -lt 0900 ] && once late; then
  python3 -m live.preflight --stage late --notify > "$DIR/preflight_${D}_late.txt" 2>&1
  # 끝난 값 5 = 띄우는 중이라 아직 볼 수 없었다(08:50 ~ 08:59에 깬 맥): 하루 한 번의 기회를 쓰지 않고 다음 1분에 다시 한다(검토 4 b6)
  [ "$?" -eq 5 ] && mv -f "$DIR/preflight_${D}_late.txt" "$DIR/preflight_${D}_late_wait.txt"
fi
if [ "$HM" -ge 0836 ] && [ "$HM" -lt 1541 ]; then
  S=$(python3 -m live.health --notify 2>&1); RC=$?
  [ "$RC" -ne 0 ] && echo "$S" >> "$DIR/watch_$D.txt"               # 나쁠 때만 적는다(하루 400줄을 쌓지 않게)
fi
if [ "$HM" -ge 1830 ] && once eve; then
  python3 -m live.preflight --stage eve --notify > "$DIR/preflight_${D}_eve.txt" 2>&1
fi
exit 0
