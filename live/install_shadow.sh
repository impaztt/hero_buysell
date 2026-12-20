#!/bin/bash
# 그림자 매매를 평일 08:35에 자동으로 띄우도록 macOS launchd에 등록한다(이 맥의 사용자 계정에만, 관리자 권한 없음).
#   ./live/install_shadow.sh            등록
#   ./live/install_shadow.sh --remove   해제
#   ./live/install_shadow.sh --status   상태
# 맥이 켜져 있고 로그인되어 있어야 돈다. 08:35에 잠들어 있으면 깬 뒤에 띄운다(15:40 뒤면 그날은 건너뜀).
# 키움 실시간은 키 하나에 연결 하나라서, 장중에 다른 `kiwoomcli … streams` 명령을 띄우면 이 연결이 끊긴다(다시 붙는다).
set -eu
LABEL=com.hero-buysell.shadow
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
GUI="gui/$(id -u)"
case "${1:-}" in
  --remove)
    launchctl bootout "$GUI/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"; echo "해제했습니다: $LABEL"; exit 0 ;;
  --status)
    launchctl print "$GUI/$LABEL" 2>/dev/null | grep -E "state|last exit|runs" || echo "등록되어 있지 않습니다"; exit 0 ;;
esac
mkdir -p "$HOME/Library/LaunchAgents" "$REPO/collect/data/shadow"
{
  echo '<?xml version="1.0" encoding="UTF-8"?>'
  echo '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
  echo '<plist version="1.0"><dict>'
  echo "  <key>Label</key><string>$LABEL</string>"
  echo "  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$REPO/live/run_shadow.sh</string></array>"
  echo '  <key>StartCalendarInterval</key><array>'
  for w in 1 2 3 4 5; do echo "    <dict><key>Weekday</key><integer>$w</integer><key>Hour</key><integer>8</integer><key>Minute</key><integer>35</integer></dict>"; done
  echo '  </array>'
  echo "  <key>StandardOutPath</key><string>$REPO/collect/data/shadow/launchd.out</string>"
  echo "  <key>StandardErrorPath</key><string>$REPO/collect/data/shadow/launchd.err</string>"
  echo '</dict></plist>'
} > "$PLIST"
plutil -lint "$PLIST" > /dev/null
launchctl bootout "$GUI/$LABEL" 2>/dev/null || true
launchctl bootstrap "$GUI" "$PLIST"
echo "등록했습니다: 평일 08:35 $REPO/live/run_shadow.sh"
echo "기록: $REPO/collect/data/shadow/run_<날>.txt · 해제: $0 --remove"
