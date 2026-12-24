import sys, os
sys.argv=['x']
__file__=os.path.abspath("sim/day_strats/e5_x_ablate.py"); exec(open('sim/day_strats/e5_x_ablate.py').read().split('run(F43 + ALL, label="43+새 전부")')[0])
OWNGAP = ["f00","f12","f13","f17","f40","f41","f42"]  # gap, gapz, other gap, gap diff, gap-2nq, gap-2kq, gap-2ks
F43ng = [k for k in F43 if k not in OWNGAP]
for k in G["br"]:
    run(F43 + [k], label="43 + "+k)
run(F43ng + G["br"], label="43(자기 간격 뺌) + br")
run(F43ng + ["br_up","br_med","br_dn","br_sd","br_for"], label="43(간격 뺌)+br(spread 뺌)")
run(F43ng, label="43(자기 간격 뺌)")
run(["br_up","br_med","br_dn","br_sd","br_for"], label="br만(spread 뺌)")
run(G["br"], label="br만")
run(["br_spread"], label="br_spread만")
run(["gap","br_med"], label="gap, br_med")
# 계수
X = X_of(F43+G["br"])
for Y in range(2021,2026):
    tr = yr<Y
    m = make_pipeline(StandardScaler(), Ridge(alpha=200.0)).fit(X[tr], np.clip(y[tr],-8,8))
    co = m[-1].coef_
    names = F43+G["br"]
    top = sorted(zip(names, co), key=lambda z:-abs(z[1]))[:10]
    print(Y, " ".join("%s %+.3f"%(n,c) for n,c in top))
