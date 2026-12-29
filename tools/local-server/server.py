#!/usr/bin/env python3
"""Local test server for the tRacket sensor firmware.

Implements the four API endpoints the firmware uses, with the same
request and response shapes as api.tracket.info, so the sensor
cannot tell the difference:

  POST /v1/device/register   email=...            -> {"result":"ok","token":...}
  POST /v1/device            (authorized)         -> device config
  POST /v1/measurement       timestamp,min,max,mean -> {"result":"ok",...}
  POST /v1/measurements      JSON array of measurements (batch upload)
  GET  /v1/software/latest                        -> no update offered

Measurements are appended to measurements.jsonl next to this file
and printed as they arrive. Standard library only.

Usage: python3 server.py [port]   (default 8080)
"""
import json
import secrets
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

STORE = Path(__file__).with_name("measurements.jsonl")
TOKEN = secrets.token_hex(16)


def now():
    return datetime.now(timezone.utc).isoformat()


class Handler(BaseHTTPRequestHandler):
    def reply(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length).decode()

    def form(self, raw):
        return {k: v[0] for k, v in parse_qs(raw).items()}

    def do_POST(self):
        path = urlparse(self.path).path
        device = self.headers.get("X-Tracket-Device", "?")
        raw = self.body()
        data = self.form(raw)
        if path == "/v1/device/register":
            print(f"[{now()}] register device={device} email={data.get('email')}")
            self.reply({"result": "ok", "token": TOKEN})
        elif path == "/v1/device":
            print(f"[{now()}] config request device={device}")
            self.reply({
                "result": "ok",
                "timestamp": now(),
                "measurementFrequency": 60,
                "sendFrequency": 300,
            })
        elif path == "/v1/measurement":
            record = {"received": now(), "device": device, **data}
            with STORE.open("a") as f:
                f.write(json.dumps(record) + "\n")
            print(f"[{now()}] measurement device={device} "
                  f"ts={data.get('timestamp')} min={data.get('min')} "
                  f"mean={data.get('mean')} max={data.get('max')}")
            self.reply({"result": "ok", "device_last_modified": now()})
        elif path == "/v1/measurements":
            # Batch upload: JSON array of measurement objects.
            try:
                entries = json.loads(raw)
            except ValueError:
                entries = []
            with STORE.open("a") as f:
                for entry in entries:
                    record = {"received": now(), "device": device, **entry}
                    f.write(json.dumps(record) + "\n")
                    print(f"[{now()}] measurement device={device} "
                          f"ts={entry.get('timestamp')} min={entry.get('min')} "
                          f"mean={entry.get('mean')} max={entry.get('max')}")
            self.reply({"result": "ok", "device_last_modified": now()})
        else:
            print(f"[{now()}] unknown POST {path} {data}")
            self.reply({"result": "error", "message": "unknown endpoint"})

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/v1/software/latest":
            # Offer the running version: the firmware only updates
            # when the offered version is newer.
            self.reply({"result": "ok", "version": "0.4.2-olimex", "url": ""})
        elif path == "/":
            lines = STORE.read_text().splitlines()[-50:] if STORE.exists() else []
            body = ("<h1>tRacket local server</h1><pre>"
                    + "\n".join(lines) + "</pre>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.reply({"result": "error", "message": "unknown endpoint"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"tRacket local server on http://0.0.0.0:{port}/v1/ "
          f"(measurements -> {STORE})")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
