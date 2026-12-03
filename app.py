#!/usr/bin/env python3
"""School tracker backend. Run: python3 app.py  ->  http://127.0.0.1:8080"""
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "school_data.json")
HTML = os.path.join(BASE, "index.html")
HOST, PORT = "127.0.0.1", 8080
MAX_BODY = 2 * 1024 * 1024

SUBJECTS = [
    "Algjebër", "Gjeometri", "Kombinatorikë", "Teori e numrave",
    "Matematikë elementare", "Fizikë", "Biologji", "Kimi", "Histori",
    "Gjermanisht", "Gjuhë shqipe", "TIK dhe algoritma",
]
lock = threading.Lock()


def seed():
    return {
        "subjects": [
            {"id": "s%d" % (i + 1), "name": n, "s1": [None, None], "s2": [None, None]}
            for i, n in enumerate(SUBJECTS)
        ],
        "events": [],
    }


def valid(d):
    return (
        isinstance(d, dict)
        and isinstance(d.get("subjects"), list)
        and isinstance(d.get("events"), list)
    )


def write_atomic(obj):
    fd, tmp = tempfile.mkstemp(dir=BASE, prefix=".school_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, DATA)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_data():
    with lock:
        if os.path.exists(DATA):
            try:
                with open(DATA, encoding="utf-8") as f:
                    d = json.load(f)
                if valid(d):
                    return d
            except (OSError, ValueError):
                pass
            try:
                os.replace(DATA, DATA + ".bak")
            except OSError:
                pass
        d = seed()
        write_atomic(d)
        return d


class Handler(BaseHTTPRequestHandler):
    server_version = "SchoolTracker/1.0"

    def _send(self, code, body=b"", ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            try:
                with open(HTML, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._send(500, b"index.html missing", "text/plain; charset=utf-8")
        elif path == "/api/data":
            body = json.dumps(read_data(), ensure_ascii=False).encode("utf-8")
            self._send(200, body)
        elif path == "/favicon.ico":
            self._send(204)
        else:
            self._send(404, b'{"error":"not found"}')

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/data":
            return self._send(404, b'{"error":"not found"}')
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BODY:
            return self._send(400, b'{"error":"bad length"}')
        try:
            d = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._send(400, b'{"error":"bad json"}')
        if not valid(d):
            return self._send(400, b'{"error":"bad shape"}')
        try:
            with lock:
                write_atomic(d)
        except OSError:
            return self._send(500, b'{"error":"write failed"}')
        self._send(200, b'{"ok":true}')

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    read_data()
    print("Serving on http://%s:%d" % (HOST, PORT))
    try:
        Server((HOST, PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
