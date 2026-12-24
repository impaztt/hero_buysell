"""x4 후보 2(퇴직연금): 지금 추천(229200 70% + 늘 30% CD) + 밤 층.
  B 밤 0.35(× 출렁임 비율), 미국도 단기 과매도면 두 배(0.7), B가 아니어도 미국 과매도 × 코스피가 그날 범위 아래쪽 clv 안에서 끝나면 0.7. 모두 229200을 장 끝에 사서 다음 날 시가 단일가에 판다.
  위험자산은 어느 때나 합 0.7 이하, CD 0.3은 건드리지 않는다. 세금 없음."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t4_x4_core as X

PARAMS = dict(X.BASE, code="229200", frac=0.7, nb_code="229200", nb_frac=0.35, u_code="229200", u_frac=0.7, us_boost=2.0, us_r=20.0, clv=0.2, keep=0.3)
GRID = {"a": [0.55, 0.58, 0.60], "g": [0.5, 0.8, 99.0], "nb_k": [0.8, 99.0], "us_boost": [2.0, 1.0], "clv": [0.3, 0.2, 0.0]}


def make(p):
    return X.S(dict(X.BASE, **p))
