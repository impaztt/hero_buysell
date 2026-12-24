"""변형(자동 생성): e2_size.py 바탕, PARAMS {}, GRID {"vk": [1.0, 1.5, 2.0, 99.0], "sm": [0.0, 0.75, 1.0, 1.5]}"""
import os, importlib.util
_s = importlib.util.spec_from_file_location("_b", os.path.join(os.path.dirname(os.path.abspath(__file__)), 'e2_size.py'))
_m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
PARAMS = dict(_m.PARAMS, **{})
GRID = {"vk": [1.0, 1.5, 2.0, 99.0], "sm": [0.0, 0.75, 1.0, 1.5]}
make = _m.make
