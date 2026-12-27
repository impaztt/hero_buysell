# 노트북 대신 서버에서 돌리기

노트북을 꺼 두어도 그림자 매매(주문 없음)와 장 뒤 묶음이 날마다 돌게 하는 묶음이다.

**지금 상태(2026-12-27)**: 파일만 만들었다. **리눅스에서 아직 한 번도 돌려 보지 않았다.** 맥에서 확인한 것은 맥 쪽 동작이 그대로라는 것(시험 통과)과 스크립트 문법뿐이다. 서버는 사용자가 만들고, 키도 사용자가 서버에서 직접 넣는다. 실전 주문 코드는 없다. 모의 주문기(키움 모의투자 서버 전용)는 따로 등록할 때만 돈다(아래 '모의 주문기').

## 왜 옮기나

실제 나흘 가운데 이틀(12-21 · 12-24)은 맥이 잠들어 9시 시가를 놓쳤다(`docs/handoff.md` §4-61). 서버는 잠들지 않고 덮개 · 충전기 · 깨우기 예약이 필요 없다.

## 무엇이 서버에서 도나

| 때(서울) | 무엇 | 어떻게 |
| --- | --- | --- |
| 평일 08:35 | 그림자 매매(`live/run_shadow.sh`, 맥과 같은 스크립트) | `hero-shadow.timer` |
| 평일 15:50 | 장 뒤 묶음(`cloud/daily_server.sh` → `./daily.sh --no-web`) | `hero-daily.timer` |
| 평일 08:40(따로 등록했을 때만) | 모의 주문기(`live/run_mock.sh`, 모의투자 서버 전용) | `hero-mock.timer` |

웹페이지 · 그림은 서버에서 만들지 않는다. 보는 쪽(노트북)에서 `cloud/pull_results.sh`로 기록을 당겨 와 만든다.

## 사용자가 정할 것

1. **어느 서버인가.** 한국에 있는 늘 켜진 리눅스 서버 한 대, **고정 공인 IP**가 붙어야 한다(키움이 등록한 IP에서만 받는다). 우분투 24.04, 2코어 · 메모리 2 ~ 4GB · 디스크 30GB쯤이면 될 것으로 본다(어림. 장 뒤 묶음이 맥보다 몇 배 오래 걸릴 수 있다). 값은 회사마다 다르고 확인하지 않았다.
2. **실전 키를 서버에 둘 것인가.** 서버에는 맥의 키체인 같은 저장소가 없어 키가 파일(권한 600)에 글자 그대로 놓인다. 그 서버 계정에 들어온 사람은 키를 읽을 수 있고, 그 키는 주문도 낼 수 있는 키다. 받아들이기 어렵다면 서버로 옮기지 않는다(키 없이 도는 부분만 옮기는 길은 아래 '키 없이').
3. **키움이 클라우드 IP를 받아 주는지**는 확인하지 못했다. IP 등록 화면에서 거절되면 이 길은 막힌다.

## 순서(모두 사용자가 직접)

1. 서버를 만들고 고정 IP를 붙인다. SSH는 키 로그인만, 들어오는 길은 SSH 하나만 연다.
2. 서버에서 저장소를 받고 도구를 깐다.
   ```bash
   git clone https://github.com/impaztt/hero_buysell.git && cd hero_buysell
   cloud/setup_server.sh          # 도구 · 시간대(서울) · 패키지 · 시험. 등록은 아직 하지 않는다
   ```
3. 키움 사이트에서 **서버의 IP를 등록**하고, 서버에 키를 넣는다. 서버에는 OS 키 저장소가 없으므로 키움 도구가 환경변수에서 읽게 한다(도구의 코드에서 확인한 순서: `KIWOOM_MODE` → 환경변수 `APP_KEY` · `APP_SECRET`).
   ```bash
   mkdir -p ~/.config/hero_buysell && cp cloud/kiwoom.env.example ~/.config/hero_buysell/kiwoom.env
   chmod 600 ~/.config/hero_buysell/kiwoom.env && nano ~/.config/hero_buysell/kiwoom.env   # 값은 여기에만 적는다
   set -a; . ~/.config/hero_buysell/kiwoom.env; set +a      # 이 터미널에서 손으로 돌릴 때만
   kiwoomcli doctor                                          # 실전으로 잡히는지(키 값은 나오지 않는다)
   ```
