#!/bin/bash
# 서버에서 장 뒤 묶음(systemd가 평일 15:50에 띄운다, cloud/README.md). 주문 없음.
#   휴장일 표에 있는 날은 건너뛰고, 그림자 매매가 아직 돌고 있으면 끝날 때까지 기다린 뒤(늦게 닫는 날) ./daily.sh 를 돌린다.
#   출력: collect/data/shadow/daily_<날>.txt
set -u
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONPATH=.
export UV_PYTHON=${UV_PYTHON:-3.13}                                      # 맥에서 판정 · 수집에 쓰는 파이썬과 같은 줄기(3.13)
D=$(date +%Y%m%d)
mkdir -p collect/data/shadow
LOG="collect/data/shadow/daily_$D.txt"
[ "$(date +%u)" -ge 6 ] && exit 0
if OFFDAY=$(python3 -m live.preflight --holiday "$D" 2> /dev/null); then     # 끝난 값 0: 휴장일 표에 있는 날(어림한 날 2 · 없는 날 1은 돌린다)
  echo "$(date +%T) 휴장일($OFFDAY)이라 돌리지 않음" >> "$LOG"; exit 0
fi
for i in $(seq 1 240); do                                                     # 그림자 매매가 끝날 때까지(최대 2시간. 수능일은 16:40쯤 끝난다)
  pgrep -f '^([^ ]*/)?[Pp]ython[0-9.]* ([^ ]+ )*-m live\.shadow live' > /dev/null || break      # live/run_shadow.sh의 PROC와 같은 꼴
  [ "$i" = 1 ] && echo "$(date +%T) 그림자 매매가 끝나기를 기다린다" >> "$LOG"
  sleep 30
done
echo "== $(date +%T) 장 뒤 묶음 시작" >> "$LOG"
./daily.sh --no-web >> "$LOG" 2>&1                                      # 웹페이지는 보는 쪽(노트북)에서 만든다: cloud/pull_results.sh 뒤에
RC=$?
echo "== $(date +%T) 장 뒤 묶음 끝(끝난 값 $RC)" >> "$LOG"
exit $RC
