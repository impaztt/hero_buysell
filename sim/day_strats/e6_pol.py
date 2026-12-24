"""e6 장중 운용 정책들(1분봉). 정책은 policy(X, **kw) → [(w, 산 값, 판 값, 꼬리표)]. X는 e6_lib.Day.

갈래
  E  하는 날 사는 때: 시각 · 지정가(9:01 값 아래) · 첫 눌림 · 평균가 · 나눠 사기
  A  하는 날 더 사기: 시가 범위 돌파 · 확인 뒤(시각 T에 9:01 값과 평균가 위) · 눌림(물타기)
  X  하는 날 파는 때: 평균가 정리 + 다시 사기(①+) · 고점에서 밀리면 · 손절 · 시각 T에 약하면
  R  쉬는 날 장중 들어가기: 시각 T에 시가 · 평균가 위로 강하면 / 아까운 날(판정 근처) / RSI · 거래량 돌파
"""
import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e6_lib import Day, leg_ret, half_tick, tick, idxmins  # noqa: E402


def _w(X, frac=1.0, vt=True):
    return frac * (X.vw if vt else 1.0)


def _p901(X):
    k = X.k_at(901)
    return k, X.mbuy(k)


# ---------------------------------------------------------------- E 사는 때
def entry_px(X, mode="t", at=901, x=0.0, N=905, fb="mkt", xunit="vol"):
    """하는 날 사는 값과 봉 번호. → (k, 값) 또는 None(못 삼).
    mode t: 시각 at의 시장가. lim: 9:01에 9:01 값 × (1 − x) 지정가, N까지 안 되면 fb(mkt: N에 시장가, skip: 안 삼).
    open: 시가 + x(%) 지정가. dip: 9:01 뒤 처음 내린 봉의 종가. vwap: 평균가 지정가."""
    k0, p0 = _p901(X)
    B = X.bars
    if mode == "t":
        k = X.k_at(at)
        return k, X.mbuy(k)
    kN = X.k_at(N + 1)
    if mode in ("lim", "open", "vwap"):
        if mode == "lim":
            dx = x * (X.vol5 if xunit == "vol" else 1.0)
            L = p0 * (1 - dx / 100)
            L = math.floor(L / X.tk) * X.tk
        elif mode == "open":
            L = X.o * (1 + x / 100)
            L = math.floor(L / X.tk) * X.tk
        for k in range(k0 + 1, kN + 1):
            if mode == "vwap":
                L = math.floor(X.vwap[k - 1] / X.tk) * X.tk
            if B[k][3] <= L - X.tk:      # 저가가 지정가보다 한 칸 아래까지 내려와야 체결(보수적), 값은 지정가
                return k, L
        if fb == "mkt":
            return kN, X.mbuy(kN)
        return None
    if mode == "dip":
        for k in range(k0 + 1, kN + 1):
            if B[k][4] < B[k - 1][4]:
                return k, X.mbuy(k)
        if fb == "mkt":
            return kN, X.mbuy(kN)
        return None
    raise ValueError(mode)


def p_entry(X, frac=1.0, vt=True, **kw):
    if not X.go:
        return []
    r = entry_px(X, **kw)
    if r is None:
        return []
    return [(_w(X, frac, vt), r[1], X.c, "E")]


def p_split(X, frac=1.0, vt=True, share=0.5, **kw):
    """절반은 9:01 시장가, 나머지는 entry_px(kw)로."""
    if not X.go:
        return []
    w = _w(X, frac, vt)
    k0, p0 = _p901(X)
    out = [(w * share, p0, X.c, "E1")]
    r = entry_px(X, **kw)
    if r is not None:
        out.append((w * (1 - share), r[1], X.c, "E2"))
    return out


