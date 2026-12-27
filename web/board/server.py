"""상황판 서버(§4-68): 기록 파일을 읽어 휴대전화 · PC 브라우저에 '지금 상황'을 보여 준다.
읽기만 한다 — 주문을 내지 않고, 키를 읽지 않고, 밖으로 아무것도 보내지 않는다(들어온 요청에 답만 한다).

  python3 -m web.board.server                        # 이 기기에서만 보인다: http://127.0.0.1:8787
  python3 -m web.board.server --bind 100.x.y.z       # 그 주소로 연다(내 기기끼리의 사설망 주소). 열쇠가 붙은 주소를 한 번 알려 준다
  python3 -m web.board.server --link                 # 주소 뒤에 붙일 열쇠만 알려 주고 끝낸다(앞에 사설망 도구를 둘 때)
  python3 -m web.board.server --snapshot 파일.html    # 지금 모습을 파일 하나로(서버 없이 열어 본다)

공개 인터넷에는 열지 않는다:
  · 모든 주소(0.0.0.0 · ::)와 공인 주소로는 뜨지 않는다.
  · 이 기기 밖에서 온 요청은 열쇠(임의의 긴 글자)가 있어야 보인다: 이 기기 밖의 주소로 열었을 때와, 이 기기 안으로 열었더라도 앞의 다른 서버(사설망 도구 등)가
    넘겨준 요청일 때. 열쇠는 ~/.config/hero_buysell/board_token(권한 600)에 두고, 저장소에 넣지 않는다. 키움 키와는 아무 상관이 없다(화면을 보는 열쇠일 뿐이다).
  · 받는 요청은 GET · HEAD뿐이고, 내주는 것은 화면 하나와 자료 두 가지(/api/state · /api/px)뿐이다. 파일을 그대로 내주는 길은 없다.
  · 요청의 Host가 아는 이름이 아니면 답하지 않는다(다른 사이트가 브라우저를 시켜 이 기기의 상황판을 읽어 가는 것을 막는다).
맥 기본 파이썬 3.9에서도 돈다.
"""
import argparse
import gzip
import hmac
import http.server
import ipaddress
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.parse

from web.board import state as ST

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(os.path.expanduser("~"), ".config", "hero_buysell", "board_token")
CGNAT = ipaddress.ip_network("100.64.0.0/10")                         # 사설 가상망(Tailscale 등)이 쓰는 주소대
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
           "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'"}
COOKIE = "hbk"
FORWARDED = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-Ip", "Forwarded", "Via", "Tailscale-User-Login", "Tailscale-Funnel-Request")   # 앞의 다른 서버가 넘겨준 요청에 붙는 머리말


class Refuse(Exception):
    """띄우지 않는 까닭."""


def check_bind(addr):
    """여는 주소를 본다 → 이 기기 안쪽(루프백)인가. 공개 인터넷으로 열리는 주소면 Refuse."""
    if addr == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        raise Refuse("--bind 에는 주소(숫자)를 준다: %r" % addr)
    if ip.is_unspecified:
        raise Refuse("모든 주소(%s)로는 열지 않는다 — 공개 인터넷에 그대로 드러난다. 내 기기끼리의 사설망 주소 하나를 골라 준다" % addr)
    if ip.is_loopback:
        return True
    if not (ip.is_private or (ip.version == 4 and ip in CGNAT)):
        raise Refuse("공인 주소(%s)로는 열지 않는다 — 이 기기 안(127.0.0.1)이나 사설망 주소로만 연다" % addr)
    return False


