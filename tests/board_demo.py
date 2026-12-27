"""상황판 연습 자료(지어낸 값). 진짜 가상 장부(live/book.py)와 모의 주문기의 Mirror를 시험용 가짜 서버(tests/test_mock.py의 Fake)로 굴려,
상황판(web/board)이 읽는 기록 파일을 진짜와 같은 꼴로 만든다. 키움에 붙지 않는다. 화면을 미리 보거나 시험할 때만 쓴다.

  python3 -m tests.board_demo <빈 폴더> [--upto 104200]     # 그 시각까지의 하루를 만든다(끝난 날을 보려면 --upto 154000)
  python3 -m web.board.server --dir <폴더> --at <찍힌 시각>  # 만든 자료를 그 시각으로 보고 띄운다(끝에 알려 주는 명령 그대로)
"""
import argparse
import datetime
import json
import os
import random
import sys

from live import book as BK
from live import mock as MK
from tests import test_mock as T

G, P = "233740", "229200"
KST = datetime.timezone(datetime.timedelta(hours=9))
PAST, DAY = "20261224", "20261228"


def S(hms):
    return int(hms[:2]) * 3600 + int(hms[2:4]) * 60 + int(hms[4:6])


def hms(s):
    s = int(s)
    return "%02d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def epoch(day, s):
    return datetime.datetime(int(day[:4]), int(day[4:6]), int(day[6:]), tzinfo=KST).timestamp() + s


class Files:
    """그림자 매매가 남기는 파일 흉내: 판단 기록(shadow_<날>_live.jsonl)과 받은 원본(live_record_<날>.jsonl)."""

    def __init__(self, out, day):
        self.out, self.day, self.seq, self.ticks = out, day, 0, 0
        self.log = open(os.path.join(out, "shadow_%s_live.jsonl" % day), "w", encoding="utf-8")
        self.raw = open(os.path.join(out, "live_record_%s.jsonl" % day), "w", encoding="utf-8")

    def w(self, t, kind, **kw):
        self.seq += 1
        self.log.write(json.dumps(dict({"seq": self.seq, "t": hms(t) if t is not None else None, "kind": kind}, **kw), ensure_ascii=False) + "\n")

    def tick(self, code, t, p, prev, lo_hi_open):
        self.ticks += 1
        o, lo, hi = lo_hi_open
        v = {"20": hms(t).replace(":", ""), "10": "%+d" % p, "11": "%+d" % (p - prev), "12": "%+.2f" % ((p / prev - 1) * 100), "16": "%+d" % o, "17": "%+d" % hi, "18": "%+d" % lo}
        self.raw.write(json.dumps({"trnm": "REAL", "data": [{"values": v, "type": "0B", "name": "주식체결", "item": code}]}, ensure_ascii=False) + "\n")

    def index(self, item, t, p, prev):
        v = {"20": hms(t).replace(":", ""), "10": "%+.2f" % p, "11": "%+.2f" % (p - prev), "12": "%+.2f" % ((p / prev - 1) * 100)}
        self.raw.write(json.dumps({"trnm": "REAL", "data": [{"values": v, "type": "0J", "name": "업종지수", "item": item}]}, ensure_ascii=False) + "\n")

    def close(self):
        self.log.close()
        self.raw.close()


def _retime(out, day, done, t):
    """모의 주문기의 기록은 쓰는 순간의 진짜 시각으로 찍힌다 → 새로 붙은 줄만 지어낸 하루의 시각으로 고친다."""
    path = os.path.join(out, "mock_%s.jsonl" % day)
    if not os.path.exists(path):
        return done
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    if len(lines) == done:
        return done
    stamp = "%s-%s-%sT%s.000" % (day[:4], day[4:6], day[6:], hms(t))
    for i in range(done, len(lines)):
        r = json.loads(lines[i])
        r["t"] = stamp
        lines[i] = json.dumps(r, ensure_ascii=False)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return len(lines)