# ---------------------------------------------------------------- A 더 사기
def p_add(X, frac=1.0, vt=True, how="brk", T=930, cap=1.0, add=1.0, until=1400, dip=0.3, ent=None):
    """하는 날 9:01에 w0(출렁임 비율)로 사고, 조건이 오면 cap까지(최대 add만큼) 더 산다. 모두 종가에 판다."""
    if not X.go:
        return []
    w0 = _w(X, frac, vt)
    if ent:
        r = entry_px(X, **ent)
        if r is None:
            return []
        k0, p0 = r
    else:
        k0, p0 = _p901(X)
    out = [(w0, p0, X.c, "A0")]
    room = min(add, cap - w0)
    if room <= 1e-6:
        return out
    B = X.bars
    kT = X.k_at(T + 1)
    kU = X.k_at(until + 1)
    if how == "brk":          # 9:00 ~ T의 고가를 T 뒤에 넘으면
        hi = max(b[2] for b in B[:kT + 1])
        for k in range(kT + 1, kU + 1):
            if B[k][4] > hi:
                out.append((room, X.mbuy(k), X.c, "A+"))
                break
    elif how == "conf":       # 시각 T에 9:01 값과 평균가 위면
        if B[kT][4] > p0 and B[kT][4] > X.vwap[kT]:
            out.append((room, X.mbuy(kT), X.c, "A+"))
    elif how == "conf_up":    # 시각 T에 9:01 값보다 dip × 하루 폭 넘게 위면
        if B[kT][4] >= p0 * (1 + dip * X.vol5 / 100) and B[kT][4] > X.vwap[kT]:
            out.append((room, X.mbuy(kT), X.c, "A+"))
    elif how == "dip":        # 9:01 값보다 dip × 하루 폭 내려가면(물타기)
        L = math.floor(p0 * (1 - dip * X.vol5 / 100) / X.tk) * X.tk
        for k in range(k0 + 1, kU + 1):
            if B[k][3] <= L - X.tk:
                out.append((room, L, X.c, "A+"))
                break
    elif how == "vwap_bounce":  # T 뒤 평균가까지 내려왔다가 평균가 위로 다시 마감하면
        touched = False
        for k in range(kT + 1, kU + 1):
            if B[k][3] <= X.vwap[k]:
                touched = True
            elif touched and B[k][4] > X.vwap[k] and B[k][4] > B[k - 1][4]:
                out.append((room, X.mbuy(k), X.c, "A+"))
                break
    return out


# ---------------------------------------------------------------- X 파는 때
def p_exit(X, frac=1.0, vt=True, how="vwap", start=930, y=1.0, reent=2, last=1440, k=0.5, T=1430, ent=None):
    """하는 날 9:01에 사서, how의 조건에 판다(남은 것은 종가).
    vwap: start 뒤 1분봉 종가가 평균가 × (1 − y%) 아래면 팔고, 평균가 위로 오면 다시 산다(reent번, last 뒤는 안 삼).
    trail: 산 뒤 고점에서 k × 하루 폭 밀리면 판다. stop: 산 값에서 k × 하루 폭 빠지면. weakT: 시각 T에 평균가 아래면."""
    if not X.go:
        return []
    w = _w(X, frac, vt)
    if ent:
        r = entry_px(X, **ent)
        if r is None:
            return []
        k0, p0 = r
    else:
        k0, p0 = _p901(X)
    B = X.bars
    out = []
    if how == "vwap":
        ks = X.k_at(start + 1)
        kl = X.k_at(last + 1)
        held, px, n = True, p0, 0
        for j in range(max(k0 + 1, ks), len(B)):
            c = B[j][4]
            if held and c < X.vwap[j] * (1 - y / 100):
                out.append((w, px, X.msell(j), "X"))
                held = False
            elif not held and n < reent and j <= kl and c > X.vwap[j]:
                px, held, n = X.mbuy(j), True, n + 1
        if held:
            out.append((w, px, X.c, "Xc"))
        return out
    if how == "trail":
        hi = p0
        for j in range(k0 + 1, len(B)):
            hi = max(hi, B[j][2])
            if B[j][4] <= hi * (1 - k * X.vol5 / 100):
                return [(w, p0, X.msell(j), "X")]
        return [(w, p0, X.c, "Xc")]
    if how == "stop":
        L = p0 * (1 - k * X.vol5 / 100)
        for j in range(k0 + 1, len(B)):
            if B[j][3] <= L:
                return [(w, p0, min(L, B[j][1]) - X.tk, "X")]
        return [(w, p0, X.c, "Xc")]
    if how == "weakT":
        kT = X.k_at(T + 1)
        if B[kT][4] < X.vwap[kT] * (1 - y / 100):
            return [(w, p0, X.msell(kT), "X")]
        return [(w, p0, X.c, "Xc")]
    raise ValueError(how)


