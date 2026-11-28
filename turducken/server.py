"""Serves the live dashboard on :8080 (the port Sprites route public traffic to).

GET /            dashboard
GET /events      Server-Sent Events stream of the dinner
GET /api/history every event so far (JSON)
GET /api/bench   benchmark results, if any
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .events import EventBus

DASH = Path(__file__).resolve().parent.parent / "dashboard" / "index.html"


def serve(bus: EventBus, port: int = 8080, bench_path: Path | None = None, block: bool = False):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, DASH.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/history":
                return self._send(200, json.dumps(bus.history, default=str).encode(), "application/json")
            if self.path == "/api/bench":
                body = bench_path.read_bytes() if bench_path and bench_path.exists() else b"null"
                return self._send(200, body, "application/json")
            if self.path == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                q = bus.subscribe()
                try:
                    while True:
                        try:
                            ev = q.get(timeout=15)
                            self.wfile.write(f"data: {json.dumps(ev, default=str)}\n\n".encode())
                        except Exception:
                            self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    bus.unsubscribe(q)
                return
            self._send(404, b"not found", "text/plain")

    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    srv.daemon_threads = True
    if block:
        srv.serve_forever()
    else:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