4. 노트북에서 받아 둔 자료를 서버로 옮긴다(약 1.3GB, 키는 옮기지 않는다).
   ```bash
   cloud/push_data.sh <사용자>@<서버>
   ```
   서버에서 `python3 -m sim.datacheck`, 그리고 판정 값이 맥에서 낸 값과 같은지 본다.
   ```bash
   PYTHONPATH=. uv run --with numpy==2.5.5 --with scikit-learn==1.10.0 python -m sim.fastpup --check
   ```
   **여기서 값이 다르면 멈춘다.** 맥(ARM)과 서버(x86)는 소수 끝자리가 다를 수 있고, 기준에서 0.01 안에 든 날이 5년에 71일이라(§4-61) 끝자리 차이가 '산다 / 쉰다'를 바꿀 수 있다. 다르면 그 차이를 그대로 알려 주면 본다.
5. **노트북의 자동 실행을 끈다**(실시간 연결은 키 하나에 하나다. 둘이 같이 뜨면 서로 끊는다).
   ```bash
   touch collect/data/shadow/OFF      # 노트북에서
   ```
6. 장중에 서버에서 한 번 시험한다(기록은 실제 것과 따로 남는다).
   ```bash
   SHADOW_UNTIL=$(date -d '+10 min' +%H%M%S) ./live/run_shadow.sh
   python3 -m live.health
   ```
7. 잘 되면 등록한다.
   ```bash
   cloud/setup_server.sh --install
   systemctl list-timers 'hero-*'
   ```

## 모의 주문기(모의투자 서버 전용)

가상 장부의 주문할 일을 키움 **모의투자 서버에만** 내는 프로그램이다(`docs/handoff.md` §4-66 · §4-67). 실전으로 보내는 길은 없다. 그림자 매매가 같은 서버에서 돌고 있어야 한다(그 장부를 따라 낸다). **리눅스에서도, 키움 모의 서버에도 아직 붙여 보지 못했다.**

서버에는 키 저장소가 없어 모의 키도 파일에 놓인다. 실전 키 파일과 **따로** 두고, 모의 주문기는 모의 전용 파일만 읽는다.

1. 키움 사이트에서 모의투자용 키에 **서버의 IP를 등록**한다(모의투자 참가 신청 · 모의 키 발급이 먼저다).
2. 모의 전용 키 파일을 만든다. 모의 키는 실전과 **이름이 다르다**(`APP_KEY_MOCK` · `APP_SECRET_MOCK`).
   ```bash
   cp cloud/kiwoom_demo.env.example ~/.config/hero_buysell/kiwoom_demo.env
   chmod 600 ~/.config/hero_buysell/kiwoom_demo.env && nano ~/.config/hero_buysell/kiwoom_demo.env   # 값은 여기에만 적는다
   ```
3. 붙는지 본다(주문 없음). 장중에는 1주 시험까지.
   ```bash
   cloud/mock.sh check            # 모의 서버 · 조회
   cloud/mock.sh probe            # 장중: 1주 접수 → 취소. 되면 cloud/mock.sh probe --fill
   ```
4. 잘 되면 평일 08:40에 저절로 뜨게 등록한다. `--install`과 따로다.
   ```bash
   cloud/setup_server.sh --install-mock
   tail -30 collect/data/shadow/mock_run_$(date +%Y%m%d).txt
   ```

멈추기: `touch collect/data/shadow/MOCK_OFF`(매수도 매도도 새로 내지 않는다) → 모의 계좌에 든 것은 `cloud/mock.sh flatten` → 등록 지우기 `cloud/setup_server.sh --remove-mock`.

