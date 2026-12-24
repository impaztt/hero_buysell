#!/bin/bash
# 장이 열린 뒤(09:01 이후) 돌린다: 오늘 시가로 '오늘 시작할 때 샀어야 했나'를 계산해 웹페이지에 넣는다. 약 1분.
#   ./morning.sh            오늘의 판단 + 오늘 값(ETF 전체의 시가 · 지금 값) + 웹페이지
#   ./morning.sh --quick    오늘 값과 웹페이지만 다시(판단은 시가로 정해지므로 그날 한 번 계산하면 바뀌지 않는다)
# 판단에는 코스닥150레버리지와 KODEX 레버리지의 시가가 필요해서 09:00 전에는 계산할 수 없다. 키움 키는 쓰지 않는다(네이버 공개 시세).
# 오늘은 아직 끝나지 않은 날이라 페이지의 합계에는 들어가지 않는다. 장이 끝난 뒤 ./daily.sh를 돌리면 보통 날이 된다.
set -u
cd "$(dirname "$0")"
step() { echo; echo "== $(date +%H:%M) $1"; }

if [ "${1:-}" != "--quick" ]; then
  step "오를 확률(오늘 시가까지)"
  PYTHONPATH=. uv run --quiet --with numpy==2.5.5 --with scikit-learn==1.10.0 python sim/study_dayup.py collect/data | tail -2 | cut -c1-160
fi

[ -f collect/data/recal.json ] || { step "보정 기준"; python3 -m sim.recal | tail -1; }
[ -f collect/data/rethink.json ] || { step "새 기본 규칙의 기준"; python3 -m sim.rethink | tail -1; }

step "오늘 값(네이버 공개 시세)"
python3 collect/naver_today.py || echo "오늘 값이 없어 판단만 넣는다(09:01 뒤에 다시 돌린다)."

step "웹페이지"
python3 -m web.build | tail -2
echo "열기: open web/out/index.html"
