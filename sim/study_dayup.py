"""오늘이 오르는 날인지 미리 알 수 있는가 — 과거 사례로 배운 뒤, 배울 때 보지 않은 해·달에 맞혀 본다.
  PYTHONPATH=. uv run --with numpy --with scikit-learn python sim/study_dayup.py [결과 JSON 폴더] [이 날짜 앞까지만, 예 20261217]
  결과 폴더를 주면 날짜별 '오를 확률'을 pup_<종목>.json으로 쓴다({날짜: {pup 비슷한 날, pup_gb 부스팅, pup_lr 로지스틱, pup2 정보를 더한 평균,
  gap 밤사이 간격 %, gap_other 다른 종목의 간격, gap_diff 둘의 차이, vol5 직전 5일 평균 하루 폭 %}}).
  규칙 조건식에서 pup으로 쓰려면: python -m sim.search_rules --daily-json <그 파일>, 장부는 ledger.json 항목의 daily_json.
  장부에 쓸 때는 collect/data를 결과 폴더로 준다(그날 시가가 나온 뒤에 돌리면 그날 값까지 나온다).

1부(장 시작 전에 아는 것, 일봉 전체): 밤사이 간격, 전날·5일·20일 등락, 20·60·120일 평균 대비, 출렁임, 전날 종가 위치, 거래량, 요일,
     다른 종목(KODEX 레버리지 ↔ 코스닥150레버리지)의 같은 값. 맞힐 것: 그날 시가 → 종가.
2부(장 시작 뒤 T분에 아는 것, 1분봉 1년): 위 + 시가 대비 등락, 평균가 대비, 그때까지의 고저 폭, 거래량(직전 5일 같은 시간 대비), 다른 종목의 등락.
     맞힐 것: T분 → 15:20.
3부(정보를 더한 확률 pup2): 1부의 값에 전날 밤 미국 시장(나스닥·반도체·S&P500), 변동성 지수(VIX), 환율, 코스닥·코스피 지수를 더한 43가지.
     모델 다섯 개(비슷한 날 30일·60일, 로지스틱, 부스팅, 랜덤 포레스트)의 확률을 평균한다. 맞힐 것은 1부와 같다.
배우는 방법: 로지스틱 회귀, 얕은 그래디언트 부스팅, 비슷한 날 찾기(k-최근접 30일). 해마다(2부는 달마다) 그 앞의 날로만 배워서 그 해(달)를 맞힌다.
읽는 법: AUC 0.5 = 동전 던지기. '오른다고 본 날'의 평균 등락(수수료 0.03% 뺌)이 0보다 뚜렷이 높아야(t 2 이상) 쓸 수 있다.
"""
import datetime, json, sys, urllib.request, warnings
import numpy as np
import bisect
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sim import lab as L
from sim import pupcore as PC
warnings.filterwarnings("ignore")
OUT = sys.argv[1] if len(sys.argv) > 1 else None
CODES = {"122630": "KODEX 레버리지", "233740": "KODEX 코스닥150레버리지"}
END = next((a for a in sys.argv[2:] if len(a) == 8 and a.isdigit()), "99999999")

def t(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else 0.0

def daily(code):
    return PC.daily(code, END)

pre_features = PC.pre_features      # 재료 · 모델은 sim/pupcore.py에 있다(장 시작 1초 판정 sim/fastpup.py와 같이 쓴다)

MODELS = {"로지스틱": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=500)),
          "부스팅": lambda: GradientBoostingClassifier(n_estimators=80, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=0),
          "비슷한 날 30일": lambda: make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=30))}

def walk(X, y, groups, min_train):
    """groups: 날짜순으로 늘어나는 묶음 번호(해·달). 각 묶음을 그 앞의 날로만 배워 맞힌다. 반환 {모델: 예측 확률(못 맞힌 곳은 nan)}"""
    P = {m: np.full(len(y), np.nan) for m in MODELS}
    for g in sorted(set(groups)):
        tr = groups < g; te = groups == g
        if tr.sum() < min_train or te.sum() == 0: continue
        for m, make in MODELS.items():
            mdl = make().fit(X[tr], (y[tr] > 0).astype(int)); P[m][te] = mdl.predict_proba(X[te])[:, 1]
    return P

