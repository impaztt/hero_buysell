"""17년 일봉으로 본 밤/낮과 '밤에 들고 갈 조건'(docs/handoff.md §4-6). 일봉은 네이버에서 받는다(키움 일봉은 ka10081).
  uv run --with numpy python sim/study_night.py [종목코드] [결과를 JSON으로 둘 폴더]
"""
import json, sys, urllib.request
import numpy as np
code = next((a for a in sys.argv[1:] if len(a) == 6 and a.isdigit()), "122630")
OUT = next((a for a in sys.argv[1:] if not (len(a) == 6 and a.isdigit())), None)
req = urllib.request.Request("https://api.stock.naver.com/chart/domestic/item/%s/day?startDateTime=200001010000&endDateTime=209912312359" % code, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=40) as r:
    d = json.loads(r.read().decode())
d = [x for x in d if x.get("openPrice") and x.get("closePrice")]
dt = np.array([x["localDate"] for x in d]); O = np.array([x["openPrice"] for x in d], float); C = np.array([x["closePrice"] for x in d], float); H = np.array([x["highPrice"] for x in d], float)
night = np.log(O[1:] / C[:-1]) * 100; day = np.log(C / O) * 100; yr = np.array([int(x[:4]) for x in dt]); FEE = 0.03   # 왕복 수수료 %
def t(x): x = np.asarray(x, float); return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else 0.0
print("일봉 %d개 (%s ~ %s). 밤 = 종가(15:30) → 다음 날 시가, 낮 = 시가 → 종가. 로그 등락(%%)" % (len(d), dt[0], dt[-1]))
big = np.abs(night) > 25; print("밤사이 25%% 넘게 벌어진 날(분할 의심):", dt[1:][big].tolist())
R = {"years": []}
print("\n연도   | 밤 합    낮 합   | 낮이 오른 날의 밤: 평균(횟수) | 낮이 내린 날의 밤: 평균(횟수) | 계속 보유")
for y in sorted(set(yr.tolist())):
    m = yr[1:] == y; up = m & (day[:-1] > 0); dn = m & (day[:-1] <= 0)
    print("%d   | %+7.1f %+7.1f | %+5.2f (%3d)                 | %+5.2f (%3d)                 | %+7.1f" % (y, night[m].sum(), day[1:][m].sum(), night[up].mean(), up.sum(), night[dn].mean(), dn.sum(), night[m].sum() + day[1:][m].sum()))
    R["years"].append([y, round(float(night[m].sum()), 1), round(float(day[1:][m].sum()), 1), round(float(night[up].mean()), 3), int(up.sum()), round(float(night[dn].mean()), 3), int(dn.sum())])
print("전체   | %+7.1f %+7.1f | 밤 평균 %+.3f (t=%+.1f), 낮 평균 %+.3f (t=%+.1f)" % (night.sum(), day[1:].sum(), night.mean(), t(night), day[1:].mean(), t(day[1:])))
ma = lambda k: np.array([C[max(0, i - k + 1):i + 1].mean() for i in range(len(C))])
conds = [("조건 없이 매일 밤 보유", np.ones(len(night), bool)),
         ("그날 낮이 오른 날만", day[:-1] > 0), ("그날 낮이 내린 날만", day[:-1] <= 0),
         ("그날 낮이 1% 넘게 오른 날만", day[:-1] > 1), ("그날 낮이 1% 넘게 내린 날만", day[:-1] < -1),
         ("종가가 20일 평균 위", C[:-1] > ma(20)[:-1]), ("종가가 20일 평균 아래", C[:-1] <= ma(20)[:-1]),
         ("종가가 60일 평균 위", C[:-1] > ma(60)[:-1]), ("종가가 120일 평균 위", C[:-1] > ma(120)[:-1]),
         ("20일 평균 위 + 그날 낮이 오름", (C[:-1] > ma(20)[:-1]) & (day[:-1] > 0)), ("60일 평균 위 + 그날 낮이 오름", (C[:-1] > ma(60)[:-1]) & (day[:-1] > 0)),
         ("종가가 그날 고가에서 0.5% 안쪽", C[:-1] >= H[:-1] * 0.995)]
print("\n밤 보유 조건(17년)                 | 밤 수 | 평균 %% (t) | 수수료 뺀 합 %% | 이긴 밤 | 가장 나쁜 밤 | −3%% 이하 | 최대 낙폭 | 이익 난 해 | 2010~18 / 2019~26 (수수료 뺀 합)")
R["conds"] = []; cut = yr[1:] <= 2018
for name, m in conds:
    x = night[m]; net = np.where(m, night - FEE, 0.0); cum = np.cumsum(net); dd = float((cum - np.maximum.accumulate(cum)).min())
    yrs = sorted(set(yr[1:][m].tolist())); win_y = sum(1 for y in yrs if net[yr[1:] == y].sum() > 0)
    print("%-30s | %4d | %+6.3f (%+4.1f) | %+8.1f | %4.1f%% | %+6.1f | %4d | %+7.1f | %2d/%2d | %+7.1f / %+7.1f" % (name, m.sum(), x.mean(), t(x), net.sum(), (x > 0).mean() * 100, x.min(), (x <= -3).sum(), dd, win_y, len(yrs), net[cut].sum(), net[~cut].sum()))
    R["conds"].append([name, int(m.sum()), round(float(x.mean()), 3), round(t(x), 2), round(float(net.sum()), 1), round(float((x > 0).mean() * 100), 1), round(float(x.min()), 1), int((x <= -3).sum()), round(dd, 1), win_y, len(yrs), round(float(net[cut].sum()), 1), round(float(net[~cut].sum()), 1)])
print("\n밤의 위험(17년): 표준편차 %.2f%%, −3%% 이하 %d번, −5%% 이하 %d번, −10%% 이하 %d번 / %d밤. 2026년만: 표준편차 %.2f%%, −5%% 이하 %d번 / %d밤" % (night.std(ddof=1), (night <= -3).sum(), (night <= -5).sum(), (night <= -10).sum(), len(night), night[yr[1:] == 2026].std(ddof=1), (night[yr[1:] == 2026] <= -5).sum(), (yr[1:] == 2026).sum()))
print("낮의 위험(17년): 표준편차 %.2f%%, −3%% 이하 %d번, −5%% 이하 %d번" % (day.std(ddof=1), (day <= -3).sum(), (day <= -5).sum()))
print("계속 보유(17년) 합 %+.1f%%, 최대 낙폭 %.1f%%" % (night.sum() + day[1:].sum(), float((np.cumsum(night + day[1:]) - np.maximum.accumulate(np.cumsum(night + day[1:]))).min())))
R["risk"] = {"sd": round(float(night.std(ddof=1)), 2), "le3": int((night <= -3).sum()), "le5": int((night <= -5).sum()), "n": int(len(night))}
if OUT: json.dump(R, open(OUT + "/study3.json", "w"), ensure_ascii=False)
