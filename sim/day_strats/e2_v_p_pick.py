"""변형(자동 생성): e2_pick.py 바탕, PARAMS {"tabs":"12","cap":0.7}, GRID -"""
import os, importlib.util
_s = importlib.util.spec_from_file_location("_b", os.path.join(os.path.dirname(os.path.abspath(__file__)), 'e2_pick.py'))
_m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
PARAMS = dict(_m.PARAMS, **{"tabs":"12","cap":0.7})
GRID = _m.GRID
make = _m.make
