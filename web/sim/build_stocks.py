"""시뮬레이터용: 모든 ETF에 같은 규칙(기준 종목에서 해마다 앞의 해로 고른 값 그대로)을 대 날마다 손익을 만든다.

  python3 -m web.sim.build_stocks          전체(여러 코어로 몇 분) → collect/data/simpage/stocks_raw.json → 묶기
  python3 -m web.sim.build_stocks --pack   묶기만: stocks_raw.json → etf_index.json · chunks/eNN.json
그다음 python3 -m web.sim.build 로 화면을 만든다. 먼저 있어야 하는 것(collect/data/simpage/, 저장소에 없음):
  cd_part.json  퇴직연금 30%를 CD에 둔 몫의 날마다 %(2022-01-03부터. 모자란 뒤쪽 날은 CD금리 ETF의 등락 × 0.3으로 잇는다)
해마다의 기준은 그림자 매매가 실제로 쓰는 collect/data/rethink.json의 B다(2026-12-22에 바꿈. 전에는 시험대가 따로 고른 값이라 '밤 들기 비교'와 숫자가 달랐다).
"""
import json, math, os, sys, multiprocessing as mp
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from sim import day_eval as E
from web.sim import hold as H
SP = os.path.join(ROOT, 'collect', 'data', 'simpage')
PLAN = {y: {'a': v['a'], 'g': v['g']} for y, v in json.load(open(os.path.join(ROOT, 'collect', 'data', 'rethink.json')))['params']['B'].items() if y >= '2022'}
STRAT = {'gen_base': 'sim/day_strats/base_cal2.py', 'gen_rec': 'sim/day_strats/e4_nbv.py', 'pen_base': 'sim/day_strats/base_cal2.py', 'pen_rec': 'sim/day_strats/e4_nbv.py'}
G = {}

def params(k, code, pk):
    p = dict(pk, code=code, frac=1.0 if k.startswith('gen') else 0.7)      # 퇴직연금은 주식 몫만. CD 30%는 공통 열로 더한다
    return dict(p, nb_code=code, nb_frac=0.5, nb_k=0.8, nb_vix=20.0) if k.endswith('_rec') else p

def series(k, code, D, mods):
    acc = 'pen' if k.startswith('pen') else 'gen'
    groups = {}
    for y, pk in PLAN.items():
        groups.setdefault(json.dumps(params(k, code, pk), sort_keys=True), []).append(y)
    out = {}
    for pj, ys in groups.items():
        m = mods[STRAT[k]]
        rows, legs, _ = E.run(m.make(dict(m.PARAMS, **json.loads(pj))), D, acc, '20220101')
        for r in rows:
            if r[0][:4] in ys:
                out[r[0]] = r[1]
    return [out[d] for d in sorted(out)]

def one(code):
    D = G['D']; mods = G['mods']; meta = D.meta[code]
    res = {}
    for k in ('gen_base', 'gen_rec') + (('pen_base', 'pen_rec') if meta['pension'] else ()):
        res[k] = series(k, code, D, mods)
    return code, res

def pack():
    """날마다 손익(%)을 0이 아닌 날만 (앞 날과의 간격, 값 × 10000)으로 줄여 40종목씩 나눠 담는다."""
    R = json.load(open(os.path.join(SP, 'stocks_raw.json'))); days = R['days']
    J = json.load(open(os.path.join(ROOT, 'collect', 'data', 'etf', 'list.json')))
    L = {x['code']: x for x in (J if isinstance(J, list) else J.get('items') or J.get('list') or [])}
    cds = json.load(open(os.path.join(SP, 'cd_part.json')))
    cd = H.cd()
    ks = sorted(cd)
    for d in days[len(cds):]:
        j = ks.index(d) if d in cd else 0
        cds.append(0.3 * (cd[d][1] / cd[ks[j - 1]][1] - 1) * 100 if j else 0.0)
    KEY = {'gen_base': 'gb', 'gen_rec': 'gr', 'pen_base': 'pb', 'pen_rec': 'pn'}
    amount = lambda c: int(L.get(c, {}).get('amount') or 0)
    stocks, chunks = [], {}
    for c in sorted(R['res'], key=lambda c: -amount(c)):
        res, meta = R['res'][c], R['meta'][c]
        nz = sum(abs(x) > 1e-9 for x in res['gen_base'])
        if nz == 0 and not any(abs(x) > 1e-9 for x in res['gen_rec']):
            continue
        enc, summ = {}, {}
        for k, v in res.items():
            idx = [i for i, x in enumerate(v) if abs(x) > 1e-9]
            enc[KEY[k]] = [[i - p for i, p in zip(idx, [-1] + idx)], [round(v[i] * 1e4) for i in idx]]
            summ[KEY[k]] = round((math.prod(1 + (x + (cds[i] if k == 'pen_rec' else 0)) / 100 for i, x in enumerate(v)) - 1) * 100, 1)
        h = H.pack(H.etf(c), days)                                # 쭉 들고 있기(시가 · 종가)
        if h:
            enc['h'] = h
        k = len(stocks) // 40
        chunks.setdefault(k, {})[c] = enc
        stocks.append({'c': c, 'n': meta['name'], 't': meta['tab'], 'p': int(meta['pension']), 'k': k, 'a': amount(c), 'thin': int(nz < 60), 's': summ})
    out = os.environ.get('SIMPAGE_OUT', SP)
    os.makedirs(os.path.join(out, 'chunks'), exist_ok=True)
    for k, v in chunks.items():
        open(os.path.join(out, 'chunks', 'e%02d.json' % k), 'w').write(json.dumps(v, separators=(',', ':')))
    open(os.path.join(out, 'etf_index.json'), 'w').write(json.dumps({'days': days, 'cd': [round(x * 1e4) for x in cds], 'stocks': stocks}, ensure_ascii=False, separators=(',', ':')))
    print('종목 %d개, 묶음 %d개, %s ~ %s' % (len(stocks), len(chunks), days[0], days[-1]))


def main():
    if '--pack' not in sys.argv:
        D = E.load_data(); G['D'] = D
        G['mods'] = {p: E.load_strat(p) for p in set(STRAT.values())}
        days = sorted({d for d in D.days if d >= '20220101'})
        codes = sorted(D.meta)
        with mp.get_context('fork').Pool(int(os.environ.get('PROCS', '6'))) as pool:
            R = pool.map(one, codes, chunksize=8)
        json.dump({'days': days, 'meta': {c: D.meta[c] for c in codes}, 'res': dict(R)}, open(os.path.join(SP, 'stocks_raw.json'), 'w'))
    pack()


if __name__ == '__main__':
    main()
