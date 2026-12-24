"""변형(자동 생성): e2_size.py 바탕, PARAMS {}, GRID {"vk": [1.0, 2.0, 99.0], "rn": [0, 10, 20], "dd": [0.0, 5.0, 10.0]}"""
import os, importlib.util
_s = importlib.util.spec_from_file_location("_b", os.path.join(os.path.dirname(os.path.abspath(__file__)), 'e2_size.py'))
_m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
PARAMS = dict(_m.PARAMS, **{})
GRID = {"vk": [1.0, 2.0, 99.0], "rn": [0, 10, 20], "dd": [0.0, 5.0, 10.0]}
make = _m.make