# ---------------------------------------------------------------- R 쉬는 날 들어가기
def rsi_series(X, n=14):
    out = []
    g = l = None
    B = X.bars
    pc = X.pc
    for j, b in enumerate(B):
        ch = b[4] - (B[j - 1][4] if j else pc)
        up, dn = max(ch, 0), max(-ch, 0)
        if g is None:
            g, l = up, dn
        else:
            g = (g * (n - 1) + up) / n
            l = (l * (n - 1) + dn) / n
        out.append(100 if l == 0 else 100 - 100 / (1 + g / l))
    return out


def p_rest(X, frac=1.0, vt=True, how="mom", T=1000, k=0.3, pmin=0.0, gmin=-99.0, also_go=True, half=1.0, idx=None,
           until=1400, rsi=70, vm=2.5, stop=None):
    """쉬는 날(판정 미달) 장중 들어가기 + (also_go면) 하는 날은 기본(9:01 → 종가) 그대로.
    mom: 시각 T의 값이 시가보다 k × 하루 폭 넘게 위이고 평균가 위면 T에 사서 종가.
    near: 아까운 날(pup2 ≥ pmin 또는 간격 비 ≥ gmin)에 9:01 → 종가, 넣는 돈 half배.
    near_mom: 아까운 날 + mom 조건.
    orb: T까지의 고가를 T 뒤(until까지)에 넘으면 사서 종가.
    ride: RSI(14)가 rsi를 위로 넘고 그 1분 거래량이 직전 20분 평균의 vm배 이상이면(§4-18) 사서 종가."""
    out = []
    if X.go:
        if also_go:
            k0, p0 = _p901(X)
            out.append((_w(X, frac, vt), p0, X.c, "base"))
        return out
    if X.pup2 is None:
        return out
    near = (X.pup2 >= pmin) or (X.gz >= gmin)
    w = _w(X, frac, vt) * half
    B = X.bars
    if how in ("near", "near_mom") and not near:
        return out
    if how != "near" and how not in ("mom", "near_mom", "orb", "ride"):
        raise ValueError(how)
    if how == "near":
        k0, p0 = _p901(X)
        return out + [(w, p0, X.c, "R")]
    if how in ("mom", "near_mom"):
        if how == "mom" and X.pup2 < pmin:
            return out
        kT = X.k_at(T + 1)
        c = B[kT][4]
        if c >= X.o * (1 + k * X.vol5 / 100) and c > X.vwap[kT]:
            if idx is not None:
                I = idxmins(idx).get(X.d)
                if not I:
                    return out
                ic = [b for b in I if b[0] <= T]
                if not ic or ic[-1][4] <= I[0][1]:
                    return out
            p = X.mbuy(kT)
            sell = X.c
            if stop is not None:
                L = p * (1 - stop * X.vol5 / 100)
                for j in range(kT + 1, len(B)):
                    if B[j][3] <= L:
                        sell = min(L, B[j][1]) - X.tk
                        break
            return out + [(w, p, sell, "R")]
        return out
    if how == "orb":
        if X.pup2 < pmin:
            return out
        kT = X.k_at(T + 1)
        kU = X.k_at(until + 1)
        hi = max(b[2] for b in B[:kT + 1])
        for j in range(kT + 1, kU + 1):
            if B[j][4] > hi and B[j][4] > X.vwap[j]:
                return out + [(w, X.mbuy(j), X.c, "R")]
        return out
    if how == "ride":
        if X.pup2 < pmin:
            return out
        R = rsi_series(X)
        kU = X.k_at(until + 1)
        for j in range(21, kU + 1):
            if R[j] >= rsi > R[j - 1]:
                av = sum(b[5] for b in B[j - 20:j]) / 20
                if av > 0 and B[j][5] >= vm * av:
                    return out + [(w, X.mbuy(j), X.c, "R")]
        return out
    return out


def p_twap(X, frac=1.0, vt=True, ts=(903, 904, 905, 906, 907, 908), go_only=True):
    """하는 날 넣을 돈을 ts의 시각마다 똑같이 나눠 시장가로 산다(나눠 사기)."""
    if go_only and not X.go:
        return []
    w = _w(X, frac, vt) / len(ts)
    return [(w, X.mbuy(X.k_at(t)), X.c, "T") for t in ts]


