#!/bin/bash
# 그림자 매매를 평일 08:35에 자동으로 띄우도록 macOS launchd에 등록한다(이 맥의 사용자 계정에만, 관리자 권한 없음).
#   ./live/install_shadow.sh                 등록(평일 08:35 그림자 매매). 돌고 있는 그림자 매매를 끝내므로 장이 끝난 뒤(15:40 뒤)에만 한다
#   ./live/install_shadow.sh --watch         지킴이만 등록: 1분마다 + 평일 08:20에 live/watch.sh(장 전 점검 · 장중 '받고 있는가'를 보고 맥 알림. 읽기만 한다)
#                                            그림자 매매 등록은 건드리지 않으므로 장중에 해도 된다
#   ./live/install_shadow.sh --remove-watch  지킴이만 해제
#   ./live/install_shadow.sh --remove        둘 다 해제
#   ./live/install_shadow.sh --status        상태
# 맥이 켜져 있고 로그인되어 있어야 돈다. 08:35에 잠들어 있으면 깬 뒤에 띄운다(08:00 전 · 15:40 뒤면 그날은 건너뜀).
# 장중에 프로그램이 죽으면 live/run_shadow.sh가 스스로 다시 띄운다(연달아 죽으면 3분 남짓까지: 보통 때 다섯 번, 여는 · 닫는 시각 둘레는 아홉 번). 일부러 멈출 때는 collect/data/shadow/OFF 파일을 먼저 만든다.
# 잠든 맥을 깨우는 것은 관리자 권한이 필요해 여기서 하지 않는다. 사용자가 한 번만: sudo pmset repeat wakeorpoweron MTWRF 08:35:30
#   08:35 '직후'인 까닭: launchd는 자는 동안 지나간 예약을 깨는 순간에 띄운다 → run_shadow.sh가 바로 떠서 잠을 막는다(caffeinate. 덮개를 닫았으면 충전기가 있을 때만).
#   더 일찍 깨우면 그때 잠을 막는 것이 없어 다시 잠든다(이 맥은 쉬면 1분 뒤 잠드는 설정). 지킴이(--watch)를 등록했으면 08:20:30으로 해도 된다:
#   지킴이의 08:20 예약이 깨는 순간에 떠서 08:37쯤까지 잠을 막고, 띄우기 전 점검을 15분 일찍 한다. 지금 무엇을 권하는지는 python3 -m live.preflight 가 알려 준다.
# 키움 실시간은 키 하나에 연결 하나라서, 장중에 다른 `kiwoomcli … streams` 명령을 띄우면 이 연결이 끊긴다(다시 붙는다).
set -eu
LABEL=com.hero-buysell.shadow
WLABEL=com.hero-buysell.watch
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
WPLIST="$HOME/Library/LaunchAgents/$WLABEL.plist"
GUI="gui/$(id -u)"
head_xml() {
  echo '<?xml version="1.0" encoding="UTF-8"?>'
  echo '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
  echo '<plist version="1.0"><dict>'
}
tail_xml() {
  echo "  <key>StandardOutPath</key><string>$REPO/collect/data/shadow/launchd.out</string>"
  echo "  <key>StandardErrorPath</key><string>$REPO/collect/data/shadow/launchd.err</string>"
  echo '</dict></plist>'
}
weekdays() {                                                          # weekdays <시> <분>
  echo '  <key>StartCalendarInterval</key><array>'
  for w in 1 2 3 4 5; do echo "    <dict><key>Weekday</key><integer>$w</integer><key>Hour</key><integer>$1</integer><key>Minute</key><integer>$2</integer></dict>"; done
  echo '  </array>'
}
case "${1:-}" in
  --remove)
    launchctl bootout "$GUI/$LABEL" 2>/dev/null || true
    launchctl bootout "$GUI/$WLABEL" 2>/dev/null || true
    rm -f "$PLIST" "$WPLIST"; echo "해제했습니다: $LABEL · $WLABEL"; exit 0 ;;
  --remove-watch)
    launchctl bootout "$GUI/$WLABEL" 2>/dev/null || true
    rm -f "$WPLIST"; echo "해제했습니다: $WLABEL"; exit 0 ;;
  --status)
    launchctl print "$GUI/$LABEL" 2>/dev/null | grep -E "state|last exit|runs" || echo "그림자 매매: 등록되어 있지 않습니다"
    launchctl print "$GUI/$WLABEL" 2>/dev/null | grep -E "state|last exit|runs" | sed 's/^/  지킴이 /' || true
    [ -f "$WPLIST" ] || echo "지킴이: 등록되어 있지 않습니다(등록: $0 --watch)"
    exit 0 ;;
  --watch)
    mkdir -p "$HOME/Library/LaunchAgents" "$REPO/collect/data/shadow"
    {
      head_xml
      echo "  <key>Label</key><string>$WLABEL</string>"
      echo "  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$REPO/live/watch.sh</string></array>"
      echo '  <key>StartInterval</key><integer>60</integer>'
      weekdays 8 20                                                   # 1분 간격은 자는 동안 지나가면 그냥 빠진다. 달력 예약은 깨는 순간에 뜬다
      echo '  <key>AbandonProcessGroup</key><true/>'                  # watch.sh가 끝나도 08:37까지 걸어 둔 caffeinate를 죽이지 않게
      tail_xml
    } > "$WPLIST"
    plutil -lint "$WPLIST" > /dev/null
    launchctl bootout "$GUI/$WLABEL" 2>/dev/null || true
    launchctl bootstrap "$GUI" "$WPLIST"
    echo "등록했습니다: 1분마다 $REPO/live/watch.sh (점검 · 알림만. 그림자 매매 등록은 그대로)"
    echo "알림이 뜨는지 시험: python3 -m live.notify --test · 해제: $0 --remove-watch"
    exit 0 ;;
  "") ;;
  *) echo "모르는 옵션: $1"; exit 2 ;;
esac
mkdir -p "$HOME/Library/LaunchAgents" "$REPO/collect/data/shadow"
{
  head_xml
  echo "  <key>Label</key><string>$LABEL</string>"
  echo "  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$REPO/live/run_shadow.sh</string></array>"
  weekdays 8 35
  tail_xml
} > "$PLIST"
plutil -lint "$PLIST" > /dev/null
launchctl bootout "$GUI/$LABEL" 2>/dev/null || true
launchctl bootstrap "$GUI" "$PLIST"
echo "등록했습니다: 평일 08:35 $REPO/live/run_shadow.sh"
echo "기록: $REPO/collect/data/shadow/run_<날>.txt · 해제: $0 --remove · 지킴이(점검 · 알림)도 쓰려면: $0 --watch"
