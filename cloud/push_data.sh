#!/bin/bash
# 노트북 → 서버: 받아 둔 자료 가운데 돌리는 데 쓰는 것만 옮긴다(약 1.3GB. 팀 작업 폴더 · 큰 캐시 · 하루치 원본 체결은 뺀다). 키는 옮기지 않는다.
#   cloud/push_data.sh <사용자@서버> [서버의 저장소 폴더, 기본 hero_buysell]
# 서버가 새 자료를 쌓기 시작한 뒤에는 다시 돌리지 않는다(서버의 새 기록을 노트북의 옛 것으로 덮지 않게 --update를 걸어 두었다).
set -eu
H=${1:?사용법: cloud/push_data.sh 사용자@서버 [서버의 저장소 폴더]}; R=${2:-hero_buysell}
cd "$(dirname "$0")/.."
rsync -az --update --stats \
  --include 'team5/' --include 'team5/base.json' --exclude 'team5/*' \
  --exclude 'team[0-9]*/' --exclude 'sapal_team[0-9]*/' --exclude 'day_team/' --exclude 'sapal_summary/' \
  --exclude 'day_eval_cache.pkl' --exclude 'kiwoom_live_trades_*.jsonl' --exclude 'shadow/live.lock' --exclude 'shadow/heartbeat*.json' \
  --exclude '*_keys.txt' --exclude '*token*.json' --exclude '.env*' \
  collect/data/ "$H:$R/collect/data/"
echo "끝. 서버에서: python3 -m sim.datacheck  (자료가 다 왔는지)"
