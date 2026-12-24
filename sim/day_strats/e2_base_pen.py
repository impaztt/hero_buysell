"""비교용: base_cal2를 퇴직연금 KODEX 코스닥150(229200) 70%로(§4-39와 같은 방식). 고친 것 없음."""
import os, importlib.util
_s = importlib.util.spec_from_file_location("base_cal2", os.path.join(os.path.dirname(os.path.abspath(__file__)), "base_cal2.py"))
_m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
PARAMS = dict(_m.PARAMS, code="229200", frac=0.7)
GRID = _m.GRID
make = _m.make