def token(path=TOKEN_FILE, make=True):
    """열쇠를 읽는다. 없으면 만들어 권한 600으로 둔다."""
    try:
        with open(path, encoding="ascii") as f:
            t = f.read().strip()
        if len(t) >= 24:
            return t
    except (OSError, ValueError):
        pass
    if not make:
        return None
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    t = secrets.token_urlsafe(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(t + "\n")
    os.chmod(path, 0o600)
    return t


def page(boot):
    """화면 하나(HTML). boot: 화면에 미리 넣어 줄 값(실시간이면 {"live": True}, 찍어 둔 화면이면 상태와 값)."""
    with open(os.path.join(HERE, "page.html"), encoding="utf-8") as f:
        head, body = f.read().split("<!--BODY-->", 1)
    data = json.dumps(boot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            '<meta name="robots" content="noindex">' + head + "</head><body>\n<script>window.BOARD_BOOT = " + data + ";</script>" + body + "</body></html>\n")


def fragment(boot):
    """화면의 알맹이만(<html> · <head> · <body> 껍데기 없이). 비공개 그림으로 올릴 때 쓴다."""
    with open(os.path.join(HERE, "page.html"), encoding="utf-8") as f:
        head, body = f.read().split("<!--BODY-->", 1)
    data = json.dumps(boot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return head + "\n<script>window.BOARD_BOOT = " + data + ";</script>" + body


class Hub:
    """상황판 하나를 1초마다 새로 읽어 두고, 요청이 오면 그 모습을 내준다."""

    def __init__(self, board, every=1.0):
        self.board, self.every, self.lock, self.error, self._stop = board, every, threading.Lock(), None, threading.Event()

    def refresh(self):
        with self.lock:
            try:
                self.board.tick()
                self.error = None
            except Exception as e:                                    # 읽다 난 오류로 서버가 죽지 않게: 화면에 알리고 다음에 다시 읽는다
                self.error = "%s: %s" % (type(e).__name__, str(e)[:120])

    def loop(self):
        while not self._stop.is_set():
            self.refresh()
            self._stop.wait(self.every)

    def start(self):
        self.refresh()
        threading.Thread(target=self.loop, daemon=True).start()
        return self

    def stop(self):
        self._stop.set()

    def state(self):
        with self.lock:
            s = self.board.state()
        if self.error:
            s["warn"] = ["상황판이 기록을 읽다 오류가 남(%s) — 보이는 값이 옛것일 수 있다" % self.error] + s["warn"]
        return s

    def px(self):
        with self.lock:
            return self.board.px()


def make_handler(hub, key=None, hosts=(), local=True):
    """key: 화면을 보는 열쇠(없으면 이 기기 밖에서 온 요청은 모두 거절한다), local: 이 기기 안쪽 주소로만 열었는가."""
    allowed = {"127.0.0.1", "localhost", "[::1]"} | {h.lower() for h in hosts}

    class Handler(http.server.BaseHTTPRequestHandler):
        server_version, sys_version, protocol_version = "board", "", "HTTP/1.1"

        def log_message(self, fmt, *args):                            # 요청마다 적지 않는다(2.5초마다 온다). 주소에 열쇠가 붙어 있을 수도 있다
            pass

        def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
            if isinstance(body, str):
                body = body.encode("utf-8")
            head = dict(HEADERS, **(extra or {}))
            if len(body) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
                body, head["Content-Encoding"] = gzip.compress(body, 5), "gzip"
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in head.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _host_ok(self):
            h = (self.headers.get("Host") or "").lower()
            h = h[:h.rfind(":")] if h.count(":") == 1 or (h.startswith("[") and "]:" in h) else h
            return h in allowed or h.endswith(".ts.net")

        def _cookie(self):
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    return v
            return ""

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            if not self._host_ok():
                return self._send(421, "모르는 이름으로 온 요청")
            if u.path == "/healthz":                                   # 살아 있는지만(자료 없음)
                return self._send(200, "ok")
            if not local or any(self.headers.get(h) for h in FORWARDED):   # 이 기기 밖에서 온 요청: 열쇠가 있어야 한다
                if not key:
                    return self._send(403, "이 기기 밖에서는 열쇠가 있어야 보인다.")
                q = urllib.parse.parse_qs(u.query).get("k", [""])[0]
                if q and hmac.compare_digest(q.encode(), key.encode()):   # 열쇠가 붙은 주소로 처음 왔다: 쿠키에 담고 열쇠 없는 주소로 돌려보낸다
                    return self._send(303, "", extra={"Location": "./",   # 늘 제자리의 첫 화면으로(주소에 적힌 곳으로 보내지 않는다 → 다른 사이트로 새지 않는다)
                                                      "Set-Cookie": "%s=%s; Path=/; Max-Age=2592000; HttpOnly; SameSite=Strict" % (COOKIE, key)})
                if not hmac.compare_digest(self._cookie().encode(), key.encode()):
                    return self._send(403, "열쇠가 붙은 주소로 한 번 열어야 보인다(python3 -m web.board.server --link 가 알려 준다).")
            if u.path in ("/", "/index.html"):
                return self._send(200, page({"live": True, "every": 2500}), "text/html; charset=utf-8")
            if u.path == "/api/state":
                return self._send(200, json.dumps(hub.state(), ensure_ascii=False, separators=(",", ":")), "application/json; charset=utf-8")
            if u.path == "/api/px":
                return self._send(200, json.dumps(hub.px(), ensure_ascii=False, separators=(",", ":")), "application/json; charset=utf-8")
            return self._send(404, "없는 주소")

        do_HEAD = do_GET

        def _no(self):
            self.close_connection = True                              # 딸려 온 본문은 읽지 않고 연결을 닫는다
            self._send(405, "읽기만 된다", extra={"Allow": "GET, HEAD", "Connection": "close"})

        do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _no

    return Handler


class Server(http.server.ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, True


def serve(hub, bind="127.0.0.1", port=8787, key=None, hosts=(), local=True):
    cls = type("Server6", (Server,), {"address_family": socket.AF_INET6}) if ":" in bind else Server
    return cls((bind, port), make_handler(hub, key, tuple(hosts) + (bind, "[%s]" % bind), local))


def main(argv=None):
    ap = argparse.ArgumentParser(description="모의투자 상황판(읽기만 한다)")
    ap.add_argument("--dir", default=ST.OUT, help="기록 폴더(기본 collect/data/shadow)")
    ap.add_argument("--bind", default="127.0.0.1", help="여는 주소(기본: 이 기기 안에서만)")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--host", action="append", default=[], help="받아 줄 이름을 더한다(앞에 다른 서버를 둘 때)")
    ap.add_argument("--snapshot", metavar="파일", help="지금 모습을 파일 하나로 적고 끝낸다")
    ap.add_argument("--fragment", action="store_true", help="--snapshot 을 껍데기 없는 알맹이로(비공개 그림용)")
    ap.add_argument("--label", default="찍어 둔 화면", help="--snapshot 화면 위에 적을 말")
    ap.add_argument("--at", type=float, metavar="초", help="기록을 이 시각(epoch 초)의 것으로 본다. 연습 자료(tests/board_demo.py)를 볼 때만 쓴다")
    ap.add_argument("--link", action="store_true", help="주소 뒤에 붙일 열쇠를 알려 주고 끝낸다")
    ap.add_argument("--token-file", default=TOKEN_FILE, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.link:
        print("주소 뒤에 이것을 붙여 휴대전화에서 한 번 연다(그 뒤로는 없어도 열린다). 남에게 주지 않는다:\n/?k=%s" % token(a.token_file))
        return 0
    board = ST.Board(out=a.dir, **({"clock": lambda: a.at, "ps": lambda: {"shadow": True, "mock": True}} if a.at else {}))
    if a.snapshot:
        board.tick(budget=30)
        boot = {"live": False, "state": board.state(), "px": board.px(), "label": a.label}
        with open(a.snapshot, "w", encoding="utf-8") as f:
            f.write(fragment(boot) if a.fragment else page(boot))
        print("찍어 둠: %s" % a.snapshot)
        return 0
    try:
        local = check_bind(a.bind)
    except Refuse as e:
        print("띄우지 않음: %s" % e, file=sys.stderr)
        return 2
    key = token(a.token_file)
    hub = Hub(board).start()
    try:
        srv = serve(hub, a.bind, a.port, key, a.host, local)
    except OSError as e:
        print("띄우지 못함(%s:%d): %s" % (a.bind, a.port, e), file=sys.stderr)
        return 1
    print("상황판: http://%s:%d/%s" % ("[%s]" % a.bind if ":" in a.bind else a.bind, a.port, "" if local else "?k=" + key), flush=True)
    if local:
        print("  이 기기에서만 보인다. 휴대전화로 보는 법은 cloud/README.md '상황판'", flush=True)
    else:
        print("  위 주소를 휴대전화에서 한 번 열면 그 뒤로는 열쇠 없이 열린다. 이 주소를 남에게 주지 않는다(열쇠 파일: %s)" % a.token_file, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        hub.stop()
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