def report(label, y, P, res):
    print("  %s" % label)
    for m, p in P.items():
        ok = ~np.isnan(p); yy, pp = y[ok], p[ok]
        if ok.sum() < 30: continue
        auc = roc_auc_score(yy > 0, pp); hi = pp >= np.quantile(pp, 2 / 3); lo = pp <= np.quantile(pp, 1 / 3); c55 = pp >= 0.55; c60 = pp >= 0.60
        row = {"label": label, "model": m, "n": int(ok.sum()), "auc": round(float(auc), 3), "all": round(float(yy.mean()), 3),
               "top": [int(hi.sum()), round(float(yy[hi].mean()), 3), round(t(yy[hi]), 2), round(float((yy[hi] > 0).mean() * 100), 1)],
               "bot": [int(lo.sum()), round(float(yy[lo].mean()), 3), round(t(yy[lo]), 2), round(float((yy[lo] > 0).mean() * 100), 1)],
               "p55": [int(c55.sum()), round(float(yy[c55].mean()), 3) if c55.sum() else 0, round(t(yy[c55]), 2)], "p60": [int(c60.sum()), round(float(yy[c60].mean()), 3) if c60.sum() else 0, round(t(yy[c60]), 2)]}
        res.append(row)
        print("    %-10s 맞혀 본 %4d일 | AUC %.3f | 전체 평균 %+.3f%% | 오른다고 본 위 1/3: %4d일 평균 %+.3f%% (t=%+.1f, 오른 날 %.0f%%) | 내린다고 본 아래 1/3: 평균 %+.3f%% (t=%+.1f, 오른 날 %.0f%%) | 확률 0.55↑ %d일 %+.3f%% (t=%+.1f) · 0.60↑ %d일 %+.3f%% (t=%+.1f)" % (
            m, row["n"], auc, row["all"], row["top"][0], row["top"][1], row["top"][2], row["top"][3], row["bot"][1], row["bot"][2], row["bot"][3], row["p55"][0], row["p55"][1], row["p55"][2], row["p60"][0], row["p60"][1], row["p60"][2]))

DD = {c: daily(c) for c in CODES}; PF = {c: pre_features(DD[c], None) for c in CODES}
RES = {"pre": [], "intra": [], "more": []}
PUP = {c: {} for c in CODES}
NAMES = PC.NAMES
print("══ 1부. 장 시작 전에 아는 것으로 그날 시가 → 종가를 맞히기 (해마다 그 앞의 해들로만 배움) ══")
for code, other in (("122630", "233740"), ("233740", "122630")):
    ds = [d for d in sorted(PF[code]) if d in PF[other]]
    X = np.array([[PF[code][d][k] for k in NAMES] + [PF[other][d][k] for k in ("gap", "pd", "r5", "ma20")] + [PF[code][d]["gap"] - PF[other][d]["gap"]] +
                  [1.0 if datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])).weekday() == w else 0.0 for w in range(4)] for d in ds], float)
    y = np.array([PF[code][d]["y"] for d in ds]); yr = np.array([int(d[:4]) for d in ds])
    print("%s — %d일 (%s ~ %s), 값 %d가지" % (CODES[code], len(ds), ds[0], ds[-1], X.shape[1]))
    P = walk(X, y, yr, 400)
    report(CODES[code] + " · 장 시작 전", y, P, RES["pre"])
    # 가장 좋은 모델의 해별 성적
    if OUT: json.dump({d: dict({m: (None if np.isnan(P[m][i]) else round(float(P[m][i]), 4)) for m in P}, y=round(float(y[i]), 4)) for i, d in enumerate(ds)}, open(OUT + "/pred_%s.json" % code, "w"), ensure_ascii=False)
    for i, d in enumerate(ds):
        PUP[code][d] = {"pup": None if np.isnan(P["비슷한 날 30일"][i]) else round(float(P["비슷한 날 30일"][i]), 4), "pup_gb": None if np.isnan(P["부스팅"][i]) else round(float(P["부스팅"][i]), 4),
                        "pup_lr": None if np.isnan(P["로지스틱"][i]) else round(float(P["로지스틱"][i]), 4),
                        "gap": round(float(PF[code][d]["gap"]), 3), "gap_other": round(float(PF[other][d]["gap"]), 3),
                        "gap_diff": round(float(PF[code][d]["gap"] - PF[other][d]["gap"]), 3), "vol5": round(float(PF[code][d]["vol5"]), 3)}
    for m in P:
        ok = ~np.isnan(P[m])
        for name, sel in (("확률 0.60 이상", P[m] >= 0.60), ("확률 0.45 이하", P[m] <= 0.45)):
            print("    %s '%s' 해별 평균(일수): " % (m, name) + " ".join("%d %+.2f(%d)" % (Y, y[(yr == Y) & ok & sel].mean() if ((yr == Y) & ok & sel).sum() else 0, ((yr == Y) & ok & sel).sum()) for Y in sorted(set(yr[ok]))))
    pm = P["로지스틱"]; ok = ~np.isnan(pm)
    print("    로지스틱 '확률 0.55 이상인 날만 시가에 사서 종가에 팔기' 해별 합: " + " ".join("%d %+.0f%%(%d일)" % (Y, y[(yr == Y) & ok & (pm >= 0.55)].sum(), ((yr == Y) & ok & (pm >= 0.55)).sum()) for Y in sorted(set(yr[ok]))))

