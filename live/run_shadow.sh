#!/bin/bash
# 평일 장중 그림자 매매(주문 없음, docs/handoff.md §4-46). launchd가 평일 08:35에 띄운다(live/install_shadow.sh로 설치).
#   1. 1초 판정 모델을 미리 배운다(sim.fastpup --prepare, 약 10초)
#   2. 키움 실시간 시세에 붙어 그날의 판정 · 가상 매수 · 가상 매도를 기록한다(live.shadow live, 15:40까지)
# 기록: collect/data/shadow/run_<날>.txt(이 스크립트의 출력), shadow_<날>_live.jsonl, summary_<날>_live.json, live_record_<날>.jsonl
#   시험(SHADOW_UNTIL=HHMMSS)은 run_<날>_test.txt, shadow_<날>_test.jsonl, summary_<날>_test.json, test_record_<날>.jsonl, book_test.json 에 따로 쓴다(그날의 실제 기록을 건드리지 않는다)
# 프로그램의 끝난 값: 0 끝까지 돎 · 스스로 끝냄, 3 키움 등록이 모의 서버(되돌릴 때까지 1분마다 다시 봄), 4 이미 도는 것이 있음(조용히 그만둠), 그 밖은 죽음(다시 띄움: 연달아 여섯 번째부터, 그동안 기다린 합이 190초를 채웠으면 그만둠)
# 시험 실행과 진짜 실행은 같이 돌지 못한다(실시간 연결은 키 하나에 하나). 진짜가 먼저다: 진짜 실행은 떠 있는 시험 실행을 끝내고 뜨고, 진짜가 도는 동안 시험은 뜨지 않는다.
# 멈추려면: collect/data/shadow/OFF 파일을 만든다(그날부터 띄우지 않음). 새 가상 매수만 막으려면 collect/data/shadow/STOP.
# 알림: 급한 일(충전기 없음 · 망 · IP 거절 · 준비 실패 · 장중에 죽음)은 live/notify.py로 맥 알림 + collect/data/shadow/notify.jsonl 에도 남긴다.
set -u
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"              # 절대 경로. 날이 바뀌어 다시 띄울 때 쓴다(상대 경로로 띄웠으면 아래의 cd 뒤에는 "$0"을 찾지 못한다)
# 시험 실행은 명령줄 끝에 --test 를 달고 다시 뜬다: live/health.py · live/preflight.py가 '띄우는 스크립트가 떠 있는가'를 볼 때 시험을 진짜로 세지 않게(검토 5 c1).
# 진짜 실행(launchd · 손으로 띄운 것)은 이 줄을 지나치기만 한다
[ -n "${SHADOW_UNTIL:-}" ] && [ "${1:-}" != "--test" ] && exec /bin/bash "$SELF" --test
# --test 는 위의 줄이 붙이는 표시일 뿐이다. 손으로 --test 를 주면 진짜 실행이 뜨는데 명령줄은 시험처럼 보인다(생존 확인이 그 스크립트를 세지 않는다) → 띄우지 않는다(검토 6).
# 이 스크립트는 인자를 받지 않는다(launchd도 주지 않는다): --test 가 첫 인자가 아니어도(--until 100500 --test) 같은 일이 생기므로 인자가 하나라도 있으면 그만둔다(검토 7)
[ -z "${SHADOW_UNTIL:-}" ] && [ "$#" -gt 0 ] && { echo "인자를 받지 않는다. 시험은 SHADOW_UNTIL=HHMMSS ./live/run_shadow.sh 로 띄운다(--test 는 스크립트가 스스로 붙이는 표시다)" >&2; exit 2; }
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONPATH=.
D=$(date +%Y%m%d)
DIR=collect/data/shadow
mkdir -p "$DIR"
LOG="$DIR/run_$D.txt"
# 그날 정규장의 시각(HHMM): CL 닫는 시각 · B1 ~ B2 여는 시각 둘레(10분 전 ~ 5분 뒤) · B3 닫기 20분 전. 보통 1530 0850 0905 1510, 새해 첫 날은 여는 쪽만, 수능일은 둘 다 한 시간 늦다
# (고치기 전에는 15:30 · 15:40이 박혀 있어 수능일 15:30 ~ 16:30에 죽으면 다시 띄우지 않았다. 검토 5 c7).
# 표는 여기에 둔다: 띄우기 앞에서 파이썬에 물으면(python3 -m live.preflight --hours) 그것이 멈출 때 '띄움' 줄도 없이 스크립트가 멈추고 생존 확인은 종일 '띄우는 중'으로 읽는다(검토 6).
# live/preflight.py의 LATE_OPEN · LATE_CLOSE(= live/shadow.py의 LATE_DAYS)와 같아야 한다. 시험이 날마다 맞대 본다(tests/test_rev6.py). 날을 더하면 세 곳을 같이 고친다
# HOURS-BEGIN
case "$D" in
  20270104) CL=1530; B1=0950; B2=1005; B3=1510 ;;                   # 새해 첫 장: 10:00에 연다
  20280103) CL=1530; B1=0950; B2=1005; B3=1510 ;;                   # 새해 첫 장(live/shadow.py의 session_shift는 해가 바뀐 첫 거래일을 스스로 10:00으로 본다 → 해마다 여기와 live/preflight.py에 더한다)
  20271118) CL=1630; B1=0950; B2=1005; B3=1610 ;;                   # 수능일: 10:00 ~ 16:30
  *)        CL=1530; B1=0850; B2=0905; B3=1510 ;;
