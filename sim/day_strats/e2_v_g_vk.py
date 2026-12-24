"""변형(자동 생성): e2_size.py 바탕, PARAMS {}, GRID -"""
import os, importlib.util
_s = importlib.util.spec_from_file_location("_b", os.path.join(os.path.dirname(os.path.abspath(__file__)), 'e2_size.py'))
_m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
PARAMS = dict(_m.PARAMS, **{})
GRID = _m.GRID
make = _m.make
