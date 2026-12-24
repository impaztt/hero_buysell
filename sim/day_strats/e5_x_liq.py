"""e5 탐색: 아침 분위기를 거래가 많은 ETF만으로 셀 때도 남는가(거래가 적은 ETF의 '시가'는 9시 뒤 첫 체결일 수 있다)."""
import os, sys
sys.argv = ['x']
__file__ = os.path.abspath("sim/day_strats/e5_x_ablate.py")
exec(open('sim/day_strats/e5_x_ablate.py').read().split('run(F43 + ALL, label="43+새 전부")')[0])
F44 = ["f%02d" % k for k in range(44)]
BRALL = ["br_up", "br_med", "br_dn", "br_sd", "br_spread"]
for L in ("10", "50"):
    globals()["BR" + L] = ["brL%s_%s" % (L, k) for k in ("up", "med", "dn", "sd", "spread")]
days2 = [i for i, d in enumerate(days) if F[d].get("brL50_up") is not None]
print("L50이 있는 날", len(days2), days[days2[0]])
run(F44, label="44만")
run(F44 + BRALL, label="44 + br(전부 ETF)")
run(F44 + BR10, label="44 + br(10억 이상)")
run(F44 + BR50, label="44 + br(50억 이상)")
OTHER = [k for k in ALL if not k.startswith("br")]
run(F44 + OTHER, label="44 + 새(br 없음)")
run(F44 + OTHER + BR10, label="44 + 새(br은 10억 이상)")
run(F44 + OTHER + BR50, label="44 + 새(br은 50억 이상)")
run(F44 + OTHER + BRALL, label="44 + 새(br 전부)")
