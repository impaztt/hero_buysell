#!/bin/bash
# 리눅스 서버(우분투 22.04 · 24.04)에서 사용자가 돌린다: 도구 → 시간대 → 파이썬 패키지 → 시험 → 자동 실행 등록 파일.
#   cloud/setup_server.sh            도구 · 시간대 · 패키지 · 시험까지. 등록 파일은 cloud/out/ 에 만들기만 한다
#   cloud/setup_server.sh --install  위에 더해 systemd에 등록하고 타이머를 켠다(평일 08:35 그림자 매매 · 15:50 장 뒤 묶음). 주문은 없다
#   cloud/setup_server.sh --remove   타이머를 끄고 등록을 지운다(모의 주문기 것도 같이)
#   cloud/setup_server.sh --install-mock   모의 주문기(키움 모의투자 서버 전용)를 평일 08:40에 띄우는 타이머만 등록한다. --install과 따로다(저절로 같이 등록되지 않는다)
#   cloud/setup_server.sh --remove-mock    모의 주문기 타이머만 끄고 지운다
#   cloud/setup_server.sh --install-board [주소]   상황판(읽기 전용 화면, 주문 없음)을 늘 띄워 둔다. 주소를 안 주면 이 서버 안에서만(127.0.0.1) 열린다.
#                                                  휴대전화로 보려면 내 기기끼리의 사설망 주소를 준다(예: tailscale ip -4 가 알려 주는 100.x.y.z). 공인 주소 · 0.0.0.0은 받지 않는다
#   cloud/setup_server.sh --remove-board   상황판만 끄고 지운다
# 키는 다루지 않는다: 키움 키는 사용자가 이 서버의 터미널에서 직접 넣는다(cloud/README.md 3번).
# 2026-12-25에 만들었고 리눅스에서 아직 돌려 보지 않았다. 처음 돌릴 때 나오는 오류는 그대로 알려 주면 고친다.
set -eu
[ "$(uname -s)" = Linux ] || { echo "리눅스 서버에서 돌린다(맥에서는 live/install_shadow.sh)"; exit 1; }
cd "$(dirname "$0")/.."
ROOT=$(pwd); U=$(id -un); H=$HOME; OUT=cloud/out
UNITS="hero-shadow.service hero-shadow.timer hero-daily.service hero-daily.timer"
MOCK_UNITS="hero-mock.service hero-mock.timer"                    # 모의 주문기: --install-mock으로만 등록한다
BOARD_UNITS="hero-board.service"                                  # 상황판(읽기 전용): --install-board로만 등록한다
if [ "${1:-}" = "--remove" ]; then
  sudo systemctl disable --now hero-shadow.timer hero-daily.timer hero-mock.timer hero-board.service 2> /dev/null || true
  for u in $UNITS $MOCK_UNITS $BOARD_UNITS; do sudo rm -f "/etc/systemd/system/$u"; done
  sudo systemctl daemon-reload
  echo "등록을 지웠다(돌고 있는 것이 있으면: sudo systemctl stop hero-shadow.service hero-mock.service)"; exit 0
fi
if [ "${1:-}" = "--remove-board" ]; then
  sudo systemctl disable --now hero-board.service 2> /dev/null || true
  for u in $BOARD_UNITS; do sudo rm -f "/etc/systemd/system/$u"; done
  sudo systemctl daemon-reload
  echo "상황판 등록을 지웠다(화면을 보는 열쇠까지 없애려면: rm ~/.config/hero_buysell/board_token)"; exit 0
fi
if [ "${1:-}" = "--install-board" ]; then
  BIND="${2:-127.0.0.1}"
  # 공개 인터넷으로 열리는 주소는 등록 전에 거절한다(프로그램도 뜰 때 한 번 더 본다)
  python3 -c 'import sys; from web.board import server as S
try:
    S.check_bind(sys.argv[1])
except S.Refuse as e:
    sys.exit("등록하지 않음: %s" % e)' "$BIND"
  mkdir -p "$OUT"
  for u in $BOARD_UNITS; do sed -e "s|@USER@|$U|g" -e "s|@ROOT@|$ROOT|g" -e "s|@HOME@|$H|g" -e "s|@BIND@|$BIND|g" "cloud/systemd/$u" > "$OUT/$u"; sudo cp "$OUT/$u" /etc/systemd/system/; done
  sudo systemctl daemon-reload
  sudo systemctl enable hero-board.service
  sudo systemctl restart hero-board.service
  sleep 2; systemctl --no-pager --lines=0 status hero-board.service || true
  if [ "$BIND" = 127.0.0.1 ] || [ "$BIND" = localhost ] || [ "$BIND" = ::1 ]; then
    echo "상황판을 등록함: 이 서버 안에서만 열린다(http://127.0.0.1:8787). 휴대전화로 보는 법은 cloud/README.md '상황판'"
  else
    echo "상황판을 등록함. 휴대전화(같은 사설망에 든 기기)에서 아래 주소를 한 번 연다 — 그 뒤로는 열쇠 없이 열린다. 이 주소는 남에게 주지 않는다:"
    echo "  http://$BIND:8787$(python3 -m web.board.server --link | tail -1)"
  fi
  echo "끄기: cloud/setup_server.sh --remove-board · 상태: systemctl status hero-board.service"
  exit 0
