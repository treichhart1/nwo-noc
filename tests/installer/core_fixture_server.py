"""Disposable TLS RouterOS/UISP protocol fixtures, not hardware certification."""
import json
import os
import socketserver
import ssl
import sys
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if os.environ.get("NOC_CORE_FIXTURE") != "synthetic-only":
    raise RuntimeError("Explicit synthetic fixture required")

MODE = sys.argv[1]
ROOT = Path("/fixtures")
sys.path.insert(0, str(Path.cwd()))  # Image WORKDIR /app, even with /fixtures/server.py entry.
STARTED = time.monotonic()
from app.integrations.mikrotik_native import READS
from app.integrations.mikrotik_advanced import ADVANCED_READS, GROUPS


def emit(command, accepted):
    print(json.dumps({"protocol": MODE, "command": command, "accepted": accepted, "synthetic": True,
                      "fixture_elapsed_seconds": round(time.monotonic()-STARTED, 6)}), flush=True)


def word(raw):
    n = len(raw)
    if n < 128: return bytes([n]) + raw
    if n < 16384: return (n | 0x8000).to_bytes(2, "big") + raw
    raise ValueError("Fixture word too large")


def send(sock, words):
    sock.sendall(b"".join(word(w.encode()) for w in words) + b"\0")


def receive(sock):
    def exact(n):
        out = b""
        while len(out) < n:
            value = sock.recv(n - len(out))
            if not value: raise EOFError()
            out += value
        return out
    result = []
    for _ in range(16):
        first = exact(1)[0]
        size = first if first < 128 else ((first & 63) << 8) | exact(1)[0] if first < 192 else -1
        if size == 0: return result
        if not 0 < size < 16384: raise ValueError("Invalid fixture request")
        result.append(exact(size).decode())
    raise ValueError("Fixture sentence budget")


class Router(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        login = receive(self.request)
        valid = login == ["/login", "=name=fixture-reader", "=password=synthetic-core-only-password"]
        emit("/login", valid)
        if not valid:
            send(self.request, ["!trap"]); return
        send(self.request, ["!done"])
        allowed = {tuple([p, "=.proplist=" + fields]) for p, fields in [*READS.values(), *[ADVANCED_READS[k] for k in GROUPS["router"]]]}
        while True:
            try: request = receive(self.request)
            except EOFError: return
            valid = tuple(request) in allowed
            emit(request[0] if request else "empty", valid)
            if not valid:
                send(self.request, ["!trap"]); return
            uptime = int(time.monotonic() - STARTED) + 86400
            rows = {
                "/system/resource/print": [{"version": "6.49.18" if MODE == "router6" else "7.20.2", "cpu-load": "82",
                                             "total-memory": "1000000", "free-memory": "400000", "uptime": str(uptime) + "s"}],
                "/system/identity/print": [{"name": "Synthetic " + MODE}],
                "/interface/print": [{".id": "*1", "name": "backhaul-fixture", "running": "false", "disabled": "false",
                                      "rx-byte": str(uptime * 100000), "tx-byte": str(uptime * 200000),
                                      "rx-error": str(uptime), "tx-error": "0", "rx-drop": str(uptime), "tx-drop": "0"}],
                "/system/health/print": [{"name": "temperature", "value": "45", "type": "C"}],
                "/routing/ospf/neighbor/print": [{"router-id": "192.0.2.254", "state": "Down"}],
                "/ip/firewall/connection/tracking/print": [{"enabled": "yes", "total-entries": "100", "max-entries": "262144"}],
            }[request[0]]
            fields = request[1].removeprefix("=.proplist=").split(",")
            for row in rows: send(self.request, ["!re", *["=" + k + "=" + v for k, v in row.items() if k in fields]])
            send(self.request, ["!done"])


class UISP(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        from urllib.parse import urlsplit
        path = urlsplit(self.path).path
        valid = self.headers.get("x-auth-token") == "synthetic-uisp-read-token" and path in {
            "/nms/api/v2.1/devices", "/nms/api/v2.1/sites", "/nms/api/v2.1/links", "/nms/api/v2.1/sectors"}
        emit(path, valid)
        if not valid: self.send_error(403); return
        stamp = datetime.now(timezone.utc).isoformat()
        data = {
            "/nms/api/v2.1/devices": [{"identification": {"id": "core-synthetic-radio", "displayName": "Synthetic degraded subscriber",
                "vendor": "Ubiquiti", "model": "recorded-contract-fixture", "authorized": True}, "ipAddress": "192.0.2.250",
                "overview": {"status": "warning", "lastSeen": stamp}, "radio": {"rssi_dbm": -85, "snr_db": 12, "ccq_percent": 50}}],
            "/nms/api/v2.1/sites": [], "/nms/api/v2.1/links": [], "/nms/api/v2.1/sectors": [],
        }[path]
        raw = json.dumps(data).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)


context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.minimum_version = ssl.TLSVersion.TLSv1_2
context.load_cert_chain(ROOT / "ca.pem", ROOT / "key.pem")
if MODE == "uisp":
    server = ThreadingHTTPServer(("0.0.0.0", 443), UISP)
else:
    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True
    server = Server(("0.0.0.0", 8729), Router)
server.socket = context.wrap_socket(server.socket, server_side=True)
Path('/tmp/core-fixture-ready').write_text('ready\n')
server.serve_forever()
