#!/bin/bash
# 서버에서 모의 주문기의 손 명령을 모의 전용 키 파일로 돌린다(키움 모의투자 서버 전용. 실전 키는 이 프로세스에 넣지 않는다).
#   cloud/mock.sh check      모의 서버 · 조회가 되는지(주문 없음)
#   cloud/mock.sh probe      1주 접수 → 취소(끝에 --fill: 1주 사서 팔기)
#   cloud/mock.sh flatten    모의 계좌의 두 종목을 시장가로 모두 판다
#   cloud/mock.sh run        장부를 따라 낸다(./live/run_mock.sh와 같다. 날마다 저절로는 cloud/setup_server.sh --install-mock)
# plan · report는 키가 필요 없다: python3 -m live.mock plan
set -u
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" PYTHONPATH=. UV_PYTHON="${UV_PYTHON:-3.13}"
. live/mock_env.sh
mock_env || { echo "!! $MOCK_ENV_WHY"; exit 3; }
[ "${MOCK_KEYS:-}" = env ] || { echo "!! 모의 전용 키 파일이 없음: ~/.config/hero_buysell/kiwoom_demo.env (cloud/README.md '모의 주문기')"; exit 3; }
[ "${1:-}" = run ] && { shift; exec ./live/run_mock.sh "$@"; }
exec uvx --from kwcli python -m live.mock "$@"