esac
# HOURS-END
say() { python3 -m live.notify "$1" "그림자 매매" "$2" --key "$3" --source run_shadow > /dev/null 2>&1 || true; }   # 알리는 쪽이 죽어도 계속 돈다
# 모의 등록 알림. 그날 되풀이되면 이름을 달리한다(server · server-2 …): 같은 이름이면 앞 알림에서 10분 안일 때 알림 쪽(live/notify.py)이 묻는데,
# 부른 쪽은 알린 것으로 알고(DEMO=1) 그 뒤로는 모의인 채 끝까지 말이 없었다(검토 8). 모의가 이어지는 동안에는 전처럼 한 번만 알린다(DEMO가 막는다)
say_demo() { DN=$((${DN:-0} + 1)); DK=server; [ "$DN" -gt 1 ] && DK="server-$DN"; say crit "$1" "$DK"; }
EXTRA=""
if [ -n "${SHADOW_UNTIL:-}" ]; then                                 # 시험: SHADOW_UNTIL=HHMMSS ./live/run_shadow.sh (주말 · 시각 검사를 건너뜀)
  EXTRA="--test --until $SHADOW_UNTIL"
  LOG="$DIR/run_${D}_test.txt"                                      # 시험 실행의 출력도 따로 둔다: 그날의 run_<날>.txt 에 '끝' 줄이 남으면 live/health.py가 진짜 실행이 일찍 끝난 것으로 읽는다(검토 3 D3)
else
  [ "$(date +%u)" -ge 6 ] && { echo "$(date +%T) 주말이라 돌리지 않음" >> "$LOG"; exit 0; }
  [ -f "$DIR/OFF" ] && { echo "$(date +%T) OFF 파일이 있어 돌리지 않음" >> "$LOG"; exit 0; }
  [ "$(date +%H%M)" -ge $((CL + 10)) ] && { echo "$(date +%T) 장이 끝난 뒤라 돌리지 않음(맥이 잠들어 있다가 깬 경우)" >> "$LOG"; exit 0; }
  # 밤 · 새벽에는 띄우지 않는다: 최대 절전에서 새벽에 깨면 어제 놓친 08:35 실행이 그때 돌고, 미국 장이 끝나기 전의 값으로 준비한 판정 서버가 9시까지 남는다
  [ "$(date +%H%M)" -lt 0800 ] && { echo "$(date +%T) 08:00 전이라 돌리지 않음(밀린 실행 · 로그인 직후 실행). 08:35에 다시 뜬다" >> "$LOG"; exit 0; }