def run_day(out, day, upto, go, start, prev, seed, drift, worse=0):
    """하루를 upto(초)까지 굴린다. start: 두 종목의 시가, prev: 전날 종가, worse: 모의 매수가 장부보다 몇 칸 비싸게 체결되나."""
    rnd, fake, files = random.Random(seed), T.Fake(), Files(out, day)
    fake.hold = dict(getattr(run_day, "hold", {}))                      # 모의 계좌에 든 것은 날을 넘어 이어진다(이 연습에서는 늘 비어 있다)
    book = BK.Book(os.path.join(out, "book_live.json"), day, 10_000_000, prev_close=lambda c: prev[c], weight=lambda c: 0.82,
                   night={"kq5": 2.0, "kq_prev": 748.10, "vix": 16.2}, note=lambda kind, now, **kw: files.w(now, kind, **kw))
    mirror = MK.Mirror(fake, day, out=out, accounts=("gen", "pen"), notify=lambda *a, **k: None)
    mirror.sync(S("084000"))
    done = _retime(out, day, 0, S("084000"))
    files.w(None, "start", day=day, targets=[[G, 1.0], [P, 0.7]])
    files.w(S("085728"), "market_event", type="connected", values={"try": 1, "at": "08:57:28"})
    px, rng = dict(start), {c: [start[c], start[c], start[c]] for c in start}   # 종목 → [시가, 저가, 고가]
    kq, ks, c_t = 751.20, 5231.40, S("153000")
    t = S("090005")
    for c in (G, P):
        files.tick(c, t, px[c], prev[c], rng[c])
        files.w(t, "open", code=c, price=float(px[c]), qty=31000)
        fake.ask[c], fake.cur[c] = px[c] + 5, px[c]
        book.on_tick(c, t, px[c], px[c] + 5, px[c])
    t = S("090030")
    for item, name, v, base in (("001", "ks", ks, 5210.30), ("101", "kq", kq, 748.10)):
        files.index(item, t, v, base)
        files.w(t, "index_open", name=name, open=v, now=v, source="0J")
        book.on_index(name, t, v)
    t = S("090036")
    pup2, gz = (0.612, 0.71) if go else (0.541, 0.31)
    reason = "오를 가능성 %.3f ≥ 0.58" % pup2 if go else "오를 가능성 %.3f < 0.58, 간격 %.2f < 0.50" % (pup2, gz)
    files.w(t, "decision", day=day, go=go, pup2=pup2, gz=gz, a=0.58, g=0.5, source="fast", reason=reason, latency_s=6.2, took_ms=212.0)
    book.on_decision(go, reason, t, S("090005"))
    last, closed = t, False
    for t in range(S("090037"), min(upto, S("154000")) + 1, 7):
        last = t
        if t <= c_t - 600:                                             # 15:20부터는 종가 단일가 접수 시간: 값이 멈춘다
            for c, step in ((G, 5), (P, 5)):
                px[c] = max(step, px[c] + step * rnd.choice((-1, 0, 0, 1)) + (step * (1 if drift > 0 else -1) if rnd.random() < abs(drift) else 0))
                rng[c][1], rng[c][2] = min(rng[c][1], px[c]), max(rng[c][2], px[c])
                files.tick(c, t, px[c], prev[c], rng[c])
                fake.ask[c], fake.cur[c] = px[c] + 5, px[c]
                book.on_tick(c, t, px[c], px[c] + 5, px[c])
            if t % 4 == 0:
                kq, ks = round(kq + rnd.uniform(-0.12, 0.125), 2), round(ks + rnd.uniform(-0.6, 0.62), 2)
                files.index("101", t, kq, 748.10)
                files.index("001", t, ks, 5210.30)
                book.on_index("kq", t, kq)
                book.on_index("ks", t, ks)
        book.on_clock(t)
        if t >= c_t + 10 and not closed:                               # 종가 단일가
            closed = True
            for c in (G, P):
                files.tick(c, c_t + 10, px[c], prev[c], rng[c])
                book.on_close(c, c_t + 10, px[c])
        mirror.step(mirror.read_book(), t)
        for no, o in list(fake.orders.items()):
            if o["live"] and (o["side"] == "buy" or closed):          # 매수는 바로, 종가 매도는 종가 단일가에 체결된다고 본다
                fake.fill(no, px=(fake.ask[o["code"]] + 5 * worse if o["code"] == G else fake.ask[o["code"]]) if o["side"] == "buy" else px[o["code"]])
        mirror.poll(t, force=True)
        done = _retime(out, day, done, t)
    if upto >= S("154000"):
        mirror.finish(S("154000"))
        done = _retime(out, day, done, S("154000"))
        book.finish()
        files.w(None, "end", day=day, ticks=files.ticks, last=hms(c_t + 10))
    files.close()
    run_day.hold = dict(fake.hold)
    return {"px": px, "ticks": files.ticks, "last": last}


def build(out, upto="104200", day=DAY):
    """out 폴더에 연습 자료를 만든다 → 그 자료가 '지금'으로 삼는 시각(초, epoch). 지난 장날 하루(다 끝남)와 오늘(upto까지)을 만든다."""
    os.makedirs(out, exist_ok=True)
    run_day.hold = {}
    a = run_day(out, PAST, S("154000"), True, {G: 4455, P: 11790}, {G: 4390, P: 11755}, seed=3, drift=-0.004)   # 지난 장날: 사서 조금 잃고 끝난 날
    start = {c: int(round(a["px"][c] * 1.008 / 5)) * 5 for c in a["px"]}                                       # 오늘: 0.8% 올라 시작
    b = run_day(out, day, S(upto), True, start, a["px"], seed=7, drift=0.004, worse=1)
    now = epoch(day, S(upto))
    with open(os.path.join(out, "heartbeat.json"), "w", encoding="utf-8") as f:
        json.dump({"day": day, "pid": 4242, "ts": round(now - 2.0, 1), "at": hms(S(upto) - 2), "conn": "connected", "ticks": b["ticks"],
                   "last_tick": {G: hms(b["last"]), P: hms(b["last"])}, "decider_ok": True, "decided": True, "go": True, "halted": False, "halt_reason": None, "conn_problems": 0}, f, ensure_ascii=False)
    with open(os.path.join(out, "notify.jsonl"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"ts": epoch(day, S("083502")), "at": "%s-%s-%s 08:35:02" % (day[:4], day[4:6], day[6:]), "level": "info", "title": "그림자 매매", "msg": "띄움(연습 자료)", "key": "start",
                            "source": "run_shadow", "sent": [], "failed": []}, ensure_ascii=False) + "\n")
    return now


def main(argv=None):
    ap = argparse.ArgumentParser(description="상황판 연습 자료(지어낸 값)")
    ap.add_argument("out")
    ap.add_argument("--upto", default="104200", help="이 시각까지의 하루(HHMMSS)")
    a = ap.parse_args(argv)
    if os.path.isdir(a.out) and os.listdir(a.out):
        print("빈 폴더를 준다(진짜 기록 폴더에 섞이지 않게): %s" % a.out, file=sys.stderr)
        return 2
    now = build(a.out, a.upto)
    print("만듦: %s\n보기: python3 -m web.board.server --dir %s --at %d" % (a.out, a.out, now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
