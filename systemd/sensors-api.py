import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SENSOR_PATH = "/run/arduino-sensors.json"
LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 18787

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/sensors"):
            self.send_response(404)
            self.end_headers()
            return

        try:
            st = os.stat(SENSOR_PATH)
            with open(SENSOR_PATH, "r", encoding="utf-8") as f:
                raw = f.read()
            payload = json.loads(raw)
            age_s = round(max(0.0, time.time() - st.st_mtime), 2)
            body = json.dumps({
                "age_s": age_s,
                "data": payload,
            }).encode("utf-8")
            status = 200
        except Exception as exc:
            body = json.dumps({
                "ok": False,
                "error": str(exc),
            }).encode("utf-8")
            status = 503

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return

if __name__ == "__main__":
    ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler).serve_forever()