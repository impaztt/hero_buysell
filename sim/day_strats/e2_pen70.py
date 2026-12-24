"""e2 후보(퇴직연금): 지금 규칙과 같은 날에 KODEX 코스닥150(229200)을 넣되, 출렁임으로 줄이는 정도(vk)를 해마다 앞의 해들로 고르고
남는 30%는 늘 CD금리 ETF(KODEX CD금리액티브 459580, 없으면 TIGER CD금리투자KIS 357870)에 둔다. 계산은 e2_size.py."""
import os, importlib.util
_s = importlib.util.spec_from_file_location("_e2_size", os.path.join(os.path.dirname(os.path.abspath(__file__)), "e2_size.py"))
_m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
PARAMS = dict(_m.PARAMS, code="229200", cap=0.7, cd=1)
GRID = {"vk": [1.0, 1.25, 1.5, 2.0], "mode": ["x", "min"]}   # 99(출렁임에 전혀 안 맞춤)는 e2_size_safe와 같은 까닭으로 뺐다
make = _m.make
