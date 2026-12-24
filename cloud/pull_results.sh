#!/bin/bash
# 서버 → 노트북: 서버가 쌓은 기록 · 자료를 당겨 온다(노트북에서 웹페이지 · 그림을 새로 만들 때). 노트북의 더 새 파일은 덮지 않는다.
#   cloud/pull_results.sh <사용자@서버> [서버의 저장소 폴더, 기본 hero_buysell]
# 당겨 온 뒤: python3 -m web.build && python3 -m web.sim.build_sapal && python3 -m web.sim.build
set -eu
H=${1:?사용법: cloud/pull_results.sh 사용자@서버 [서버의 저장소 폴더]}; R=${2:-hero_buysell}
cd "$(dirname "$0")/.."
rsync -az --update --stats \
  --exclude 'team[0-9]*/' --exclude 'sapal_team[0-9]*/' --exclude 'day_team/' --exclude 'day_eval_cache.pkl' \
  --exclude 'shadow/live.lock' --exclude 'shadow/heartbeat*.json' --exclude '*_keys.txt' --exclude '*token*.json' --exclude '.env*' \
  "$H:$R/collect/data/" collect/data/
echo "끝. 최근 알림: python3 -m live.notify --tail 20"