fi
# 이미 도는 것이 있는가. 오늘 뜬 것이면 그만두고, 다른 날 뜬 것이 남아 있으면(잠들었다 다음 날 깬 프로세스) 끝내고 새로 띄운다.
# 명령줄이 python … -m live.shadow live 로 시작하는 것만 본다(같은 글자가 든 편집기 · grep · 다른 셸에 걸리지 않게).
# 시험 실행(--test)이 떠 있으면: 진짜 실행은 그것을 끝내고 뜬다. 고치기 전에는 '이미 돌고 있음'으로 알고 그만둬, 08:35 앞에 시험을 띄워 둔 날은 판정 · 장부 · 원본이 통째로 없었다(검토 4 b1)
PROC='^([^ ]*/)?[Pp]ython[0-9.]* ([^ ]+ )*-m live\.shadow live'
for p in $(pgrep -f "$PROC"); do
  LS=$(LC_ALL=C ps -o lstart= -p "$p" | sed 's/ *$//')              # 요일 · 달 이름을 영어로 읽는다(한국어 로캘에서도)
  case "$OSTYPE" in
    darwin*) B=$(LC_ALL=C date -j -f '%a %b %d %T %Y' "$LS" +%Y%m%d 2> /dev/null) ;;
    *)       B=""; [ -n "$LS" ] && B=$(LC_ALL=C date -d "$LS" +%Y%m%d 2> /dev/null) ;;   # 리눅스 서버(GNU date, cloud/README.md). 리눅스에서는 아직 돌려 보지 않았다
  esac
  CMD=$(ps -o command= -p "$p" 2> /dev/null)
  T=""; case "$CMD" in *" --test"*) T=1 ;; esac
  # pgrep과 ps 사이에 끝난 프로세스(막 끝난 시험 실행 · 죽은 실행): 돌고 있는 것으로 치지 않는다. 고치기 전에는 뜬 날도 --test도 못 읽은 채 '이미 돌고 있음'으로 그만둬 그날 실행이 없었다(검토 5 c6).
  # 뜬 날과 명령줄을 다 읽은 뒤에 본다: 뜬 날을 읽고 명령줄을 읽기 앞에 끝난 시험은 '오늘 뜬 진짜'로 읽혔다(검토 6). 지금 살아 있으면 둘 다 살아 있을 때 읽은 것이다
  kill -0 "$p" 2> /dev/null || continue
  # 읽은 명령줄이 그림자 매매의 것일 때만 센다: 끝났지만 부모가 아직 거두지 않은 프로세스는 kill -0 이 되고 ps는 <defunct>를 준다 → --test 가 안 보여 '도는 진짜'로 셌다.
  # 그새 그 번호를 다른 프로그램이 이어 쓴 경우도 같다(검토 7)
  [[ "$CMD" =~ $PROC ]] || continue
  if [ -n "$B" ] && [ "$B" != "$D" ]; then
    echo "!! $(date +%T) $B 에 뜬 그림자 매매가 남아 있어 끝내고 새로 띄운다(pid $p)" >> "$LOG"
  elif [ -n "$T" ] && [ -z "$EXTRA" ]; then
    echo "!! $(date +%T) 시험 실행이 떠 있어 끝내고 진짜 실행을 띄운다(pid $p). 실시간 연결은 키 하나에 하나다" >> "$LOG"
  elif [ -z "$T" ] && [ -n "$EXTRA" ]; then
    echo "$(date +%T) 진짜 실행이 돌고 있어 시험은 띄우지 않는다(pid $p). 실시간 연결은 키 하나에 하나다" >> "$LOG"; exit 0
  else
    echo "$(date +%T) 이미 돌고 있음(pid $p)" >> "$LOG"; exit 0
  fi
  kill "$p" 2> /dev/null; sleep 3; kill -9 "$p" 2> /dev/null
