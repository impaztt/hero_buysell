"""e2 후보(일반, 꼬리를 덜 키우는 판): e2_size와 같고 vk에서 99(출렁임에 전혀 안 맞춤)를 뺐다.
까닭: 시험대는 2020년에 앞 2년 자료가 없어 출렁임 맞춤이 꺼져 있다(vw = 1). long/233740.csv로 2018 ~ 2019 하루 폭을 채워 보면
2020년 vk 99는 가장 나쁜 날 −25.4%(줄어든 폭 −25.4%), vk 2는 −13.2%(−19.9%), vk 1은 −6.6%(−15.3%)였다(collect/data/day_team/e2/ana7.py).
그래서 아주 출렁이는 때(앞 2년 가운데 값의 2배 넘게)에는 줄이게 남겨 둔다."""
import os, importlib.util
_s = importlib.util.spec_from_file_location("_e2_size", os.path.join(os.path.dirname(os.path.abspath(__file__)), "e2_size.py"))
_m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
PARAMS = dict(_m.PARAMS)
GRID = {"vk": [1.0, 1.25, 1.5, 2.0]}
make = _m.make