실전 키가 모의 주문기에 닿지 않게 하는 것: 읽는 스크립트(`live/mock_env.sh`)가 실전 키 이름을 그 프로세스에서 지우고 모의 이름 셋만 꺼낸다. 파일을 남이 읽을 수 있거나 파일에 실전 키 이름이 있으면 띄우지 않는다. 주문기는 실전 키 이름이 보이면 뜨지 않고, 보낼 때마다 mode와 서버 주소를 다시 본다. `hero-mock.service`는 실전 키 파일을 읽지 않는다.

**한 곳에서만 돌린다.** 노트북에서 모의 주문기를 돌리고 있었다면 그쪽을 먼저 멈춘다.

## 날마다 보기

```bash
tail -30 collect/data/shadow/run_$(date +%Y%m%d).txt     # 그림자 매매
tail -30 collect/data/shadow/daily_$(date +%Y%m%d).txt   # 장 뒤 묶음
python3 -m live.mock report                              # 모의 주문 대 가상 장부(모의 주문기를 돌리는 날)
python3 -m live.notify --tail 20                         # 알림(서버에서는 파일에만 남는다)
python3 -m live.preflight                                # 서버에서는 전원 · 덮개 · 잠을 건너뛴다
```

노트북에서 그림을 새로 만들 때: `cloud/pull_results.sh <사용자>@<서버>` → `python3 -m web.build && python3 -m web.sim.build_sapal && python3 -m web.sim.build`.

**서버가 조용히 멈추면 알 길이 없다.** 알림은 서버의 파일에만 남는다. 휴대전화 알림(§4-61에 기획)은 사용자가 통로를 고른 뒤에 만든다.

## 멈추기 · 되돌리기

```bash
touch collect/data/shadow/OFF                 # 그날부터 띄우지 않는다(서버에서)
sudo systemctl stop hero-shadow.service       # 지금 도는 것을 끈다
cloud/setup_server.sh --remove                # 등록을 지운다
```

노트북으로 되돌릴 때는 서버를 먼저 멈추고, `cloud/pull_results.sh`로 기록을 당겨 온 뒤, 노트북의 `collect/data/shadow/OFF`를 지운다. 키움 사이트의 IP 등록도 노트북 쪽 망으로 되돌린다.

## 키 없이

키를 서버에 두지 않으면 실시간(그림자 매매 · 가상 장부 · 예상체결가)과 키움 수집(틱 · 1분봉)은 돌지 않는다. 공개 시세(네이버 · 야후)로 도는 것 — ETF 일봉, 지수, 오를 가능성, 기준, 일봉으로 보는 지금 규칙의 성적 — 만 남는다. 지금 쌓아야 하는 것은 실시간 쪽 기록이라(§8) 이 길은 권하지 않는다.

## 맥과 다른 점(코드)

- `live/run_shadow.sh`: 잠 막기(`caffeinate`) · 충전기 확인(`pmset`)은 맥에서만. 어제 뜬 프로세스의 시작 날은 리눅스에서 `date -d`로 읽는다.
- `live/run_mock.sh`: 모의 전용 키 파일이 있으면 그것으로 뜬다(`live/mock_env.sh`). 파일이 없는 맥에서는 전과 같이 키체인의 모의 등록으로 뜬다.
- `live/notify.py`: 맥 알림 센터는 맥에서만. 파일(`notify.jsonl`)에는 어디서나 남는다.
- `live/preflight.py`: 서버에서는 전원 · 덮개 · 잠 · 깨우기 예약을 건너뛰고, 자동 실행은 systemd 등록 파일을, 시계는 `chronyc tracking`을 본다.
- 판정 · 수집에 쓰는 파이썬은 3.13으로 맞춘다(`UV_PYTHON`).

늦게 여닫는 날을 더할 때 고칠 곳은 맥과 같다(`live/shadow.py`의 `LATE_DAYS` 등, `CLAUDE.md`).