done
# 여기까지 왔으면 이 실행이 그날의 것이다. live/health.py · live/preflight.py는 이 줄의 시각을 '띄우기 시작한 때'로 읽는다(검토 4 b5 · b6:
# 다음 시각 줄은 망 · 토큰 · 캐시 확인 뒤에야 찍혀, 다시 띄운 직후를 '20분째 뜨지 않음' · '떠 있지 않음'으로 잘못 읽었다)
echo "== $(date +%T) 띄움(pid $$)" >> "$LOG"
# 이 스크립트가 도는 동안 맥을 재우지 않는다. 충전기가 있으면 덮개를 닫아도 버틴다(2026-12-23 11:43 ~ 13:48). 배터리로는 덮개를 닫으면 못 막는다. 리눅스 서버에는 caffeinate가 없다(서버는 잠들지 않는다, cloud/README.md)
case "$OSTYPE" in darwin*) caffeinate -ims -w $$ & ;; esac
{
  if [[ "$OSTYPE" == darwin* ]] && ! pmset -g batt | grep -q "AC Power"; then
    echo "!! 충전기가 꽂혀 있지 않음: 배터리가 닳거나 맥이 잠들면 기록이 끊긴다"
    say crit "충전기가 꽂혀 있지 않음($(pmset -g batt | grep -o '[0-9]*%' | head -1)) — 덮개를 닫으면 바로 잠들고, 배터리가 바닥나면 기록이 끊긴다" power
  fi
  # 망이 올라올 때까지 기다린다. 막 깬 직후에는 이름 찾기가 몇 초 ~ 수십 초 안 된다(12-21 09:27:18, 12-23 08:46:18 · 08:57:22) → 토큰 · 준비가 헛돈다. 최대 90초
  # 이름 찾기 한 번은 3초에서 끊는다(이름 찾기는 소켓 시간 제한을 따르지 않아, 망이 반쯤 살아 있으면 한 번에 수십 초를 붙잡는다 → 횟수만 세면 90초가 아니라 몇 분이 된다)
  NETOK='import os, socket, threading
r = []
t = threading.Thread(target=lambda: r.append(socket.getaddrinfo("api.kiwoom.com", 443)), daemon=True)
t.start(); t.join(3)
os._exit(0 if r else 1)'
  T0=$(date +%s)
  for i in $(seq 1 45); do
    python3 -c "$NETOK" 2> /dev/null && break
    [ "$i" = 1 ] && echo "== $(date +%T) 망을 기다리는 중(이름 찾기가 안 됨)"
    if [ "$i" = 45 ] || [ $(($(date +%s) - T0)) -ge 90 ]; then
      echo "!! $(date +%T) 90초 동안 망이 안 됨"; say crit "망이 안 됨 — 토큰 · 판정 준비를 못 한다. 와이파이를 본다" net
      break
    fi
    sleep 2
  done
  # 접근 토큰은 받은 지 24시간 뒤 끊긴다. 그대로 두면 장중(12-22은 09:27)에 연결이 끊기므로 장 전에 새로 받는다(토큰 값은 찍지 않는다. 실패해도 계속)
  TOK=$(uvx --from kwcli kiwoomcli auth refresh < /dev/null 2>&1 | tail -4)
  if ! echo "$TOK" | grep "만료 시각"; then
    echo "!! 접근 토큰을 새로 받지 못함: $(echo "$TOK" | tail -1 | LC_ALL=en_US.UTF-8 cut -c1-200)"   # launchd에는 로캘이 없어 cut -c가 바이트로 센다 → 한글 가운데를 자른다
    if echo "$TOK" | grep -q "8050"; then say crit "키움이 이 망의 IP를 거절함(8050 IP 미등록) — 키움 사이트에서 지금 망의 IP를 등록한다" ip
    else say warn "접근 토큰을 새로 받지 못함 — 어제 토큰이 장중에 끝나면 연결이 한 번 끊긴다" token; fi
  fi
  find "$DIR" -name "fastpup_$D.pkl" ! -newermt "$(date +%Y-%m-%d) 06:30:00" -delete   # 미국 장이 끝나기 전에 만든 준비 파일은 간밤 값이 장중 값이다
  # uv run --with 는 패키지가 캐시에 있어도 pypi.org에 물어본다(망이 없으면 6초 뒤 실패: 12-23 08:46). 캐시만으로 돌 수 있으면 망을 보지 않게 한다
  UVOFF=""; UV_OFFLINE=1 uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -c pass > /dev/null 2>&1 && UVOFF=1
  for n in 1 2 3; do                                                # 시세 조회가 잠깐 안 되면 다시(그래도 안 되면 그림자 매매가 시세를 받으면서 20초마다 다시 한다)
    echo "== $(date +%T) 1초 판정 준비 ${n}번째"
    P=$(${UVOFF:+env UV_OFFLINE=1} uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python -W ignore -m sim.fastpup --prepare 2>&1 | tail -2)
    echo "$P"
    echo "$P" | grep -q "^준비 끝" && break                          # 이번 준비가 됐을 때만 그만둔다
    [ "$(date +%H%M)" -ge 0855 ] && break
    sleep 20
  done
  if ! echo "$P" | grep -q "^준비 끝"; then
    [ -s "$DIR/fastpup_$D.pkl" ] && echo "!! 이번 준비는 실패 — 앞서 만든 준비 파일($(date -r "$DIR/fastpup_$D.pkl" +%T))로 판정한다"
    # 까닭은 맨 뒤에 붙이고 셸에서 자르지 않는다: launchd에는 로캘이 없어 cut -c가 바이트로 세고, 한글 가운데가 잘린 글은 알림 센터가 받지 않아 이 알림이 통째로 사라졌다(팀 8 검토 F2). 길이는 notify가 글자로 자른다
    [ -s "$DIR/fastpup_$D.pkl" ] || say warn "아침 판정 준비가 실패 — 프로그램이 20초마다 다시 한다. 09:02까지 안 되면 오늘은 판정하지 않고 쉰다. 까닭: $(echo "$P" | tail -1)" prepare
  fi
  echo "== $(date +%T) 그림자 매매 시작(주문 없음, 시세만 받음)"
  WSUM=0                                                            # 이번에 연달아 죽는 동안 기다린 합(초)
  N=0                                                               # 연달아 죽은 횟수. 이 스크립트가 띄운 것만 센다(손으로 다시 띄우면 0부터). 30분 넘게 돈 뒤에 죽은 것은 처음으로 친다
  while :; do
    T1=$(date +%s)
    uvx --from kwcli python -m live.shadow live $EXTRA
    RC=$?
    NOW=$(date +%H%M); TODAY=$(date +%Y%m%d)                          # 아래의 갈림은 모두 이 한 번의 시각으로 한다(따로 읽으면 닫는 시각을 넘는 순간에 '죽음' 줄도 '다시 띄움'도 아닌 틈이 생긴다)
    [ "$RC" -ne 3 ] && [ "$RC" -ne 4 ] && DEMO=""                      # 모의 등록으로 끝난 것이 아니다(= 실전 서버에 붙었었다): 다음에 또 모의로 바뀌면 다시 알린다. 고치기 전에는 아침에 한 번 알린 날은 오후의 모의 등록에 말이 없었다(검토 7)
    [ "$RC" -ne 4 ] && { TKILL=""; AGAIN=""; }                         # 자물쇠를 한 번이라도 쥐었으면 아래의 '한 번만'을 새로 센다: 하루 한 번만이면 두 번째로 시험에 자리를 뺏긴 진짜가 말없이 그만뒀다(검토 5 c4)
    # 끝난 값 4 = 자물쇠를 다른 프로세스가 쥐고 있다(두 실행이 준비하는 사이에 겹쳤다). 죽은 것으로 세지 않고, '장중에 끝남'으로 알리지도 않는다: 먼저 뜬 것이 돌고 있다
    if [ "$RC" -eq 4 ]; then
      # 진짜 실행인데 자물쇠를 쥔 것이 시험 실행이면(이 스크립트가 준비하는 사이에 시험이 먼저 붙었다) 시험을 끝내고 한 번 더 띄운다(검토 4 b2)
      TP=""; [ -z "$EXTRA" ] && [ -z "${TKILL:-}" ] && TP=$(pgrep -f "$PROC"'( [^ ]+)* --test( |$)' | tr '\n' ' ')
      if [ -n "$TP" ]; then
        TKILL=1
        echo "!! $(date +%T) 시험 실행이 연결을 쥐고 있어 끝내고 진짜 실행을 띄운다(pid ${TP% })"
        kill $TP 2> /dev/null; sleep 3; kill -9 $TP 2> /dev/null
        continue
      fi
      # 자물쇠를 쥐었던 프로세스가 그새 끝났으면(막 끝난 시험 실행 · 뜨자마자 죽은 다른 실행) 도는 것이 하나도 없다 → 한 번 더 띄운다. 그냥 그만두면 그날은 아무것도 돌지 않는다
      HOLD=$(pgrep -f "$PROC" | tr '\n' ' ')
      REAL=""; TST=""
      for p in $HOLD; do
        C=$(ps -o command= -p "$p" 2> /dev/null)
        kill -0 "$p" 2> /dev/null || continue                              # 명령줄을 읽은 뒤에 본다(읽기 앞에 끝난 시험을 진짜로 세지 않게. 검토 6)
        [[ "$C" =~ $PROC ]] || continue                                    # 끝났지만 아직 거두지 않은 프로세스 · 번호를 이어 쓴 다른 프로그램은 세지 않는다(검토 7)
        case "$C" in *" --test"*) TST="$TST$p " ;; *) REAL="$REAL$p " ;; esac
      done
      # 살아 있는 것이 하나도 없으면(pgrep에 안 보임 · 보였지만 읽는 사이에 끝남) 한 번 더 띄운다. 고치기 전에는 pgrep에 보인 뒤 끝난 경우 '오늘은 돌지 않는다'로 그만뒀다: 자물쇠는 이미 풀려 있었다(검토 7)
      if [ -z "${AGAIN:-}" ] && [ -z "$REAL$TST" ]; then
        AGAIN=1
        echo "== $(date +%T) 자물쇠를 쥐었던 그림자 매매가 그새 끝남 — 한 번 더 띄운다"
        sleep 2
        continue
      fi
      # 그만두기 전에 본다: 진짜 실행인데 자물쇠를 쥔 진짜가 보이지 않으면(시험이 아직 쥐고 있다 · 도는 것이 하나도 안 보인다) 오늘은 아무것도 돌지 않는다 → 말없이 넘기지 않는다(검토 5 c4 · c5)
      if [ -z "$EXTRA" ] && [ -z "$REAL" ]; then
        WHO="도는 프로세스는 안 보임"; [ -n "$TST" ] && WHO="시험 실행 pid ${TST% }"
        echo "!! $(date +%T) 자물쇠는 잡혀 있는데 진짜 그림자 매매가 보이지 않음($WHO) — 이 실행은 그만둔다. 오늘은 돌지 않는다"
        say crit "그림자 매매가 뜨지 못함 — 연결 자물쇠를 다른 것이 쥐고 있다($WHO). 시험 실행이 있으면 끝내고 ./live/run_shadow.sh 를 다시 띄운다" lock
      else
        echo "== $(date +%T) 이미 도는 그림자 매매가 있어 이 실행은 그만둔다(먼저 뜬 것이 계속 돈다)"
      fi
      DUP=1
      break
    fi
    # 끝난 값 3 = 키움 등록이 실전 서버가 아님(모의 키를 등록하고 되돌리지 않음). 붙지 않았다. 죽은 것으로 세지 않고 1분마다 다시 본다: 사용자가 되돌리면 그때부터 돈다
    if [ "$RC" -eq 3 ] && [ -z "$EXTRA" ] && [ ! -f "$DIR/OFF" ] && [ "$TODAY" = "$D" ] && [ "$NOW" -lt "$CL" ]; then
      [ -z "${DEMO:-}" ] && say_demo "키움 등록이 모의 서버로 돼 있어 그림자 매매를 시작하지 않음 — 터미널에서 kiwoomcli auth switch <실전 별칭>. 되돌리면 1분 안에 저절로 시작한다"
      DEMO=1
      sleep 60
      continue
    fi
    # 장중에 프로그램이 죽었으면(끝난 값이 0이 아님) 잠깐 뒤 다시 띄운다. 연달아 죽으면 기다린 합이 190초가 될 때까지만(되풀이해 키움에 붙지 않게. 보통 때는 10 · 20 · 40 · 60 · 60초로 다섯 번,
    # 여는 · 닫는 시각 둘레는 아래의 간격으로 아홉 번). 일부러 멈출 때는 OFF 파일을 먼저 만든다.
    # 다시 떠도 가상 장부는 파일에서 이어 간다(두 번 사지 않는다). 시세를 못 받은 사이의 체결은 비고, 판정 전에 죽었으면 늦게 붙은 날처럼 시가 칸으로 판정만 한다.
    # 15:30 ~ 15:40에 죽은 것은 다시 띄우지 않지만 말없이 넘기지도 않는다: 고치기 전에는 종가 단일가 처리 · 마지막 요약 쓰기에서 죽은 날이 보통 날과 같은 '끝' 줄만 남겼다(검토 4 b4)
    if [ "$RC" -ne 0 ] && [ -z "$EXTRA" ] && [ ! -f "$DIR/OFF" ] && [ "$TODAY" = "$D" ] && [ "$NOW" -ge "$CL" ]; then
      if [ "$RC" -eq 3 ]; then                                          # 모의 등록인 채로 장이 끝났다: 죽은 것이 아니다(검토 5 c2)
        echo "!! $(date +%T) 키움 등록이 모의 서버인 채로 장이 끝남 — 모의로 바뀐 뒤로는 붙지 못했다"      # '한 번도 붙지 못했다'고 하지 않는다: 오전에 잘 돌다 죽고 그 사이 모의로 바뀐 날도 이 길로 온다(검토 6)
        # 닫는 시각 뒤에 처음 본 것이면(장 끝 무렵에 죽고 다시 뜨다 걸림) 아직 아무 알림도 가지 않았다
        [ -z "${DEMO:-}" ] && say_demo "키움 등록이 모의 서버로 돼 있어 장 끝 무렵($(date +%H:%M))에 다시 붙지 못함 — 종가 단일가 · 요약을 적지 못했을 수 있다. 터미널에서 kiwoomcli auth switch <실전 별칭>"
        LATE="(모의 등록이라 붙지 못함)"
      else
        echo "!! $(date +%T) 그림자 매매가 장 끝 무렵에 죽음(끝난 값 $RC) — 다시 띄우지 않는다. 종가 단일가 · 요약을 적지 못했을 수 있다(가상 장부는 다음 장날 아침에 일봉 종가로 맞춘다)"
        say warn "그림자 매매가 장 끝 무렵($(date +%H:%M))에 죽음(끝난 값 $RC) — 다시 띄우지 않는다. 종가 단일가 · 요약을 적지 못했을 수 있다. 장 뒤 ./daily.sh는 그대로 돌린다" died-late
        LATE="(장 끝 무렵에 죽음)"
      fi
    fi
    { [ "$RC" -ne 0 ] && [ -z "$EXTRA" ] && [ ! -f "$DIR/OFF" ] && [ "$TODAY" = "$D" ] && [ "$NOW" -lt "$CL" ]; } || break
    # 세는 것은 '연달아'다: 고치기 전에는 그날의 횟수를 파일로 이어 세어, 아침에 다섯 번을 다 쓴 날은 고치고 손으로 다시 띄워도 오후의 첫 죽음에 그만뒀다(검토 4 b7)
    [ $(($(date +%s) - T1)) -ge 1800 ] && { N=0; WSUM=0; }
    ALL=$(cat "$DIR/restart_$D" 2> /dev/null | tr -cd '0-9' | cut -c1-6)   # 숫자만 읽는다: 깨진 파일(글자 · 08 · 두 줄)이면 셈에서 스크립트가 통째로 죽었다(검토 5)
    N=$((N + 1)); ALL=$((10#${ALL:-0} + 1)); echo "$ALL" > "$DIR/restart_$D"
    W=$((N <= 1 ? 10 : N == 2 ? 20 : N == 3 ? 40 : 60))             # 기다림을 늘려 간다(10 · 20 · 40 · 60 · 60초): 뜨자마자 죽는 까닭이면 1분 남짓에 다섯 번을 다 썼다
    # 여는 시각 둘레와 닫기 전 20분에는 처음 다섯 번을 10초씩만 기다린다: 20 · 40 · 60초를 기다리면 08:59에 죽은 것이 09:00을 넘겨 떠 시가 단일가를 놓친다(검토 5 c3).
    # 그 뒤로는 20 · 30 · 40 · 50초로 늘린다(여섯 번째부터)
    if { [ "$NOW" -ge "$B1" ] && [ "$NOW" -lt "$B2" ]; } || { [ "$NOW" -ge "$B3" ] && [ "$NOW" -lt "$CL" ]; }; then W=$((N <= 5 ? 10 : N == 6 ? 20 : N == 7 ? 30 : N == 8 ? 40 : 50)); fi
    # 그만두는 것은 '연달아 여섯 번째부터, 그동안 기다린 합이 190초(보통 때의 10 + 20 + 40 + 60 + 60)를 채웠을 때'다. 횟수만 세면 10초씩 기다리는 시간대에는
    # 1분 남짓에 다 쓰고 그날이 끝난다(전에는 3분 남짓을 버텼다. 검토 6). 보통 때는 전과 같이 여섯 번째에 그만두고, 여는 · 닫는 시각 둘레에서는 열 번째에 그만둔다(10 × 5 + 20 + 30 + 40 + 50 = 190)
    GO=1; [ "$N" -gt 5 ] && [ "$WSUM" -ge 190 ] && GO=""
    echo "!! $(date +%T) 그림자 매매가 장중에 죽음(끝난 값 $RC) — 연달아 ${N}번째(오늘 ${ALL}번째)"
    # 마지막 알림은 다른 이름(key)으로: 같은 이름의 알림은 10분 동안 한 번만 뜨므로, 1분 남짓에 여섯 번 죽으면 '다시 띄우지 않는다'가 묻혔다(팀 8 검토 F1)
    say crit "그림자 매매가 장중에 죽음(끝난 값 $RC, 연달아 ${N}번째 · 오늘 ${ALL}번째)$([ -n "$GO" ] && echo " — ${W}초 뒤 다시 띄운다" || echo " — 연달아 ${N}번째라 다시 띄우지 않는다. 손으로 본다")" "$([ -n "$GO" ] && echo died || echo died-final)"
    [ -n "$GO" ] || break
    WSUM=$((WSUM + W))
    sleep "$W"
    echo "== $(date +%T) 그림자 매매 다시 시작(연달아 ${N}번째)"
  done
  # 장중인데 프로그램이 끝난 값 0으로 끝났다: 붙어서 들었는데 체결도 지수도 없어 '장이 열리지 않은 날'로 보고 스스로 끝냈거나, 누가 손으로 멈춘 것이다(Ctrl-C).
  # 휴장일 표에 있는 날이면 그대로 두고, 없는 날이면 알린다: 장이 열린 날인데 구독이 안 돼 아무것도 못 받은 것일 수 있다(다시 띄우지는 않는다. 정말 쉬는 날이면 되풀이해 붙게 된다)
  if [ "$RC" -eq 0 ] && [ -z "$EXTRA" ] && [ ! -f "$DIR/OFF" ] && [ "$(date +%Y%m%d)" = "$D" ] && [ "$(date +%H%M)" -lt "$CL" ]; then
    OFFDAY=$(python3 -m live.preflight --holiday "$D" 2> /dev/null); HRC=$?      # 0 표에 있음 · 2 어림한 휴장일(음력) · 그 밖 표에 없음(물어보지 못한 것도 여기)
    if [ "$HRC" -eq 0 ]; then
      echo "== $(date +%T) 휴장일 표에 있는 날($OFFDAY) — 프로그램이 스스로 끝냄"
    else
      LAST=$(LC_ALL=C ls "$DIR"/shadow_"$D"_live*.jsonl 2> /dev/null | tail -1)
      if [ -n "$LAST" ] && tail -20 "$LAST" | grep -q "장이 열리지 않은 날로 보고 끝낸다"; then
        WHY="체결도 지수도 받지 못해 '장이 열리지 않은 날'로 보고 스스로 끝냄"
      else
        WHY="끝난 값 0으로 끝남(손으로 멈춘 것이 아니면 까닭은 $LOG 의 끝)"
      fi
      if [ "$HRC" -eq 2 ]; then                                           # 어림한 휴장일이면 약한 알림으로(쉬는 날일 가능성이 크다)
        echo "!! $(date +%T) 휴장일로 어림한 날($OFFDAY)에 장중에 끝남: $WHY"
        say warn "그림자 매매가 $(date +%H:%M)에 끝남 — $WHY. 휴장일로 어림한 날($OFFDAY)이다. 장이 열린 날이면 ./live/run_shadow.sh 를 다시 띄운다" closed
      else
        echo "!! $(date +%T) 휴장일 표에 없는 날인데 장중에 끝남: $WHY"
        say crit "그림자 매매가 $(date +%H:%M)에 끝남 — $WHY. 휴장일 표에는 없는 날이다. 장이 열린 날이면 ./live/run_shadow.sh 를 다시 띄운다" closed
      fi
    fi
  fi
  # 겹친 실행은 '끝' 줄을 남기지 않는다: 먼저 뜬 것이 아직 돌고 있다(live/health.py는 이 줄을 '오늘 일이 끝남'으로 읽는다)
  [ -n "${DUP:-}" ] || echo "== $(date +%T) 끝${LATE:-}. 장 뒤 ./daily.sh가 일봉과 맞댄다(live.shadow reconcile)."
} >> "$LOG" 2>&1
# 잠들었다가 다른 날 깼으면(배터리가 바닥나 최대 절전 → 다음 날 아침) 그날의 08:35 실행은 '아직 도는 중'이라 건너뛰어졌다 → 새 날로 다시 띄운다
if [ -z "$EXTRA" ] && [ "$(date +%Y%m%d)" != "$D" ]; then
  echo "$(date +%T) 날이 바뀌어($D → $(date +%Y%m%d)) 새 날로 다시 띄운다" >> "$DIR/run_$(date +%Y%m%d).txt"
  exec /bin/bash "$SELF"
fi