print("\n══ 2부. 장 시작 뒤 T분에 아는 것으로 T분 → 15:20을 맞히기 (1분봉 1년, 달마다 그 앞의 달들로만 배움) ══")
def grid(tv, k, fill):
    g = [None] * 380
    for x in tv:
        i = (x[0] - 9 * 3600) // 60
        if 0 <= i < 380: g[i] = x[k] if k != -1 else (x[2] + x[3] + x[4]) / 3
    last = tv[0][1]
    for i in range(380):
        if g[i] is None: g[i] = last if fill else 0
        elif fill: last = g[i]
    return g
TV = {c: L.load_bars_tv("collect/data/kiwoom_min_%s.csv" % c) for c in CODES}
days = [d for d in TV["233740"] if d < END and d in TV["122630"] and len(TV["233740"][d]) >= 300 and len(TV["122630"][d]) >= 300 and d in PF["233740"] and d in PF["122630"]]
M = {}
if len(days) < 60:
    print("  1분봉이 %d일뿐이라 2부를 건너뜀(자료를 앞에서 끊었을 때)" % len(days)); CODES2 = ()
else:
    CODES2 = CODES
for c in CODES2:
    Cl = np.array([grid(TV[c][d], 4, True) for d in days], float); Op = np.array([TV[c][d][0][1] for d in days], float)
    Hi = np.array([grid(TV[c][d], 2, True) for d in days], float); Lw = np.array([grid(TV[c][d], 3, True) for d in days], float)
    Vo = np.array([grid(TV[c][d], 5, False) for d in days], float); Tp = np.array([grid(TV[c][d], -1, True) for d in days], float)
    M[c] = {"P": np.concatenate([Op[:, None], Cl], axis=1), "H": Hi, "L": Lw, "V": Vo, "VW": np.cumsum(Tp * Vo, axis=1) / np.maximum(1, np.cumsum(Vo, axis=1))}
