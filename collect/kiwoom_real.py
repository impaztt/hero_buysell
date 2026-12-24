"""키움 조회는 실전 서버로만 간다는 것을 시작할 때 한 번 확인한다(팀 8 launch F2, docs/handoff.md §4-61).

`kiwoomcli setup`으로 모의투자 키를 등록하면 '현재 프로필'이 모의로 바뀐다. 이 저장소의 수집기와 그림자 매매는
프로필을 고르지 않고 붙으므로, 그 뒤로는 말없이 모의 서버의 시세를 받게 된다(받은 파일에 표시도 남지 않는다).
그래서 붙기 전에 고른 서버를 보고, 실전이 아니면 붙지 않고 끝낸다.

되돌리기: 사용자가 자기 터미널에서  kiwoomcli auth switch <실전 별칭>  (확인은 kiwoomcli doctor)
일부러 모의 서버에 붙을 때만: KIWOOM_ALLOW_DEMO=1

키 값은 읽지 않는다(SDK의 describe_selection은 어느 등록을 쓸지만 알려 준다).
"""
import os
import sys

HOW = "터미널에서 kiwoomcli auth switch <실전 별칭> 으로 되돌린다(확인: kiwoomcli doctor). 일부러 모의에 붙을 때만 KIWOOM_ALLOW_DEMO=1"


def refusal(mode, allow=None):
    """고른 서버가 실전이 아니면 거절하는 글, 괜찮으면 None. mode = 'real' | 'demo' | …"""
    if allow is None:
        allow = os.environ.get("KIWOOM_ALLOW_DEMO") == "1"
    if mode == "real" or allow:
        return None
    return "키움 등록이 실전 서버가 아님(지금 고른 것: %s) — 붙지 않는다. %s" % ("모의" if mode == "demo" else mode, HOW)


def need_real(describe=None):
    """수집기가 get_client() 앞에서 부른다. 실전이 아니면 끝낸다(끝난 값 3). 등록 자체가 없을 때는 그대로 둔다(get_client가 알린다)."""
    try:
        if describe is None:
            from kiwoom import describe_selection as describe
        mode = describe().mode
    except Exception:                                                     # SDK가 없거나 등록이 없음: 여기서는 가르지 않는다
        return None
    why = refusal(mode)
    if why:
        print("!! " + why, file=sys.stderr, flush=True)
        sys.exit(3)
    return mode
