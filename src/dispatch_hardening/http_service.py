"""HTTP front door for the dispatch desk on a real TCP socket.

The server is the standard library ThreadingHTTPServer. Handlers do
not capture service functions at import time: each request resolves
the board operation callback at call time, so the code that answers
is the code currently in the workspace tree. Tests may inject their
own callback, and the compose api service uses the default one,
which runs the operation on the shared seeded desk and persists
the board to Postgres and Redis when those servers are configured.
"""

import json
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENDPOINTS = ("/health", "/login", "/shipments", "/assign",
             "/verify-assignment", "/export", "/audit")


def _default_operation(payload):
    from .service import run_board_operation

    return run_board_operation(payload)


def _default_health():
    from .service import health_probe

    return health_probe()


def make_handler(operation_callback=None, health_callback=None):
    """Build a request handler class bound to the given callbacks."""
    operation = operation_callback or _default_operation
    health = health_callback or _default_health

    class DispatchHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            pass

        def _send_json(self, status, payload):
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_GET(self):
            if self.path == "/health":
                report = health()
                status = 200 if report.get("status") == "ok" else 503
                self._send_json(status, report)
            elif self.path == "/":
                self._send_json(200, {
                    "service": "dispatch-hardening",
                    "endpoints": list(ENDPOINTS),
                })
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self):
            try:
                payload = self._read_json()
                if self.path not in ENDPOINTS:
                    self._send_json(404, {"error": "not found"})
                    return
                body = dict(payload)
                body["operation"] = self.path.lstrip("/")
                result = operation(body)
                self._send_json(200, result)
            except PermissionError as error:
                self._send_json(403, {"error": str(error)})
            except (ValueError, KeyError, TypeError) as error:
                self._send_json(400, {"error": str(error)})

    return DispatchHandler


def make_server(host="127.0.0.1", port=8080, operation_callback=None,
                health_callback=None):
    """Create a ThreadingHTTPServer ready to serve on host and port."""
    handler = make_handler(operation_callback, health_callback)
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def serve(host="0.0.0.0", port=8080):
    """Serve forever; used by the compose api service."""
    server = make_server(host, port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


def self_check():
    """Serve on an ephemeral port and read the health route back."""
    import threading

    server = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        url = "http://127.0.0.1:%d/health" % port
        with urllib.request.urlopen(url, timeout=5) as response:
            report = json.loads(response.read().decode("utf-8"))
            status = response.status
        return {"status": status, "health": report, "port": port}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
