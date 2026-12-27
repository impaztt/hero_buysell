#!/bin/bash
# 모의 전용 키 파일 읽기(키 저장소가 없는 서버, cloud/README.md '모의 주문기'). source로만 쓴다: . live/mock_env.sh && mock_env
#   live/run_mock.sh · cloud/mock.sh가 모의 주문기를 띄우기 직전에 부른다. 파일의 값은 찍지 않는다.
#   파일이 없으면 아무것도 건드리지 않는다(맥: 키체인의 모의 등록으로 뜬다).
#   파일이 있으면: 실전 키 이름과 등록 이름을 이 셸에서 지우고, 파일에서 모의용 세 이름만 꺼내 MOCK_KEYS=env와 같이 내보낸다.
# 돌려주는 값: 0 됨(파일이 없거나 읽음) · 3 파일이 잘못됨(까닭은 MOCK_ENV_WHY). 3이면 모의 키도 내보내지 않는다.
mock_env() {
  MOCK_ENV_WHY=""
  local f="${MOCK_ENV_FILE:-$HOME/.config/hero_buysell/kiwoom_demo.env}" k v
  [ -f "$f" ] || return 0
  unset APP_KEY APP_SECRET APP_KEY_MOCK APP_SECRET_MOCK KIWOOM_MODE KIWOOM_PROFILE MOCK_PROFILE MOCK_KEYS KIWOOM_ACCESS_TOKEN KIWOOM_ACCESS_TOKEN_EXPIRES_AT
  if [ "$(ls -ld "$f" | cut -c5-10)" != "------" ]; then
    MOCK_ENV_WHY="모의 전용 키 파일을 다른 계정이 읽을 수 있음 — chmod 600 으로 막는다($f)"; return 3
  fi
  if grep -Eq '^[[:space:]]*(export[[:space:]]+)?(APP_KEY|APP_SECRET)[[:space:]]*=' "$f"; then
    MOCK_ENV_WHY="모의 전용 키 파일에 실전 키 이름(APP_KEY · APP_SECRET)이 있음 — 모의 키는 APP_KEY_MOCK · APP_SECRET_MOCK으로만 적는다"; return 3
  fi
  while IFS='=' read -r k v || [ -n "$k" ]; do
    v=${v%$'\r'}
    case "$k" in KIWOOM_MODE|APP_KEY_MOCK|APP_SECRET_MOCK) export "$k=$v" ;; esac
  done < "$f"
  export MOCK_KEYS=env
  return 0
}
