# hero_buysell

KODEX 레버리지(122630)를 호가 몇 칸 간격으로 사고파는 격자 매매가 수수료를 빼고 남는지 **실제 체결 기록으로 검증**하고, 남을 때만 자동 주문까지 가는 프로젝트.

현재 단계: **자료 수집 → 검증** (주문 기능 없음)

| 폴더 | 내용 |
| --- | --- |
| `collect/` | 키움·한국투자증권에서 틱(체결) 기록을 받는 프로그램 |
| `sim/` | 격자 매매 시뮬레이터 |
| `tests/` | 시뮬레이터 테스트 |
| `docs/handoff.md` | 지금까지의 조사·결론·다음 할 일 전체 |

```bash
uvx --from kwcli python collect/kiwoom_tick_test.py   # 키움 과거 틱 받기(며칠치가 나오는지 확인)
python -m sim.run_signal                # 받은 틱으로: 오르는 신호에 사서 4·5·6칸 위에 팔기
python -m sim.run_real                  # 받은 틱으로: 4·5·6칸 격자(내려올 때마다 매수)
python -m unittest discover -s tests    # 테스트
```

키움 앱키는 공식 CLI로 등록한다(`uv tool install kwcli` → 터미널에서 직접 `kiwoomcli setup`). 키가 파일로 남지 않는다. 키 파일을 쓸 때는 `collect/kiwoom_keys.txt`, `collect/kis_keys.txt`에만 두고 저장소에 올리지 않는다(`.gitignore`로 막혀 있음).
