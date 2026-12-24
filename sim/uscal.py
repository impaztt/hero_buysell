"""미국 자료의 날짜를 S&P500 거래일에 맞춘다(2026-12-21 검증에서 발견, §4-49).

네이버의 VIX 일봉에는 미국 휴장일 날짜의 줄이 있고(2022-07 뒤 32줄), 그 가운데 두 줄(2022-05-30 · 06-20)은
그다음 거래일(05-31 · 06-21)의 값이 하루 앞 날짜로 붙어 있었다(그 거래일 줄은 비어 있음). 그대로 쓰면 한국 05-31 아침에
미국 05-31 장의 VIX를 미리 보는 셈이 된다. 그래서 거래일이 아닌 날의 줄은
  · 다음 거래일 줄이 비어 있으면 그 날짜로 옮기고(하루 앞당겨 붙은 값),
  · 아니면 버린다(휴장일 값은 쓰지 않는다).
"""
import bisect


def align(S, ref_dates):
    """S: {날짜: 값}, ref_dates: 거래일 목록(정렬). 거래일에만 값이 있는 새 사전을 돌려준다."""
    ref = sorted(ref_dates)
    rs = set(ref)
    out = {d: v for d, v in S.items() if d in rs}
    for d in sorted(S):
        if d in rs:
            continue
        j = bisect.bisect_right(ref, d)
        if j < len(ref) and ref[j] not in S and ref[j] not in out:
            out[ref[j]] = S[d]
    return out
