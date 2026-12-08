"""Textbee SMS gateway stub for the simulation lab (stdlib only).

Mimics the subset of the textbee API the backend uses: POST /send queues
a message and returns 202. Everything is logged to stdout; nothing is
persisted. Health: GET /healthz.
"""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        print(f"textbee-stub {self.command} {self.path}", flush=True)

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/healthz":
            self._json(200, {"status": "ok", "service": "textbee-stub"})
        else:
            self._json(200, {"status": "ok", "service": "textbee-stub"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            payload = {}
        print(f"textbee-stub SEND to={payload.get('to')!r} text={payload.get('text')!r}", flush=True)
        self._json(202, {"status": "queued", "id": payload.get("id", "stub-1")})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
