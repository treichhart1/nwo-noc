"""Disposable RouterOS/UISP TLS and SNMPv3 fixtures, not hardware certification."""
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


def snmp_agent(address="0.0.0.0"):
    """SNMPv3 authPriv GET responder for one synthetic switch. No other operation."""
    from pysnmp.carrier.asyncio.dgram import udp
    from pysnmp.entity import config, engine
    from pysnmp.entity.rfc3413 import cmdrsp, context
    from pysnmp.proto import rfc1902, rfc1905
    from pysnmp.smi import instrum
    base = "1.3.6.1.2.1.2.2.1."
    extended = "1.3.6.1.2.1.31.1.1.1."

    def values():
        uptime = int(time.monotonic() - STARTED) + 86400
        fixed = {base + "3.7": 6, base + "7.7": 1, base + "8.7": 1}
        gauges = {base + "5.7": 1000000000, extended + "15.7": 1000}
        counters = {base + n + ".7": 0 for n in ("13", "14", "19", "20")}
        return ({"1.3.6.1.2.1.1.3.0": rfc1902.TimeTicks(uptime * 100), base + "9.7": rfc1902.TimeTicks(100),
                 extended + "19.7": rfc1902.TimeTicks(0), extended + "1.7": rfc1902.OctetString("uplink-fixture"),
                 extended + "6.7": rfc1902.Counter64(uptime * 100000), extended + "10.7": rfc1902.Counter64(uptime * 200000),
                 extended + "7.7": rfc1902.Counter64(uptime * 100), extended + "11.7": rfc1902.Counter64(uptime * 200)}
                | {k: rfc1902.Integer32(v) for k, v in fixed.items()} | {k: rfc1902.Gauge32(v) for k, v in gauges.items()}
                | {k: rfc1902.Counter32(v) for k, v in counters.items()})

    class Switch(instrum.AbstractMibInstrumController):
        def read_variables(self, *bindings, **_):
            known = values()
            emit("snmp-get", all(str(name).startswith(("1.3.6.1.2.1.1.3.0", base, extended)) for name, _ in bindings))
            return [(name, known.get(str(name), rfc1905.noSuchInstance)) for name, _ in bindings]

    agent = engine.SnmpEngine()
    config.add_transport(agent, udp.DOMAIN_NAME, udp.UdpAsyncioTransport().open_server_mode((address, 161)))
    config.add_v3_user(agent, "fixture-snmp", config.USM_AUTH_HMAC192_SHA256, "synthetic-snmp-auth-key",
                       config.USM_PRIV_CFB128_AES, "synthetic-snmp-priv-key")
    config.add_vacm_user(agent, 3, "fixture-snmp", "authPriv", (1, 3, 6, 1, 2, 1))
    views = context.SnmpContext(agent)
    views.unregister_context_name(b""); views.register_context_name(b"", Switch())
    cmdrsp.GetCommandResponder(agent, views)
    return agent


if MODE == "snmp":
    agent = snmp_agent()
    Path('/tmp/core-fixture-ready').write_text('ready\n')
    agent.transport_dispatcher.job_started(1)
    agent.open_dispatcher()
    raise SystemExit(0)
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
