#!/bin/bash
# 리눅스 서버(우분투 22.04 · 24.04)에서 사용자가 돌린다: 도구 → 시간대 → 파이썬 패키지 → 시험 → 자동 실행 등록 파일.
#   cloud/setup_server.sh            도구 · 시간대 · 패키지 · 시험까지. 등록 파일은 cloud/out/ 에 만들기만 한다
#   cloud/setup_server.sh --install  위에 더해 systemd에 등록하고 타이머를 켠다(평일 08:35 그림자 매매 · 15:50 장 뒤 묶음). 주문은 없다
#   cloud/setup_server.sh --remove   타이머를 끄고 등록을 지운다
# 키는 다루지 않는다: 키움 키는 사용자가 이 서버의 터미널에서 직접 넣는다(cloud/README.md 3번).
# 2026-12-25에 만들었고 리눅스에서 아직 돌려 보지 않았다. 처음 돌릴 때 나오는 오류는 그대로 알려 주면 고친다.
set -eu
[ "$(uname -s)" = Linux ] || { echo "리눅스 서버에서 돌린다(맥에서는 live/install_shadow.sh)"; exit 1; }
cd "$(dirname "$0")/.."
ROOT=$(pwd); U=$(id -un); H=$HOME; OUT=cloud/out
UNITS="hero-shadow.service hero-shadow.timer hero-daily.service hero-daily.timer"
if [ "${1:-}" = "--remove" ]; then
  sudo systemctl disable --now hero-shadow.timer hero-daily.timer 2> /dev/null || true
  for u in $UNITS; do sudo rm -f "/etc/systemd/system/$u"; done
  sudo systemctl daemon-reload
  echo "등록을 지웠다(돌고 있는 그림자 매매가 있으면: sudo systemctl stop hero-shadow.service)"; exit 0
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
for u in $UNITS; do sed -e "s|@USER@|$U|g" -e "s|@ROOT@|$ROOT|g" -e "s|@HOME@|$H|g" "cloud/systemd/$u" > "$OUT/$u"; done
if [ "${1:-}" = "--install" ]; then
  for u in $UNITS; do sudo cp "$OUT/$u" /etc/systemd/system/; done
  sudo systemctl daemon-reload
  sudo systemctl enable --now hero-shadow.timer hero-daily.timer
  systemctl list-timers 'hero-*' --no-pager || true
  echo "등록함. 노트북의 자동 실행은 꺼 두어야 한다(실시간 연결은 키 하나에 하나): 노트북에서 touch collect/data/shadow/OFF"
else
  echo "등록은 하지 않았다. 키 등록 · 자료 옮기기 · 연결 시험(cloud/README.md 3 ~ 5번) 뒤에: cloud/setup_server.sh --install"
fi