def p_wait_if_up(X, frac=1.0, vt=True, f=0.05, at=906, ts=None):
    """9:00봉이 시가보다 f × 하루 폭 넘게 올랐으면 기다렸다(at 또는 ts 나눠 사기) 사고, 아니면 9:01에 산다."""
    if not X.go:
        return []
    k0 = X.k_at(901)
    up = (X.bars[k0][4] / X.o - 1) * 100 / X.vol5
    if up >= f:
        if ts:
            return p_twap(X, frac, vt, ts)
        return [(_w(X, frac, vt), X.mbuy(X.k_at(at)), X.c, "W")]
    return [(_w(X, frac, vt), X.mbuy(k0), X.c, "W0")]


def p_late(X, frac=1.0, vt=True, a=1300, b=1500, k=0.1, add=0.0, ent=None):
    """하는 날 9:01(또는 ent)에 사서, b 시각에 a → b가 k × 하루 폭 넘게 올랐으면 b에 시장가로 판다(아니면 종가).
    add > 0이면 a → b가 −k × 하루 폭보다 더 내렸을 때 b에 add만큼(1까지) 더 사서 종가에 판다."""
    if not X.go:
        return []
    w = _w(X, frac, vt)
    if ent:
        r = entry_px(X, **ent)
        if r is None:
            return []
        k0, p0 = r
    else:
        k0, p0 = _p901(X)
    ka, kb = X.k_at(a + 1), X.k_at(b + 1)
    m = (X.bars[kb][4] / X.bars[ka][4] - 1) * 100 / X.vol5
    if m > k:
        return [(w, p0, X.msell(kb), "L")]
    out = [(w, p0, X.c, "Lc")]
    if add > 0 and m < -k:
        out.append((min(add, 1 - w), X.mbuy(kb), X.c, "L+"))
    return out


def p_gapdown(X, frac=1.0, vt=True, gz=-0.3, at=905, need_reclaim=False, until=1030, pmin=0.0):
    """쉬는 날, 자기 간격이 gz × 하루 폭보다 더 내려 시작하면(갭 하락) at에 사서 종가(되돌림 기대). 하는 날은 기본 그대로.
    need_reclaim이면 at 뒤 until까지 1분봉 종가가 평균가 위로 올라올 때 산다."""
    out = []
    if X.go:
        k0, p0 = _p901(X)
        return [(_w(X, frac, vt), p0, X.c, "base")]
    if X.pup2 is None or X.pup2 < pmin:
        return out
    g = (X.o / X.pc - 1) * 100 / X.vol5
    if g > gz:
        return out
    w = _w(X, frac, vt)
    if not need_reclaim:
        return [(w, X.mbuy(X.k_at(at)), X.c, "R")]
    for j in range(X.k_at(at), X.k_at(until + 1) + 1):
        if X.bars[j][4] > X.vwap[j]:
            return [(w, X.mbuy(j), X.c, "R")]
    return out


def p_twap_x(X, frac=1.0, vt=True, ts=(903, 904, 905, 906, 907, 908), T=930, cond="below_both", y=0.0):
    """나눠 사기 9:03 ~ 9:08 뒤, 시각 T에 약하면(cond) 모두 시장가로 판다. 아니면 종가.
    below_both: 산 평균값과 평균가(VWAP) 둘 다 아래. below_open: 시가 × (1 − y × 폭) 아래."""
    legs = p_twap(X, frac, vt, ts)
    if not legs:
        return []
    kT = X.k_at(T + 1)
    c = X.bars[kT][4]
    avg = sum(l[1] for l in legs) / len(legs)
    weak = (c < avg and c < X.vwap[kT]) if cond == "below_both" else (c < X.o * (1 - y * X.vol5 / 100))
    if weak:
        s = X.msell(kT)
        return [(w, b, s, "TX") for w, b, s0, _ in legs]
    return legs


def p_confirm_buy(X, frac=1.0, vt=True, T=930, y=0.0):
    """하는 날이라도 시각 T에 값이 시가 × (1 + y × 폭) 위일 때만 T에 산다(아니면 쉰다)."""
    if not X.go:
        return []
    kT = X.k_at(T + 1)
    if X.bars[kT][4] >= X.o * (1 + y * X.vol5 / 100):
        return [(_w(X, frac, vt), X.mbuy(kT), X.c, "C")]
    return []