mon = np.array([int(d[:6]) for d in days])
for code, other in ((("233740", "122630"), ("122630", "233740")) if CODES2 else ()):
    m, o = M[code], M[other]
    print("%s — %d일 (%s ~ %s)" % (CODES[code], len(days), days[0], days[-1]))
    for T in (5, 10, 30, 60, 120):
        cumv = m["V"][:, :T].sum(axis=1); base = np.array([cumv[max(0, i - 5):i].mean() if i else cumv[0] for i in range(len(days))])
        X = np.column_stack([np.log(m["P"][:, T] / m["P"][:, 0]) * 100, (m["P"][:, T] / m["VW"][:, T - 1] - 1) * 100, (m["H"][:, :T].max(axis=1) - m["L"][:, :T].min(axis=1)) / m["P"][:, 0] * 100,
                             (m["P"][:, T] - m["L"][:, :T].min(axis=1)) / np.maximum(1e-9, m["H"][:, :T].max(axis=1) - m["L"][:, :T].min(axis=1)), cumv / np.maximum(1, base),
                             np.log(o["P"][:, T] / o["P"][:, 0]) * 100, np.log(m["P"][:, T] / m["P"][:, 0]) * 100 - np.log(o["P"][:, T] / o["P"][:, 0]) * 100,
                             [PF[code][d]["gap"] for d in days], [PF[other][d]["gap"] for d in days], [PF[code][d]["pd"] for d in days], [PF[code][d]["ma20"] for d in days], [PF[code][d]["vol5"] for d in days], [PF[code][d]["r5"] for d in days]])
        X = np.clip(np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0), -50, 50)
        y = np.log(m["P"][:, 380] / m["P"][:, T]) * 100 - 0.03
        report("%s · 장 시작 %d분 뒤" % (CODES[code], T), y, walk(X, y, mon, 100), RES["intra"])

print("\n══ 3부. 정보를 더한 확률(pup2): 전날 밤 미국 시장·VIX·환율·코스닥·코스피 지수 + 모델 다섯 개 평균 ══")
try:
    EXT, (FX, FXK) = PC.fetch_ext(END)
except Exception as e:
    EXT = None; print("  밖의 자료를 못 받아 3부를 건너뜀:", e)
M5 = PC.models5()
if EXT:
    for code, other in (("233740", "122630"), ("122630", "233740")):
        ds = [d for d in sorted(PF[code]) if d in PF[other]]
        rows = []
        for d in ds:
            f, nq, gaps = PC.more(EXT, FX, FXK, d)
            rows.append(PC.row(PF[code][d], PF[other][d], d, f, nq, gaps))
        X = PC.clip(rows); y = np.array([PF[code][d]["y"] for d in ds]); yr = np.array([int(d[:4]) for d in ds])
        P = np.full((len(M5), len(y)), np.nan)
        for g_ in sorted(set(yr)):
            tr = yr < g_; te = yr == g_
            if tr.sum() < 400: continue
            for k, make in enumerate(M5.values()): P[k, te] = make().fit(X[tr], (y[tr] > 0).astype(int)).predict_proba(X[te])[:, 1]
        avg = P.mean(axis=0); ok = ~np.isnan(avg); yy, pp, yrs = y[ok], avg[ok], sorted(set(yr[ok]))
        line = "%s — %d일 채점, AUC %.3f |" % (CODES[code], ok.sum(), roc_auc_score(yy > 0, pp))
        for th in (0.50, 0.55, 0.60):
            sel = pp >= th; pos = sum(1 for Y in yrs if (sel & (yr[ok] == Y)).sum() and yy[sel & (yr[ok] == Y)].mean() > 0)
            line += " %.2f 이상: 해마다 %.0f일, 평균 %+.2f%% (t=%+.1f), 플러스인 해 %d/%d |" % (th, sel.sum() / len(yrs), yy[sel].mean(), t(yy[sel]), pos, len(yrs))
            RES["more"].append({"code": code, "th": th, "n": int(sel.sum()), "mean": round(float(yy[sel].mean()), 3), "t": round(t(yy[sel]), 2), "pos": pos, "years": len(yrs)})
        lo = pp <= 0.45; print(line + " 0.45 이하: %d일 평균 %+.2f%% (t=%+.1f)" % (lo.sum(), yy[lo].mean(), t(yy[lo])))
        for i, d in enumerate(ds):
            PUP[code].setdefault(d, {})["pup2"] = None if np.isnan(avg[i]) else round(float(avg[i]), 4)
if OUT:
    json.dump(RES, open(OUT + "/dayup.json", "w"), ensure_ascii=False)
    for c in CODES: json.dump(PUP[c], open(OUT + "/pup_%s.json" % c, "w"))
