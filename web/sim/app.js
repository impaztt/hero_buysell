(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const mk = (t, a) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const $ = id => document.getElementById(id);
  const won = v => { const r = Math.round(v); return (r < 0 ? '−' : '') + Math.abs(r).toLocaleString('ko-KR') + '원'; };
  const swon = v => (v > 0 ? '+' : '') + won(v);
  const man = v => { const a = Math.abs(v); const s = a >= 1e8 ? (a / 1e8).toFixed(2) + '억' : (a / 1e4).toLocaleString('ko-KR', { maximumFractionDigits: 0 }) + '만'; return (v < 0 ? '−' : '') + s + ' 원'; };
  const pct = (v, d = 2) => { const t = v.toFixed(d), z = +t === 0; return (z ? '' : v > 0 ? '+' : '−') + t.replace('-', '') + '%'; };      // 반올림해서 0이면 부호를 붙이지 않는다
  const iso = d => d.slice(0, 4) + '-' + d.slice(4, 6) + '-' + d.slice(6);
  const raw = s => s.replace(/-/g, '');
  const store = (k, v) => { try { localStorage.setItem('sim_' + k, v); } catch (e) {} };
  const load = k => { try { return localStorage.getItem('sim_' + k); } catch (e) { return null; } };
  const TAB = { 1: '국내 시장지수', 2: '국내 업종 · 테마', 3: '국내 파생', 4: '해외 주식', 5: '원자재', 6: '채권', 7: '기타' };
  const Z_ETF = [['20220101', '20250630', '찾은 기간 섞임', 'var(--zone1)'], ['20250701', '20261222', '검증하며 이미 열어 본 기간', 'var(--zone2)'], ['20261223', '20991231', '새 날', 'var(--zone3)']];
  const Z_SAPAL = [['20251201', '20260630', '찾은 기간', 'var(--zone1)'], ['20260701', '20260930', '검증 기간', 'var(--zone2)'], ['20261001', '20991231', '처음 대 본 기간', 'var(--zone3)']];
  const Z_T4 = Z_ETF;
  const METH = {      // [열쇠, 이름, 설명에 쓰는 말]. 앞의 것이 처음 고르는 방식
    gen: [['gr', '추천 · 고른 날 낮 + 급락한 날 밤 50%', '고른 날 9시 1분쯤 사서 종가에 팔고, 코스닥이 크게 빠지고 미국이 불안한 날에는 장 끝에 절반을 사서 다음 날 시가에 팝니다'], ['gb', '고른 날 낮만', '고른 날 9시 1분쯤 사서 종가에 팝니다']],
    pen: [['pn', '추천 · 고른 날 낮 70% + 급락한 날 밤 50% + CD 30%', '고른 날 낮에 계좌의 70%까지, 급락한 날 밤에 50%까지 들고, 30%는 늘 CD금리 ETF에 둡니다'], ['pc', '고른 날 낮 70% + CD 30%', '고른 날 낮에 계좌의 70%까지 들고, 30%는 늘 CD금리 ETF에 둡니다'], ['pb', '고른 날 낮 70%만', '고른 날 낮에 계좌의 70%까지만 들고 나머지는 현금으로 둡니다']],
  };
  const CDX = { pc: 'pb', pn: 'pn' };      // CD 이자를 더하는 방식 → 바탕 자료
  const etfRow = (e, k) => { const x = decode(e[CDX[k] || k]); return CDX[k] ? x.map((v, i) => v + ETF.cd[i] / 1e4) : x; };
  const QUICK = ['233740', '229200', '122630', '069500', '091160', '233160', '102110', '360750'];
  const BYC = {}; ETF.stocks.forEach(s => { BYC[s.c] = s; });
  const CHUNK = {};
  let mode = load('mode') === 'fix' ? 'fix' : 'comp', kind = load('kind') || 'etf', acct = load('acct') === 'pen' ? 'pen' : 'gen', meth = load('meth') || '', code = load('code') || '233740';
  let S = null, shown = 60, token = 0;

  /* 종목 고르기. 고를 수 있는 종목은 계좌마다 수백 개다(자주 보는 종목 단추는 지름길일 뿐) → 찾기 칸에 치면 바로 목록이 뜨고, '전체 N개에서 고르기'로 구분 · 순서별로 훑는다 */
  const norm = t => t.toLowerCase().replace(/\s+/g, '');
  ETF.stocks.forEach(s => { s.q = norm(s.n + s.c); });
  const pool = () => ETF.stocks.filter(s => acct === 'gen' || s.p);
  const matchStocks = (list, txt) => { const w = txt.toLowerCase().split(/\s+/).filter(Boolean); return w.length ? list.filter(s => w.every(x => s.q.includes(x))) : list; };      // 낱말이 모두 든 종목(띄어쓰기 · 대소문자 무시)
  const nf = n => n.toLocaleString('ko-KR');
  let pq = '', ptab = 0, psort = ['a', 'r', 'n'].includes(load('psort')) ? load('psort') : 'a', popen = false, pact = -1, plist = [];
  function fillList() {
    const q = $('etf-quick'); q.replaceChildren();
    const lab = document.createElement('span'); lab.className = 'mu'; lab.textContent = '자주 보는 종목'; q.appendChild(lab);
    QUICK.filter(c => BYC[c] && (acct === 'gen' || BYC[c].p)).forEach(c => { const b = document.createElement('button'); b.type = 'button'; b.textContent = BYC[c].n; b.dataset.c = c; b.setAttribute('aria-pressed', String(c === code)); b.addEventListener('click', () => choose(c, false)); q.appendChild(b); });
    $('etf-foot').textContent = '오른쪽 숫자는 ' + iso(ETF.days[0]) + ' ~ ' + iso(ETF.days[ETF.days.length - 1]) + '에 이 계좌의 추천 방식대로 했을 때의 수익률입니다(복리, 비용 포함). 종목마다 맞춘 값이 아니어서, 수익률이 높은 순으로 고르면 과거에 우연히 좋았던 종목을 고르게 됩니다. \'산 날 적음\'은 그동안 산 날이 60일이 안 되는 종목입니다. 인버스와 한 번도 사지 못한 종목(거래가 적거나 늦게 상장)은 목록에 없습니다' + (acct === 'pen' ? '. 퇴직연금으로 살 수 없는 종목(레버리지 등, 이름으로 어림)도 없습니다.' : '.');
    renderPanel();
  }
  function renderPanel() {
    const P = pool(), hit = matchStocks(P, pq), btn = $('etf-all');
    btn.textContent = popen ? '목록 접기 ▴' : '전체 ' + nf(P.length) + '개에서 고르기 ▾'; btn.setAttribute('aria-expanded', String(popen));
    $('etf-panel').hidden = !popen;
    if (!popen) return;
    const cnt = {}; hit.forEach(s => { cnt[s.t] = (cnt[s.t] || 0) + 1; });
    if (ptab && !cnt[ptab]) ptab = 0;
    const tabs = $('etf-tabs'); tabs.replaceChildren();
    [[0, '전체', hit.length]].concat(Object.keys(TAB).filter(t => cnt[t]).map(t => [+t, TAB[t], cnt[t]])).forEach(([t, n, c]) => {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = n + ' ' + nf(c); b.setAttribute('aria-pressed', String(ptab === t));
      b.addEventListener('click', () => { ptab = t; pact = -1; renderPanel(); }); tabs.appendChild(b);
    });
    const rk = acct === 'gen' ? 'gr' : 'pn', val = s => (s.s && s.s[rk] != null ? s.s[rk] : null);
    plist = hit.filter(s => !ptab || +s.t === ptab);
    if (psort === 'r') plist.sort((a, b) => (val(b) == null ? -1e9 : val(b)) - (val(a) == null ? -1e9 : val(a)));
    else if (psort === 'n') plist.sort((a, b) => a.n.localeCompare(b.n, 'ko'));
    else plist.sort((a, b) => (b.a || 0) - (a.a || 0));
    $('etf-sort').value = psort;
    const rows = $('etf-rows'); rows.replaceChildren(); rows.scrollTop = 0;
    plist.forEach((s, i) => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'prow' + (i === pact ? ' act' : ''); b.dataset.c = s.c; b.setAttribute('role', 'option'); b.setAttribute('aria-selected', String(s.c === code));
      const nm = document.createElement('span'); nm.className = 'nm'; nm.textContent = s.n;
      const v = val(s), rt = document.createElement('span'); rt.className = 'rt num' + (v > 0 ? ' up' : v < 0 ? ' down' : ''); rt.textContent = v == null ? '–' : pct(v, 1);
      const sub = document.createElement('span'); sub.className = 'sub'; sub.textContent = s.c + ' · ' + (TAB[s.t] || '기타') + (s.thin ? ' · 산 날 적음' : '');
      b.append(nm, rt, sub); b.addEventListener('click', () => choose(s.c, false)); rows.appendChild(b);
    });
    if (!plist.length) {
      const other = acct === 'pen' ? matchStocks(ETF.stocks.filter(s => !s.p), pq) : [];
      const p = document.createElement('p'); p.className = 'pempty';
      p.textContent = other.length ? '퇴직연금으로는 살 수 없는 종목입니다(레버리지 등). 일반 계좌로 바꾸면 ' + nf(other.length) + '개가 나옵니다: ' + other.slice(0, 3).map(s => s.n).join(', ') + (other.length > 3 ? ' 등' : '') : '찾는 말에 맞는 종목이 없습니다. 이름의 일부(예: 반도체)나 번호 여섯 자리로 찾아보세요.';
      rows.appendChild(p);
    }
    $('etf-n').textContent = (pq.trim() || ptab ? nf(P.length) + '개 가운데 ' : '') + nf(plist.length) + '개';
  }
  function showPick() {      // 지금 고른 종목을 한 줄로, 단추 · 목록의 표시도 같이
    const s = BYC[code], now = $('etf-now'); now.replaceChildren();
    if (s) { const l = document.createElement('span'); l.textContent = '지금 고른 종목 '; const b = document.createElement('b'); b.textContent = s.n; const t = document.createElement('span'); t.textContent = ' · ' + s.c + ' · ' + (TAB[s.t] || '기타'); now.append(l, b, t); }
    $('etf-quick').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.c === code)));
    $('etf-rows').querySelectorAll('button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.c === code)));
  }
  function choose(c, close) {      // 목록에서 누르면 목록은 그대로 둔다(연달아 다른 종목을 보게). Enter로 고르면 접는다
    code = c;
    if (close) { popen = false; pq = ''; pact = -1; $('etf').value = ''; renderPanel(); }
    refresh(true);
  }
  /* 방식마다의 평: [표시, 한두 문장]. 숫자는 기간을 바꿔도 맞는 것만 적는다 */
  const CMT = {
    gb: ['비교용', '고른 날 낮에만 들어갑니다. 돈이 들어가는 날이 1년에 40일 안팎이라 크게 내리는 장을 대부분 피하지만, 쭉 오르는 장도 놓칩니다.'],
    gr: ['추천', '낮에 더해 코스닥이 크게 빠진 날 밤에도 절반을 듭니다. 지금까지 본 것 가운데 근거가 가장 많습니다. 다만 사는 날의 기준값을 0.01만 바꿔도 5년 수익이 +212 ~ +353%로 달라지고, 2026년에 산 날은 47%만 이익이었습니다(코스닥150레버리지). 밤 몫은 코스닥150 ETF에서만 확인했습니다.'],
    pb: ['비교용', '고른 날 낮에 70%까지만 들어가고 나머지 돈은 이자 없이 놉니다.'],
    pc: ['비교용', '밤을 넣기 전의 추천입니다. 노는 30%에 CD 이자를 붙였습니다. 이자라 확실하지만 크지는 않습니다.'],
    pn: ['추천', '새 추천입니다. 급락한 날 밤을 더해 돈이 들어가는 날을 늘렸습니다. 사는 날의 기준값을 0.01만 바꿔도 5년 수익이 +62 ~ +84%로 달라집니다. 코스닥150에서만 확인했고, 퇴직연금에서 이 주문이 되는지는 키움에 확인해야 합니다.'],
    t5_0: ['추천', '낮과 급락한 날 밤 50%. 지금 권하는 구성입니다.'],
    t5_1: ['정할 것', '더 벌지만 새 신호가 아니라 돈을 더 넣은 것입니다. 밤에는 손절할 수 없어 하룻밤에 계좌의 약 10%까지 잃을 수 있고, 2008 ~ 2021년 지수로는 1년에 1%포인트쯤 더 벌면서 줄어든 폭이 더 깊었습니다.'],
    t5_2: ['시험용', '사고파는 비용이 생각보다 두 배여도 남는지 보려는 것입니다.'],
    t5_3: ['비교용', '밤을 넣기 전의 추천입니다. 30%는 CD에 두고 고른 날 낮에만 들어갑니다.'],
    t5_4: ['추천', '새 추천입니다. 돈이 들어가는 날이 1년 39일에서 55일로 늘고 줄어든 폭은 오히려 작아졌습니다. 퇴직연금에서 이 주문이 되는지는 키움에 확인해야 합니다.'],
    t5_5: ['시험용', '사고파는 비용이 생각보다 두 배여도 남는지 보려는 것입니다.'],
    t5_6: ['조건부', 'ETF 수수료가 한쪽 0.015% 이하이고 놀고 있는 현금에 이자가 거의 없을 때만 새 추천보다 낫습니다.'],
    idx0: ['추천', '추천 구성을 ETF가 없던 때까지 늘려 본 것입니다. 실제 ETF로 잰 2022년 뒤보다 훨씬 작게 법니다. 앞으로를 어림할 때는 이쪽이 더 정직합니다.'],
    idx1: ['비교용', '밤 없이 고른 날 낮에만 들어간 것입니다.'],
    idx2: ['비교용', '퇴직연금의 옛 구성입니다. 밤과 CD 이자가 빠져 있어 작게 나옵니다.'],
    k: ['안 됨', '살아남은 규칙이 아닙니다. 묶음을 키우면 이익과 손실이 같이 커질 뿐, 이길 힘이 늘지는 않습니다.'],
    b: ['안 됨', '처음 규칙입니다. 산 묶음의 대부분은 이익으로 끝나지만, 못 팔고 물린 묶음이 그보다 크게 잃어 시험한 종목 모두 손실이었습니다.'],
    u: ['안 됨', '벌면 그만은 잘 되는 날의 이익만 자릅니다. 크게 잃는 날은 목표에 닿아 본 적이 없는 날이라 그대로 남고, 가장 나쁜 날도 같습니다.'],
    d: ['안 됨', '잃으면 그만은 가장 나쁜 날을 줄입니다. 그래도 처음 규칙은 여전히 큰 손실이고, 최종 후보는 두면 돌아왔을 날까지 끊어 오히려 나빠집니다.'],
    s: ['안 됨', "날 고르기 규칙이 '산다'라고 한 날에만 사팔사팔을 한 것입니다. 쉬는 날의 큰 손실은 피하지만 처음 규칙은 사는 날에도 손실이고, 최종 후보는 거래한 날이 적어 우연과 구분되지 않습니다. 같은 날을 그냥 들고 있는 쪽이 훨씬 낫습니다."],
    w: ['안 됨', '벌면 그만과 잃으면 그만을 같이 넣은 것입니다. 덜 잃을 뿐 플러스가 되지 않았습니다. 멈춘 날의 대부분은 잃어서 멈춘 날입니다.'],
    hold: ['기준', '아무 판단 없이 시작 날 시가에 사서 끝 날 종가까지 둡니다. 크게 오르는 장에서는 이기기 어렵고, 내리는 장은 그대로 맞습니다.'],
  };
  const cmtOf = key => CMT[key] || CMT[key.slice(0, 1)] || ['', ''];
  const dec16 = t => { const b = atob(t), n = b.length / 2, a = new Int16Array(n); for (let i = 0; i < n; i++) { const v = b.charCodeAt(2 * i) | (b.charCodeAt(2 * i + 1) << 8); a[i] = v > 32767 ? v - 65536 : v; } return a; };
  const HC = {};
  function prices(id, p, days) {     // [첫 자리, 종가, 시가] → 날마다의 시가 · 종가(첫 종가 = 1)
    if (HC[id]) return HC[id];
    const c = dec16(p[1]), o = dec16(p[2]), C = {}, O = {}; let L = 0;
    for (let i = 0; i < c.length; i++) { L += c[i]; const d = days[p[0] + i]; C[d] = Math.exp(L / 30000); O[d] = Math.exp((L + o[i]) / 30000); }
    return (HC[id] = { C, O, first: days[p[0]] });
  }
  const hp = k => prices('H' + k, HOLD.s[k], HOLD.days);
  /* 쭉 들고 있기: 첫날 시가에 사서 날마다 종가로 셈한다. w = 종목 몫(나머지는 CD금리 ETF, cd가 없으면 현금). tax = 팔 때 이익에서 떼는 세금 */
  function holdLine(P, days, A, w, cd, tax) {
    const F = 0.00015, k = (1 - F) / (1 + F), Q = cd ? hp('cd') : null; let i0 = '', q0 = '', last = 1, q = 1;
    const v = days.map(d => {
      if (P.C[d] !== undefined) { if (!i0) i0 = d; last = P.C[d] / P.O[i0] * k; }
      if (Q && Q.C[d] !== undefined) { if (!q0) q0 = d; q = Q.C[d] / Q.O[q0] * k; }
      const g = A * (w * (i0 ? last : 1) + (1 - w) * q) - A;
      return A + (g > 0 ? g * (1 - tax) : g);
    });
    return { v, from: i0, own: i0 ? (last - 1) * 100 : 0, cdFrom: q0 };
  }
  function stats(v, A) { let pk = A, m = 0; v.forEach(x => { pk = Math.max(pk, x); m = Math.min(m, pk > 0 ? x / pk - 1 : 0); }); const V = v.length ? v[v.length - 1] : A; return { V, gain: V - A, ret: A ? (V / A - 1) * 100 : 0, mdd: m * 100 }; }
  const cut = (d, r, a, b) => { const D = [], R = []; d.forEach((x, i) => { if (x >= a && x <= b) { D.push(x); R.push(r[i]); } }); return [D, R]; };
  function curve(r, A, mo) { let E = A, C = 0; return r.map(x => { if (mo === 'comp') { E += E * x / 100; return E; } C += A * x / 100; return A + C; }); }
  const annual = (ret, n, mo) => { const y = n / 245; return y <= 0 ? 0 : mo === 'comp' ? (ret > -100 ? (Math.pow(1 + ret / 100, 1 / y) - 1) * 100 : -100) : ret / y; };
  /* 지금 탭에서 견줄 방식들과 들고 있을 종목 */
  function group() {
    if (kind === 'etf') {
      const s = BYC[code], e = (CHUNK[s.k] || {})[s.c] || {}, pen = acct === 'pen';
      return { list: METH[acct].map(([k, n]) => { return { id: k, key: k, n, d: ETF.days, r: etfRow(e, k) }; }),
        hold: e.h ? { P: prices('E' + s.c, e.h, ETF.days), n: s.n, w: pen ? 0.7 : 1, cd: pen, tax: !pen && +s.t >= 4 ? 0.154 : 0 } : null };
    }
    const cur = SERIES[+meth], all = SERIES.map((s, i) => ({ s, i })).filter(x => x.s.kind === kind);
    if (kind === 't4') { const pen = cur.acct === 'pen'; return { list: all.filter(x => x.s.acct === cur.acct).map(({ s, i }) => ({ id: String(i), key: s.k, n: s.n, d: s.d, r: s.r })), hold: { P: hp(pen ? '229200' : '233740'), n: pen ? 'KODEX 코스닥150' : 'KODEX 코스닥150레버리지', w: pen ? 0.7 : 1, cd: pen, tax: 0 } }; }
    if (kind === 'idx') { const pen = cur.n.startsWith('퇴직연금'); return { list: all.map(({ s, i }, j) => ({ id: String(i), key: 'idx' + j, n: s.n, d: s.d, r: s.r })), hold: { P: hp(pen ? 'kq1' : 'kq2'), n: pen ? '코스닥 지수' : '코스닥 지수 2배(대용)', w: pen ? 0.7 : 1, cd: false, tax: 0 } }; }
    const c = cur.k.split('_')[1];
    return { list: all.filter(x => x.s.k.split('_')[1] === c).map(({ s, i }) => ({ id: String(i), key: s.k, n: s.n.split(' · ').slice(1).join(' · '), d: s.d, r: s.r })), hold: { P: hp(c), n: cur.n.split(' · ')[0], w: 1, cd: false, tax: 0 } };
  }
  const holdName = h => '쭉 들고 있기 · ' + h.n + (h.w < 1 ? ' 70% + ' + (h.cd ? 'CD금리 ETF 30%' : '현금 30%') : '');
  function setMethods() {
    const sel = $('meth'); sel.replaceChildren();
    let list;
    if (kind === 'etf') list = METH[acct].map(([k, n]) => [k, n]);
    else list = SERIES.map((s, i) => [String(i), s]).filter(([i, s]) => s.kind === kind).map(([i, s]) => [i, s.n]);
    list.forEach(([k, n]) => { const o = document.createElement('option'); o.value = k; o.textContent = n; sel.appendChild(o); });
    if (list.some(x => x[0] === meth)) sel.value = meth; else { sel.value = list[0][0]; meth = sel.value; }
  }
  function decode(e) { const out = new Array(ETF.days.length).fill(0); if (!e) return out; let i = -1; for (let j = 0; j < e[0].length; j++) { i += e[0][j]; out[i] = e[1][j] / 1e4; } return out; }
  async function getChunk(k) {
    if (CHUNK[k]) return CHUNK[k];
    if (typeof ETF_DATA !== 'undefined') return (CHUNK[k] = ETF_DATA[k]);
    const r = await fetch('data/e' + String(k).padStart(2, '0') + '.json'); if (!r.ok) throw new Error('자료를 읽지 못했습니다');
    return (CHUNK[k] = await r.json());
  }
  async function buildSeries() {
    if (kind !== 'etf') { const s = SERIES[+meth]; return { d: s.d, r: s.r, base: s.a || null, note: s.note, zones: s.kind === 'sapal' ? Z_SAPAL : s.kind === 't4' ? Z_T4 : [], label: s.n, rec: s.k === 't5_0' ? 'gen' : s.k === 't5_4' ? 'pen' : '' }; }
    const s = BYC[code]; if (!s) return null;
    const C = await getChunk(s.k);
    const e = C[s.c] || {};
    const sr = decode(e[CDX[meth] || meth]); const nact = sr.filter(x => Math.abs(x) > 1e-9).length;
    const r = etfRow(e, meth);
    const m = METH[acct].find(x => x[0] === meth);
    const note = s.n + ' (' + s.c + ', ' + (TAB[s.t] || '기타') + ') · ' + (acct === 'gen' ? '일반 계좌' : '퇴직연금') + '. ' + m[2] + '. 사는 날의 판단은 모든 종목에 하나(코스닥150레버리지 · KODEX 레버리지의 시가로 계산)이고, 기준은 해마다 그 앞의 해로만 고른 값을 모든 종목에 똑같이 씁니다(종목마다 따로 맞추지 않음). 9시 1분쯤 사는 비용 · 수수료 포함' + (acct === 'pen' ? ', 세금 없음' + (CDX[meth] ? '. CD 이자는 어림한 값이라 밤 들기 비교 탭의 숫자와 1%포인트 안팎 다를 수 있음(KODEX 코스닥150 추천: 여기 +82.0%, 밤 들기 비교 +81.3%)' : '') : +s.t >= 4 ? ', 이익 난 매매마다 세금 15.4%를 이미 뺌(손실과 상계하지 않음)' : +s.t === 3 ? (s.c === '233740' ? ', 세금은 넣지 않음(식대로면 같은 날 사고판 것은 0이고 밤 몫까지 계산해도 5년에 몇천 원 아래. 키움 화면에서 한 건을 확인하는 일이 남음. 아래 읽는 법의 세금 항목)' : ', 세금은 넣지 않음(레버리지 등 파생형은 이익에 세금이 붙을 수 있음. 식대로면 같은 날 사고판 것은 0이지만 이 종목으로는 계산해 보지 않음)') : (/레버리지|선물|커버드콜|TR|혼합|롱숏|채권/.test(s.n) ? ', 세금은 넣지 않음(이 종류는 이익에 세금이 붙을 수 있음)' : ', 세금 없음(국내 주식형)')) + ((meth === 'gr' && s.c !== '233740') || (meth === 'pn' && s.c !== '229200') ? '. 밤 몫은 코스닥150 ETF에서만 확인했습니다' : '') + (CDX[meth] ? '. CD 몫은 KODEX CD금리액티브 기준 공통 값을 더한 어림입니다' : '') + (nact < 60 ? '. 이 종목은 2022년부터 산 날이 ' + nact + '일뿐입니다(상장이 늦었거나 거래대금이 적어 못 산 날이 많음)' : '');
    return { d: ETF.days, r, base: CDX[meth] ? sr : null, note, zones: Z_ETF, label: s.n, rec: meth === 'gr' && code === '233740' ? 'gen' : meth === 'pn' && code === '229200' ? 'pen' : '' };      // base: CD 이자를 뺀 손익(돈이 들어간 날을 셀 때 씀)
  }
  function panels() {
    ['etf', 't4', 'idx', 'sapal'].forEach(k => { $('k-' + k).setAttribute('aria-pressed', String(kind === k)); });
    $('etf-row').hidden = kind !== 'etf';
    $('meth-lab').firstChild.textContent = kind === 'etf' || kind === 't4' ? '방식' : kind === 'idx' ? '방식(지수 대용)' : '종목 · 묶음 크기';
  }
  async function refresh(keepDates) {
    const my = ++token;
    panels(); store('kind', kind); store('acct', acct); store('meth', meth); store('code', code); store('mode', mode);
    $('a-gen').setAttribute('aria-pressed', String(acct === 'gen')); $('a-pen').setAttribute('aria-pressed', String(acct === 'pen'));
    showPick();
    $('msg').textContent = kind === 'etf' ? '자료를 읽는 중…' : '';
    let s;
    try { s = await buildSeries(); } catch (e) { if (my === token) $('msg').textContent = String(e.message || e); return; }
    if (my !== token) return;
    if (!s) { $('msg').textContent = '그 이름의 종목을 찾지 못했습니다' + (acct === 'pen' ? '(퇴직연금으로 살 수 있는 종목만 나옵니다)' : ''); return; }
    $('msg').textContent = '';
    const prev = S; S = s;
    const f = $('from'), t = $('to');
    f.min = t.min = iso(S.d[0]); f.max = t.max = iso(S.d[S.d.length - 1]);
    const sameRange = prev && prev.d[0] === S.d[0] && prev.d[prev.d.length - 1] === S.d[S.d.length - 1];
    if (!(keepDates || sameRange) || !f.value || raw(f.value) < S.d[0] || raw(f.value) > S.d[S.d.length - 1]) f.value = iso(S.d[0]);
    if (!(keepDates || sameRange) || !t.value || raw(t.value) > S.d[S.d.length - 1] || raw(t.value) < S.d[0]) t.value = iso(S.d[S.d.length - 1]);
    $('snote').textContent = S.note + ' · 자료 ' + iso(S.d[0]) + ' ~ ' + iso(S.d[S.d.length - 1]) + ' (' + S.d.length.toLocaleString('ko-KR') + '거래일)';
    const q = $('quick'); q.replaceChildren();
    const last = S.d[S.d.length - 1], y = +last.slice(0, 4);
    const back = n => { let yy = y, mm = +last.slice(4, 6) - n; while (mm <= 0) { mm += 12; yy -= 1; } const dd = Math.min(+last.slice(6), new Date(yy, mm, 0).getDate()); return String(yy) + String(mm).padStart(2, '0') + String(dd).padStart(2, '0'); };
    const opts = [['처음부터', S.d[0]], ['올해', y + '0101'], ['최근 1년', back(12)], ['최근 6개월', back(6)]];
    if (S.zones.length) { const z = S.zones.filter(z => z[0] <= last).pop(); opts.push([z[2] + '만', z[0]]); }
    opts.forEach(([lab, d]) => { if (d < S.d[0]) d = S.d[0]; const b = document.createElement('button'); b.type = 'button'; b.textContent = lab; b.addEventListener('click', () => { $('from').value = iso(d); $('to').value = iso(last); run(); }); q.appendChild(b); });
    run();
  }

  const amtOf = t => { t = String(t).replace(/[,\s원]/g, ''); const m = /억/.test(t) ? 1e8 : /만/.test(t) ? 1e4 : 1, v = parseFloat(t.replace(/[^0-9.]/g, '')); return isFinite(v) && v > 0 ? Math.floor(v * m) : 0; };      // '1000만' · '1.5억' · '1,234.56'
  function run() {
    if (!S) return;
    const A = amtOf($('amt').value);
    $('amt').value = A.toLocaleString('ko-KR');
    const a = raw($('from').value), b = raw($('to').value);
    const bad = !A ? '금액을 숫자로 넣어 주세요(예: 10,000,000 또는 1000만).' : !a || !b ? '시작 날짜와 끝 날짜를 모두 넣어 주세요.' : a > b ? '시작 날짜가 끝 날짜보다 뒤입니다.' : '';
    $('msg').textContent = bad;
    const rows = []; let E = A, C = 0, peak = A, mdd = 0, worst = 0, worstD = '', plusSum = 0, minusSum = 0, active = 0, win = 0;
    S.d.forEach((d, i) => {
      if (d < a || d > b) return;
      const r = S.r[i] / 100, base = mode === 'comp' ? E : A, p = base * r;
      if (mode === 'comp') E += p; else C += p;
      const V = mode === 'comp' ? E : A + C;
      peak = Math.max(peak, V); mdd = Math.min(mdd, peak > 0 ? V / peak - 1 : 0);
      if (p < worst) { worst = p; worstD = d; }
      if (p > 0) plusSum += p; else minusSum += p;
      if (Math.abs(S.base ? S.base[i] : S.r[i]) > 1e-9) { active += 1; if (p > 0) win += 1; }
      rows.push([d, S.r[i], p, V]);
    });
    const G = group(), H = G.hold && rows.length ? holdLine(G.hold.P, rows.map(x => x[0]), A, G.hold.w, G.hold.cd, G.hold.tax) : null;
    if (H) rows.forEach((x, i) => { x[4] = H.v[i]; });
    const hs = H && H.from ? stats(H.v, A) : null;
    const V = rows.length ? rows[rows.length - 1][3] : A, gain = V - A, years = rows.length / 245;
    const ann = mode === 'comp' ? (A > 0 && V > 0 && years > 0 ? (Math.pow(V / A, 1 / years) - 1) * 100 : 0) : (A > 0 && years > 0 ? gain / A / years * 100 : 0);
    $('rtitle').textContent = S.label + ' · ' + (rows.length ? iso(rows[0][0]) + ' ~ ' + iso(rows[rows.length - 1][0]) : '-') + ' · ' + (mode === 'comp' ? '복리' : '원금 고정');
    const T = $('tiles'); T.replaceChildren();
    const tiles = [[mode === 'comp' ? '끝 금액' : '원금 + 쌓인 손익', man(V), ''], ['번 돈', swon(gain), gain >= 0 ? 'up' : 'down'], ['수익률', pct(A ? gain / A * 100 : 0, 1), gain >= 0 ? 'up' : 'down'], rows.length < 245 ? ['1년 환산', '1년이 안 되는 기간', ''] : [mode === 'comp' ? '1년 환산(복리)' : '1년 환산(단순)', pct(ann, 1), ann >= 0 ? 'up' : 'down'], ['가장 크게 줄어든 폭', pct(mdd * 100, 1), 'down'], ['가장 나쁜 하루', swon(worst) + (worstD ? ' (' + iso(worstD) + ')' : ''), 'down'], [S.base ? '돈이 들어간 날 · 그중 이익 난 날' : '손익이 생긴 날 · 이익 난 날', active + '일 · ' + win + '일', '']];
    if (mode === 'fix') tiles.push(['빼 둔 이익 합', swon(plusSum), 'up'], ['채워 넣은 손실 합', swon(minusSum), 'down']);
    if (hs) tiles.push(['쭉 들고 있었다면', man(hs.V) + ' (' + pct(hs.ret, 1) + ')', hs.gain >= 0 ? 'up' : 'down'], ['그때 가장 크게 줄어든 폭', pct(hs.mdd, 1), 'down']);
    tiles.forEach(([k, v, c]) => { const t = document.createElement('div'); t.className = 'tile'; const s1 = document.createElement('span'); s1.className = 'mu'; s1.textContent = k; const s2 = document.createElement('b'); s2.textContent = v; if (c) s2.className = c; t.append(s1, s2); T.appendChild(t); });
    comment(rows, A, G, H, hs, { V, gain, ret: A ? gain / A * 100 : 0, mdd: mdd * 100, active });
    chart(rows, A, hs); compare(a, b, A, G, H, hs); monthTable(rows, A, hs);
    shown = 60; dayTable(rows);
    $('more').onclick = () => { shown += 120; dayTable(rows); };
  }

  function yearly(rows, A) {        // 해마다 [이 방식 %, 들고 있기 %]
    const Y = []; let p = A, q = A, c = null;
    rows.forEach((x, i) => { const y = x[0].slice(0, 4); if (!c || c.y !== y) { c = { y, a: p, b: q }; Y.push(c); } c.A = x[3]; c.B = x[4]; p = x[3]; q = x[4]; });
    return Y.map(c => [c.y, mode === 'comp' ? c.A / c.a - 1 : (c.A - c.a) / A, c.B / c.b - 1]);
  }
  function comment(rows, A, G, H, hs, me) {
    const el = $('cmt'); el.replaceChildren();
    const say = (b, t) => { const p = document.createElement('p'); const x = document.createElement('b'); x.textContent = b; p.append(x, document.createTextNode(' ' + t)); el.appendChild(p); };
    if (!rows.length || !A) return;
    if (hs) {
      const df = me.V - hs.V, calm = me.mdd - hs.mdd, near = Math.abs(df) < A * 0.01;
      const head = !me.active ? '이 기간에는 사지 않았습니다.' : near ? '들고 있기와 비슷했습니다.' : df > 0 ? (calm > 1 ? '들고 있기보다 더 벌고 덜 흔들렸습니다.' : calm < -1 ? '들고 있기보다 더 벌었지만 더 흔들렸습니다.' : '들고 있기보다 더 벌었습니다.') : (calm > 1 && !(me.gain < 0 && hs.gain > 0) ? '들고 있기보다 덜 벌었지만 덜 흔들렸습니다.' : '들고 있기보다 못했습니다.');
      say(head.replace('더 벌고', me.gain < 0 ? '덜 잃고' : '더 벌고').replace('더 벌었', me.gain < 0 ? '덜 잃었' : '더 벌었').replace('덜 벌었', me.gain < 0 ? '더 잃었' : '덜 벌었'),
        '이 방식은 ' + pct(me.ret, 1) + ', 쭉 들고 있었다면 ' + pct(hs.ret, 1) + '로 차이는 ' + man(Math.abs(df)) + '입니다. 가장 크게 줄어든 폭은 ' + pct(me.mdd, 1) + ' 대 ' + pct(hs.mdd, 1) + '입니다.' + (G.hold.w < 1 ? ' 들고 있기는 퇴직연금 한도에 맞춰 ' + G.hold.n + ' 70%와 ' + (G.hold.cd ? 'CD금리 ETF' : '현금') + ' 30%로 셈했고, ' + G.hold.n + '만 보면 ' + pct(H.own, 1) + '입니다.' : '') + (G.hold.tax ? ' 들고 있기도 팔 때 이익의 15.4%를 세금으로 뺐습니다.' : ''));
      if (kind === 'etf' && +BYC[code].t >= 4) say('이 종목에는 맞지 않습니다.', '사는 날을 한국 코스닥 ETF로 고르기 때문에 해외 · 채권 · 원자재 ETF에서는 효과를 기대하기 어렵습니다. 들고 있기와 견주는 용도로만 보세요.');
      if (H.from > rows[0][0]) say('시작이 다릅니다.', '이 종목은 ' + iso(H.from) + '부터 값이 있어 들고 있기는 그날 시가에 산 것으로 봤습니다.');
      const Y = yearly(rows, A);
      if (Y.length > 1) { const lose = Y.filter(y => y[1] < y[2]); say('해로 나누면', Y.length + '개 해 가운데 ' + (Y.length - lose.length) + '개 해에서 들고 있기보다 나았습니다.' + (lose.length ? ' 못했던 해: ' + lose.map(y => y[0] + '년' + (lose.length < 5 ? '(' + pct(y[1] * 100, 1) + ' 대 ' + pct(y[2] * 100, 1) + ')' : '')).join(', ') + '.' + (lose.every(y => y[2] > 0) ? ' 모두 이 종목이 오른 해입니다.' : '') : '')); }
    } else if (G.hold) say('들고 있기는 셈하지 못했습니다.', '이 기간에 그 종목의 값이 없습니다.');
    const z = S.zones.filter(z => z[2] === '처음 대 본 기간' || z[2] === '검증하며 이미 열어 본 기간').pop(), last = rows[rows.length - 1][0];
    if (z && hs && rows[0][0] < z[0] && last >= z[0]) {
      const opened = z[2] !== '처음 대 본 기간';
      const [d, r] = cut(S.d, S.r, z[0], last), m = stats(curve(r, A, mode), A), h = stats(holdLine(G.hold.P, d, A, G.hold.w, G.hold.cd, G.hold.tax).v, A);
      say(opened ? '규칙을 찾은 뒤의 기간만 보면' : '규칙을 찾을 때 안 본 기간만 보면', '(' + iso(d[0]) + ' ~) 이 방식 ' + pct(m.ret, 1) + ', 들고 있기 ' + pct(h.ret, 1) + '입니다. 그 앞은 규칙을 찾을 때 본 날이 섞여 있어 실제보다 좋게 나옵니다.' + (opened ? ' 이 기간도 검증하면서 여러 번 열어 봐서 처음 보는 기간은 아닙니다.' : ''));
    }
    if (S.rec) say('앞으로는 이보다 훨씬 작게 봐야 합니다.', '여기 나온 숫자는 규칙을 고르고 검증하며 이미 여러 번 열어 본 기간의 것입니다. 앞으로 1년의 어림은 ' + (S.rec === 'gen' ? '약 +7 ~ +13%이고, 네 번에 한 번은 손실, 열에 한 번은 −11%보다 나쁩니다.' : '약 +3 ~ +4%이고, 네 번에 한 번은 손실, 열에 한 번은 −4%보다 나쁩니다. 밤에 드는 몫은 퇴직연금 계좌에서 그 주문이 되는지 확인하지 못했고, 안 되면 과거 숫자도 더 작습니다(2022년부터 +81% → +55%).'));
    if (kind !== 'sapal' && me.active < 30) say('기간이 짧습니다.', me.active ? '손익이 생긴 날이 ' + me.active + '일뿐이라 어느 쪽이 낫다고 말하기 어렵습니다.' : '이 기간에는 산 날이 없어 견줄 것이 없습니다.');
  }
  function row2(tb, on, name, chip, txt, cells, go) {       // 이름 · 숫자 한 줄과 평 한 줄
    const tr = tb.insertRow(), h = tr.insertCell(); if (on) tr.className = 'on';
    if (go) { const b = document.createElement('button'); b.type = 'button'; b.className = 'lk'; b.textContent = name; b.addEventListener('click', go); h.appendChild(b); } else h.appendChild(document.createTextNode(name));
    cells.forEach(([t, c]) => { const td = tr.insertCell(); td.textContent = t; td.className = 'num' + (c ? ' ' + c : ''); });
    const t2 = tb.insertRow(), td = t2.insertCell(); t2.className = 'cm' + (on ? ' on' : ''); td.colSpan = cells.length + 1;
    if (chip) { const s = document.createElement('span'); s.className = 'chip' + (chip === '추천' ? ' good' : ''); s.textContent = chip; td.appendChild(s); }
    td.appendChild(document.createTextNode(txt));
  }
  function compare(a, b, A, G, H, hs) {
    const T = $('cmp'), sum = $('cmp-sum'); T.replaceChildren(); sum.textContent = '';
    const L = G.list.map(m => { const [d, r] = cut(m.d, m.r, a, b); return Object.assign({ m, n: m.n, key: m.key, go: () => { meth = m.id; $('meth').value = meth; refresh(true); } }, stats(curve(r, A, mode), A), { k: d.length }); }).filter(x => x.k);
    if (hs) L.push(Object.assign({ n: holdName(G.hold), key: 'hold' }, hs));
    if (!L.length || !A) return;
    L.sort((x, y) => y.ret - x.ret);
    const real = L.filter(x => cmtOf(x.key)[0] !== '시험용'), top = real[0], calm = real.filter(x => Math.abs(x.gain) > A * 0.001).sort((x, y) => y.mdd - x.mdd)[0];
    const eff = real.filter(x => x.ret > 0).sort((x, y) => y.ret / Math.max(0.5, -y.mdd) - x.ret / Math.max(0.5, -x.mdd))[0];
    sum.textContent = (top.ret > 0 ? '이 기간에 가장 많이 번 것은 ‘' + top.n + '’(' + pct(top.ret, 1) + ')입니다.' : '이 기간에는 번 방식이 없고, 가장 덜 잃은 것은 ‘' + top.n + '’(' + pct(top.ret, 1) + ')입니다.')
      + (eff && eff !== top ? ' 줄어든 폭에 견줘 가장 나았던 것은 ‘' + eff.n + '’(' + pct(eff.ret, 1) + ', 줄어든 폭 ' + pct(eff.mdd, 1) + ')입니다.' : eff && eff === top ? ' 줄어든 폭에 견줘도 가장 나았습니다.' : calm && calm !== top ? ' 가장 덜 흔들린 것은 ‘' + calm.n + '’입니다.' : '');
    T.insertAdjacentHTML('beforeend', '<thead><tr><th>방식</th><th>끝 금액</th><th>수익률</th><th>줄어든 폭</th></tr></thead>');
    const tb = document.createElement('tbody');
    L.forEach(x => { const c = cmtOf(x.key); row2(tb, x.m && x.m.id === meth, x.n, c[0], c[1], [[man(x.V).replace(' 원', ''), ''], [pct(x.ret, 1), x.ret >= 0 ? 'up' : 'down'], [pct(x.mdd, 1), '']], x.go); });
    T.appendChild(tb);
  }
  /* 모든 탭 한눈에: 저마다의 전체 기간, 복리, 1년 환산 */
  function overview() {
    const T = $('all'), at = f => SERIES.findIndex(f), M = 1e7;
    const rows = [
      [at(s => s.k === 't5_0'), '20220101', '일반 계좌 추천', '233740', 1, false, '추천', '크게 내리는 장을 쉬면서 피한 덕이 큽니다. 크게 오른 2023년과 2025년에는 들고 있기보다 못했습니다.'],
      [at(s => s.k === 't5_4'), '20220101', '퇴직연금 새 추천', '229200', 0.7, true, '추천', '일반 계좌보다 덜 벌지만 훨씬 덜 흔들립니다. 퇴직연금에서 주문이 되는지 확인이 먼저입니다.'],
      [at(s => s.kind === 'idx' && s.n.startsWith('일반 계좌 · 추천')), '20080101', '일반 계좌 추천을 지수로 19년', 'kq2', 1, false, '참고', '길게 보면 1년에 버는 크기가 훨씬 작습니다. 앞으로의 기대는 이쪽에 가깝게 잡는 것이 맞습니다.'],
      [at(s => s.k === 'k_233740_1'), '20251201', '사팔사팔 최종 후보(묶음 1%)', '233740', 1, false, '안 됨', '거의 안 사서 덜 잃었을 뿐입니다. 처음 보는 기간에 이길 힘을 보이지 못했습니다.'],
      [at(s => s.k === 'b_233740'), '20251201', '사팔사팔 처음 규칙', '233740', 1, false, '안 됨', '자주 이기지만 물린 것이 더 크게 잃습니다. 실제 돈으로 할 방식이 아닙니다.'],
    ];
    T.insertAdjacentHTML('beforeend', '<thead><tr><th>방식 · 기간</th><th>1년 환산</th><th>줄어든 폭</th></tr></thead>');
    const tb = document.createElement('tbody');
    rows.forEach(([i, a, n, h, w, cd, chip, txt]) => {
      if (i < 0) return; const s = SERIES[i], [d, r] = cut(s.d, s.r, a, '99999999'), me = stats(curve(r, M, 'comp'), M), H = stats(holdLine(hp(h), d, M, w, cd, 0).v, M), x = annual(me.ret, d.length, 'comp'), y = annual(H.ret, d.length, 'comp');
      row2(tb, false, n + ' · ' + d[0].slice(0, 4) + '-' + d[0].slice(4, 6) + ' ~ ' + d[d.length - 1].slice(0, 4) + '-' + d[d.length - 1].slice(4, 6), chip, '들고 있기는 1년 ' + pct(y, 1) + ', 줄어든 폭 ' + pct(H.mdd, 1) + '. ' + txt, [[pct(x, 1), x >= 0 ? 'up' : 'down'], [pct(me.mdd, 1), '']], () => { kind = s.kind; meth = String(i); setMethods(); refresh(); $('cond').scrollIntoView({ block: 'start' }); });
    });
    T.appendChild(tb);
  }

  function chart(rows, A, hs) {
    const el = $('chart'); el.replaceChildren();
    const L = $('legend'); L.replaceChildren();
    const add = (c, t) => { const s = document.createElement('span'); const i = document.createElement('i'); i.style.background = c; s.append(i, document.createTextNode(t)); L.appendChild(s); };
    add('var(--l1)', mode === 'comp' ? '이 방식' : '이 방식(원금 + 쌓인 손익)'); if (hs) add('var(--l2)', '쭉 들고 있기'); add('var(--mu)', '시작 금액(점선)');
    if (!rows.length) return;
    const zs = S.zones.filter(z => z[1] >= rows[0][0] && z[0] <= rows[rows.length - 1][0]);
    zs.forEach(z => add(z[3], z[2]));
    const W = Math.max(300, el.clientWidth), H = Math.round(Math.min(340, Math.max(220, W * 0.4))), m = { t: 10, r: hs ? 62 : 10, b: 22, l: 64 };
    let lo = A, hi = A; rows.forEach(r => { lo = Math.min(lo, r[3]); hi = Math.max(hi, r[3]); if (hs) { lo = Math.min(lo, r[4]); hi = Math.max(hi, r[4]); } });
    const pad = (hi - lo) * 0.06 || A * 0.01 || 1; lo -= pad; hi += pad;
    const n = rows.length, x = i => m.l + (W - m.l - m.r) * (n > 1 ? i / (n - 1) : 0.5), y = v => m.t + (H - m.t - m.b) * (hi - v) / (hi - lo);
    const svg = mk('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': '돈의 변화' });
    zs.forEach(z => { const i0 = rows.findIndex(r => r[0] >= z[0]); let i1 = -1; rows.forEach((r, i) => { if (r[0] <= z[1]) i1 = i; }); if (i0 < 0 || i1 < i0) return; svg.appendChild(mk('rect', { x: x(i0), y: m.t, width: Math.max(1, x(i1) - x(i0)), height: H - m.t - m.b, fill: z[3] })); });
    const st = (() => { const raw = (hi - lo) / 4, p = Math.pow(10, Math.floor(Math.log10(raw))); const k = raw / p; return (k < 1.5 ? 1 : k < 3.5 ? 2 : k < 7.5 ? 5 : 10) * p; })();
    for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) { svg.appendChild(mk('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: 'var(--line)' })); const t = mk('text', { x: m.l - 6, y: y(v) + 4, 'text-anchor': 'end' }); t.textContent = man(v).replace(' 원', ''); svg.appendChild(t); }
    svg.appendChild(mk('line', { x1: m.l, x2: W - m.r, y1: y(A), y2: y(A), stroke: 'var(--mu)', 'stroke-dasharray': '4 4' }));
    let lastLab = '';
    rows.forEach((r, i) => { const lab = n > 400 ? r[0].slice(0, 4) : r[0].slice(0, 6); if (lab !== lastLab && (n > 400 || +r[0].slice(4, 6) % 3 === 1)) { lastLab = lab; const t = mk('text', { x: x(i), y: H - 6, 'text-anchor': 'middle' }); t.textContent = n > 400 ? lab : lab.slice(2, 4) + '-' + lab.slice(4); svg.appendChild(t); } });
    const line = (k, c) => svg.appendChild(mk('polyline', { points: rows.map((r, i) => x(i).toFixed(1) + ',' + y(r[k]).toFixed(1)).join(' '), fill: 'none', stroke: c, 'stroke-width': 2, 'stroke-linejoin': 'round' }));
    if (hs) line(4, 'var(--l2)');
    line(3, 'var(--l1)');
    if (hs) { const z = rows[n - 1]; let p = y(z[3]), q = y(z[4]); if (Math.abs(p - q) < 14) { const c = (p + q) / 2, s = p <= q ? 7 : -7; p = c - s; q = c + s; } [[p, '이 방식'], [q, '들고 있기']].forEach(([yy, t]) => { const e = mk('text', { x: W - m.r + 6, y: yy + 4, style: 'fill:var(--fg);font-family:var(--f-body)' }); e.textContent = t; svg.appendChild(e); }); }
    const cross = mk('line', { y1: m.t, y2: H - m.b, stroke: 'var(--mu)', 'stroke-dasharray': '3 3', visibility: 'hidden' }); svg.appendChild(cross);
    const hit = mk('rect', { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: 'transparent' }); svg.appendChild(hit);
    el.appendChild(svg);
    const tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; el.appendChild(tip);
    hit.addEventListener('pointermove', ev => { const rc = svg.getBoundingClientRect(); const px = (ev.clientX - rc.left) * W / rc.width; const i = Math.max(0, Math.min(n - 1, Math.round((px - m.l) / (W - m.l - m.r) * (n - 1)))); const r = rows[i]; cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.setAttribute('visibility', 'visible'); tip.hidden = false; tip.textContent = iso(r[0]) + ' · 그날 ' + pct(r[1]) + ' ' + swon(r[2]) + (hs ? '\n이 방식 ' + man(r[3]) + ' · 들고 있기 ' + man(r[4]) : ' · ' + man(r[3])); const cx = ev.clientX - el.getBoundingClientRect().left; tip.style.left = Math.max(0, Math.min(el.clientWidth - tip.offsetWidth, cx + 10)) + 'px'; tip.style.top = '4px'; });
    hit.addEventListener('pointerleave', () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); });
  }

  function monthTable(rows, A, hs) {
    let pv = A;
    const M = {}; rows.forEach(r => { const k = r[0].slice(0, 6); const x = (M[k] = M[k] || { p: 0, act: 0, first: null, last: null, h0: pv }); x.p += r[2]; if (hs) { x.h1 = r[4]; pv = r[4]; } if (Math.abs(r[1]) > 1e-9) x.act++; if (x.first === null) x.first = r[3] - r[2]; x.last = r[3]; });
    const T = $('months'); T.replaceChildren();
    T.insertAdjacentHTML('beforeend', '<thead><tr><th>달</th><th>그달 손익</th><th>그달 %</th>' + (hs ? '<th>들고 있기 %</th>' : '') + '<th>손익이 생긴 날</th><th>달 끝 금액</th></tr></thead>');
    const tb = document.createElement('tbody');
    Object.keys(M).sort().reverse().forEach(k => { const x = M[k]; const tr = tb.insertRow(); const den = mode === 'comp' ? x.first : A; const pc = den ? x.p / den * 100 : 0; const hr = hs && x.h0 ? (x.h1 / x.h0 - 1) * 100 : 0; [k.slice(0, 4) + '-' + k.slice(4), swon(x.p), pct(pc)].concat(hs ? [pct(hr)] : [], [x.act + '일', man(x.last)]).forEach((v, i) => { const td = tr.insertCell(); td.textContent = v; td.className = 'num' + ((i === 1 || i === 2) ? (x.p >= 0 ? ' up' : ' down') : hs && i === 3 ? (hr >= 0 ? ' up' : ' down') : ''); }); });
    T.appendChild(tb);
  }

  function dayTable(rows) {
    const T = $('days'); T.replaceChildren();
    T.insertAdjacentHTML('beforeend', '<thead><tr><th>날</th><th>그날 수익률</th><th>그날 손익</th><th>' + (mode === 'comp' ? '가진 돈' : '원금 + 쌓인 손익') + '</th></tr></thead>');
    const tb = document.createElement('tbody');
    rows.slice().reverse().slice(0, shown).forEach(r => { const tr = tb.insertRow(); const on = Math.abs(r[1]) > 1e-9; [iso(r[0]), on ? pct(r[1], 3) : '안 함', Math.abs(r[2]) >= 0.5 ? swon(r[2]) : '0원', man(r[3])].forEach((v, i) => { const td = tr.insertCell(); td.textContent = v; td.className = 'num' + ((i === 1 || i === 2) && on ? (r[2] >= 0 ? ' up' : ' down') : ''); }); });
    T.appendChild(tb);
    $('more').hidden = shown >= rows.length;
  }

  ['etf', 't4', 'idx', 'sapal'].forEach(k => $('k-' + k).addEventListener('click', () => { if (kind === k) return; kind = k; meth = ''; setMethods(); refresh(); }));
  $('a-gen').addEventListener('click', () => { if (acct === 'gen') return; acct = 'gen'; meth = ''; setMethods(); fillList(); refresh(true); });
  $('a-pen').addEventListener('click', () => { if (acct === 'pen') return; acct = 'pen'; meth = ''; if (!BYC[code] || !BYC[code].p) code = '229200'; setMethods(); fillList(); refresh(true); });
  $('meth').addEventListener('change', () => { meth = $('meth').value; refresh(true); });
  const markAct = () => $('etf-rows').querySelectorAll('button').forEach((b, i) => { b.classList.toggle('act', i === pact); if (i === pact) b.scrollIntoView({ block: 'nearest' }); });
  $('etf').addEventListener('input', () => { pq = $('etf').value; pact = -1; popen = true; renderPanel(); });      // 치는 대로 목록이 줄어든다
  $('etf').addEventListener('focus', () => { if (!popen) { popen = true; renderPanel(); } });
  $('etf').addEventListener('keydown', e => {
    if (e.isComposing || e.keyCode === 229) return;      // 한글을 조합하는 중의 Enter는 글자를 끝내는 것이다
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (!popen) { popen = true; renderPanel(); return; } if (!plist.length) return; pact = e.key === 'ArrowDown' ? Math.min(plist.length - 1, pact + 1) : Math.max(0, pact - 1); markAct(); }
    else if (e.key === 'Enter') { e.preventDefault(); const k = norm(pq), s = pact >= 0 ? plist[pact] : k ? (plist.find(x => x.c.toLowerCase() === k || norm(x.n) === k) || plist[0]) : null; if (s) choose(s.c, true); }      // 번호 · 이름이 꼭 맞는 종목, 없으면 목록의 첫 줄
    else if (e.key === 'Escape' && popen) { popen = false; pact = -1; renderPanel(); }
  });
  $('etf-all').addEventListener('click', () => { popen = !popen; pact = -1; if (!popen) { pq = ''; ptab = 0; $('etf').value = ''; } renderPanel(); });
  $('etf-sort').addEventListener('change', () => { psort = $('etf-sort').value; store('psort', psort); pact = -1; renderPanel(); });
  ['from', 'to'].forEach(id => $(id).addEventListener('change', run));
  $('amt').addEventListener('change', run);
  $('amt').addEventListener('keydown', e => { if (e.key === 'Enter') run(); });
  const setMode = mo => { mode = mo; store('mode', mo); $('m-comp').setAttribute('aria-pressed', String(mo === 'comp')); $('m-fix').setAttribute('aria-pressed', String(mo === 'fix')); run(); };
  $('m-comp').addEventListener('click', () => setMode('comp'));
  $('m-fix').addEventListener('click', () => setMode('fix'));
  if (!['etf', 't4', 'idx', 'sapal'].includes(kind)) kind = 'etf';
  if (!BYC[code] || (acct === 'pen' && !BYC[code].p)) code = acct === 'pen' ? '229200' : '233740';
  setMethods(); fillList(); overview(); setMode(mode); refresh();
  let tm; window.addEventListener('resize', () => { clearTimeout(tm); tm = setTimeout(run, 150); });
})();