fi
if [ "${1:-}" = "--remove-mock" ]; then
  sudo systemctl disable --now hero-mock.timer 2> /dev/null || true
  for u in $MOCK_UNITS; do sudo rm -f "/etc/systemd/system/$u"; done
  sudo systemctl daemon-reload
  echo "모의 주문기 등록을 지웠다(돌고 있으면: sudo systemctl stop hero-mock.service · 모의 계좌에 든 것은 cloud/mock.sh flatten)"; exit 0
fi
if [ "${1:-}" = "--install-mock" ]; then
  F="$H/.config/hero_buysell/kiwoom_demo.env"                     # 값은 읽지 않는다: 있는지와 권한만 본다
  [ -f "$F" ] || { echo "모의 전용 키 파일이 없다: $F (cloud/README.md '모의 주문기')"; exit 1; }
  [ "$(ls -ld "$F" | cut -c5-10)" = "------" ] || { echo "다른 계정이 읽을 수 있다: chmod 600 $F"; exit 1; }
  [ -f /etc/systemd/system/hero-shadow.timer ] || echo "!! 그림자 매매 타이머가 등록돼 있지 않다 — 모의 주문기는 그림자 매매가 쓰는 장부를 따라 낸다(cloud/setup_server.sh --install 이 먼저다)"
  mkdir -p "$OUT"
  for u in $MOCK_UNITS; do sed -e "s|@USER@|$U|g" -e "s|@ROOT@|$ROOT|g" -e "s|@HOME@|$H|g" "cloud/systemd/$u" > "$OUT/$u"; sudo cp "$OUT/$u" /etc/systemd/system/; done
  sudo systemctl daemon-reload
  sudo systemctl enable --now hero-mock.timer
  systemctl list-timers 'hero-*' --no-pager || true
  echo "모의 주문기를 등록함(평일 08:40, 키움 모의투자 서버 전용). 끄기: cloud/setup_server.sh --remove-mock · 비상 멈춤: touch collect/data/shadow/MOCK_OFF"
  exit 0
fi
echo "== 1. 도구"
sudo apt-get update -qq
sudo apt-get install -y -qq git curl rsync chrony ca-certificates procps locales python3 > /dev/null
sudo locale-gen en_US.UTF-8 > /dev/null 2>&1 || true
echo "== 2. 시간대(서울)와 시각 맞춤"
sudo timedatectl set-timezone Asia/Seoul
timedatectl | grep -E "Time zone|synchronized" || true
echo "== 3. uv와 키움 도구(kwcli)"
export PATH="$H/.local/bin:$PATH"
export UV_PYTHON=3.13                                            # 맥에서 판정 · 수집에 쓰는 파이썬과 같은 줄기
command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.13 > /dev/null 2>&1 || true
uv tool install kwcli > /dev/null 2>&1 || uv tool upgrade kwcli > /dev/null 2>&1 || true
command -v kiwoomcli > /dev/null && echo "kiwoomcli: $(command -v kiwoomcli)" || echo "!! kiwoomcli가 안 보임 — uv tool install kwcli 를 직접 돌려 본다"
echo "== 4. 판정에 쓰는 패키지(맥과 같은 버전으로 고정)"
uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -c "import sys, numpy, sklearn; print('python', sys.version.split()[0], '· numpy', numpy.__version__, '· scikit-learn', sklearn.__version__)"
echo "== 5. 시험(받아 둔 자료가 없어도 돈다, 몇 분). 맥을 흉내 내는 시험은 리눅스에서 실패할 수 있다 — 마지막 줄을 알려 준다"
python3 -W ignore -m unittest discover -s tests 2>&1 | tail -4 || true
echo "== 6. 자동 실행 등록 파일 → $OUT/"
mkdir -p "$OUT" collect/data/shadow
for u in $UNITS $MOCK_UNITS; do sed -e "s|@USER@|$U|g" -e "s|@ROOT@|$ROOT|g" -e "s|@HOME@|$H|g" "cloud/systemd/$u" > "$OUT/$u"; done
for u in $BOARD_UNITS; do sed -e "s|@USER@|$U|g" -e "s|@ROOT@|$ROOT|g" -e "s|@HOME@|$H|g" -e "s|@BIND@|127.0.0.1|g" "cloud/systemd/$u" > "$OUT/$u"; done
if [ "${1:-}" = "--install" ]; then
  for u in $UNITS; do sudo cp "$OUT/$u" /etc/systemd/system/; done
  sudo systemctl daemon-reload
  sudo systemctl enable --now hero-shadow.timer hero-daily.timer
  systemctl list-timers 'hero-*' --no-pager || true
  echo "등록함. 노트북의 자동 실행은 꺼 두어야 한다(실시간 연결은 키 하나에 하나): 노트북에서 touch collect/data/shadow/OFF"
  echo "모의 주문기는 같이 등록되지 않았다. 모의 전용 키 파일을 두고 cloud/mock.sh check 가 된 뒤에: cloud/setup_server.sh --install-mock"
  echo "상황판(휴대전화로 보는 화면)도 같이 등록되지 않았다: cloud/setup_server.sh --install-board [사설망 주소]"
else
  echo "등록은 하지 않았다. 키 등록 · 자료 옮기기 · 연결 시험(cloud/README.md 3 ~ 5번) 뒤에: cloud/setup_server.sh --install"
fi
