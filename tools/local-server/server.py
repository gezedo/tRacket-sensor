#!/usr/bin/env python3
"""Local test server for the tRacket sensor firmware.

Implements the API endpoints the firmware uses, with the same
request and response shapes as api.tracket.info, so the sensor
cannot tell the difference:

  POST /v1/device/register   email=...            -> {"result":"ok","token":...}
  POST /v1/device            (authorized)         -> device config
  POST /v1/measurement       timestamp,min,max,mean -> {"result":"ok",...}
  POST /v1/measurements      JSON array of measurements (batch upload)
  GET  /v1/software/latest                        -> no update offered

Measurements are stored in measurements.db (SQLite, standard
library) next to this file, and also appended to
measurements.jsonl as a plain-text log. Storage is idempotent:
(device, timestamp) is the primary key, so a measurement already
stored is acknowledged but not stored again, and a sensor
retrying after a lost reply cannot create duplicates. An
existing measurements.jsonl is imported into the database, and
lines appended to it by an older server version are picked up
on the next start. Queries are indexed by timestamp, so neither
the duplicate check nor the dashboard slows down as the data
grows: at one measurement a minute, a year is about 525,000
rows, and a 24 h chart reads only its 1,440.

A small dashboard is served for humans, mirroring what the
tRacket project dashboard shows for a device:

  GET  /                     interactive chart (min/mean/max, dBA)
  GET  /api/measurements     the same data as JSON
                             (?hours=24, ?device=<id>, ?all=1)

The chart is drawn in the browser with Plotly.js (the library
family behind the project dashboard), fed by /api/measurements.
Everything else is Python standard library only.

Usage: python3 server.py [port]   (default 8080)
"""
import json
import secrets
import sqlite3
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

STORE = Path(__file__).with_name("measurements.jsonl")
DB_PATH = Path(__file__).with_name("measurements.db")
TOKEN = secrets.token_hex(16)
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).isoformat()


def parse_ts(value):
    """Parse an ISO timestamp; return an aware datetime or None."""
    if not isinstance(value, str):
        return None
    try:
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts


def open_db():
    db = sqlite3.connect(DB_PATH, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS measurements ("
        " device TEXT NOT NULL,"
        " ts_ms INTEGER NOT NULL,"
        " min REAL, mean REAL, max REAL,"
        " received TEXT,"
        " PRIMARY KEY (device, ts_ms))")
    db.execute(
        "CREATE INDEX IF NOT EXISTS measurements_ts"
        " ON measurements (ts_ms)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS meta ("
        " key TEXT PRIMARY KEY, value TEXT)")
    db.commit()
    return db


DB = open_db()


def meta_get(key, default=0):
    row = DB.execute("SELECT value FROM meta WHERE key = ?",
                     (key,)).fetchone()
    return int(row[0]) if row else default


def meta_set(key, value):
    DB.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
               (key, str(value)))


def insert_measurement(device, entry, received):
    """Insert one measurement; True when stored, False when the
    (device, timestamp) pair was already present or unusable."""
    ts = parse_ts(entry.get("timestamp"))
    if ts is None or ts.year < 2020:
        return None
    try:
        values = (device, int(ts.timestamp() * 1000),
                  float(entry["min"]), float(entry["mean"]),
                  float(entry["max"]), received)
    except (KeyError, TypeError, ValueError):
        return None
    cursor = DB.execute(
        "INSERT OR IGNORE INTO measurements"
        " (device, ts_ms, min, mean, max, received)"
        " VALUES (?, ?, ?, ?, ?, ?)", values)
    return cursor.rowcount > 0


def import_jsonl():
    """Import measurements.jsonl lines not yet in the database.

    The imported byte offset is remembered, so restarting only
    reads the tail; INSERT OR IGNORE makes re-importing harmless
    anyway. This covers both the first migration and lines an
    older server version appended in the meantime.
    """
    if not STORE.exists():
        return
    offset = meta_get("jsonl_offset")
    size = STORE.stat().st_size
    if size < offset:  # log rotated or truncated: start over
        offset = 0
    if size == offset:
        return
    with STORE.open("rb") as f:
        f.seek(offset)
        chunk = f.read()
    # Only consume complete lines; a partial last line (crash
    # mid-append) is left for the next start.
    end = chunk.rfind(b"\n")
    if end < 0:
        return
    chunk = chunk[:end + 1]
    imported = duplicates = skipped = 0
    for line in chunk.decode(errors="replace").splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            skipped += 1
            continue
        result = insert_measurement(record.get("device", "?"), record,
                                    record.get("received"))
        if result is None:
            skipped += 1
        elif result:
            imported += 1
        else:
            duplicates += 1
    meta_set("jsonl_offset", offset + len(chunk))
    meta_set("duplicates_removed",
             meta_get("duplicates_removed") + duplicates)
    meta_set("skipped", meta_get("skipped") + skipped)
    DB.commit()
    if imported or duplicates or skipped:
        print(f"[{now()}] imported {imported} measurement(s) from "
              f"{STORE.name} ({duplicates} duplicate(s), "
              f"{skipped} skipped)", flush=True)


with LOCK:
    import_jsonl()


def store_measurement(device, entry):
    """Store one measurement unless it is already stored.

    Returns True when stored, False when it was a duplicate.
    Duplicates are still acknowledged to the sensor, so its
    queue drains instead of retrying forever.
    """
    received = now()
    with LOCK:
        result = insert_measurement(device, entry, received)
        if result:
            record = {"received": received, "device": device, **entry}
            with STORE.open("a") as f:
                f.write(json.dumps(record) + "\n")
            meta_set("jsonl_offset", STORE.stat().st_size)
        DB.commit()
    if result is None:
        print(f"[{now()}] measurement with unusable timestamp ignored "
              f"device={device} ts={entry.get('timestamp')}", flush=True)
        return False
    if not result:
        print(f"[{now()}] duplicate measurement ignored "
              f"device={device} ts={entry.get('timestamp')}", flush=True)
        return False
    print(f"[{now()}] measurement device={device} "
          f"ts={entry.get('timestamp')} min={entry.get('min')} "
          f"mean={entry.get('mean')} max={entry.get('max')}", flush=True)
    return True


def read_measurements(hours=None, device=None):
    """Stored measurements in the requested range, oldest first.

    The timestamp index keeps this proportional to the range
    asked for, not to everything ever stored.
    """
    query = ("SELECT ts_ms, device, min, mean, max FROM measurements")
    clauses, params = [], []
    if hours is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        clauses.append("ts_ms >= ?")
        params.append(int(cutoff.timestamp() * 1000))
    if device:
        clauses.append("device = ?")
        params.append(device)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY ts_ms"
    with LOCK:
        rows = DB.execute(query, params).fetchall()
        duplicates = meta_get("duplicates_removed")
        skipped = meta_get("skipped")
    measurements = [{
        "timestamp": datetime.fromtimestamp(
            ts_ms / 1000, timezone.utc).isoformat(),
        "device": dev, "min": mn, "mean": mean, "max": mx,
    } for ts_ms, dev, mn, mean, mx in rows]
    return measurements, duplicates, skipped


DASHBOARD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>tRacket local server</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  body { font-family: system-ui, sans-serif; margin: 1rem; }
  h1 { font-size: 1.2rem; }
  .controls { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
  button.active { font-weight: bold; }
  #stats { color: #444; margin: 0.5rem 0; }
  #chart { width: 100%; height: 70vh; }
</style>
</head>
<body>
<h1>tRacket local server &mdash; sound level (dBA)</h1>
<div class="controls">
  <span>Range:</span>
  <button data-hours="1">1 h</button>
  <button data-hours="6">6 h</button>
  <button data-hours="24" class="active">24 h</button>
  <button data-hours="168">7 d</button>
  <button data-hours="all">all</button>
  <label><input type="checkbox" id="refresh" checked> auto-refresh (30 s)</label>
</div>
<div id="stats">loading&hellip;</div>
<div id="chart"></div>
<p>Data: <a href="/api/measurements?all=1">/api/measurements</a></p>
<script>
"use strict";
let hours = "24";

// Plotly shows dates as given, without timezone conversion, so
// hand it local wall-clock strings built from the UTC stamps.
function localStamp(iso) {
  const d = new Date(iso);
  const p = (n) => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) +
         " " + p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
}

async function draw() {
  const query = hours === "all" ? "all=1" : "hours=" + hours;
  const reply = await fetch("/api/measurements?" + query);
  const data = await reply.json();
  const rows = data.measurements;
  const stats = document.getElementById("stats");
  if (!rows.length) {
    stats.textContent = "no measurements in this range yet";
    return;
  }
  // Break the lines where the sensor was silent for a while.
  const x = [], mn = [], mean = [], mx = [];
  let previous = null;
  for (const r of rows) {
    const t = new Date(r.timestamp).getTime();
    if (previous !== null && t - previous > 180000) {
      x.push(localStamp(new Date(previous + 60000).toISOString()));
      mn.push(null); mean.push(null); mx.push(null);
    }
    x.push(localStamp(r.timestamp));
    mn.push(r.min); mean.push(r.mean); mx.push(r.max);
    previous = t;
  }
  const peak = Math.max(...mx.filter((v) => v !== null));
  const floor = [...mn.filter((v) => v !== null)].sort((a, b) => a - b);
  const medianMin = floor[Math.floor(floor.length / 2)];
  stats.textContent =
    rows.length + " measurements, " + localStamp(rows[0].timestamp) +
    " to " + localStamp(rows[rows.length - 1].timestamp) +
    " (local time) - peak max " + peak + " dBA, median min " +
    medianMin + " dBA" +
    (data.duplicates_removed
      ? ", " + data.duplicates_removed + " duplicate(s) removed" : "");
  if (typeof Plotly === "undefined") {
    document.getElementById("chart").textContent =
      "Plotly.js could not be loaded (no internet?); " +
      "the data itself is at /api/measurements";
    return;
  }
  Plotly.react("chart", [
    {x, y: mx, name: "max", mode: "lines",
     line: {color: "#c0392b", width: 1}},
    {x, y: mn, name: "min", mode: "lines", fill: "tonexty",
     fillcolor: "rgba(127,179,213,0.35)", line: {color: "#229954", width: 1}},
    {x, y: mean, name: "mean", mode: "lines",
     line: {color: "#1a5276", width: 2.5}},
  ], {
    margin: {t: 20},
    xaxis: {title: "local time", rangeslider: {visible: true}},
    yaxis: {title: "dBA"},
    hovermode: "x unified",
    legend: {orientation: "h"},
  }, {responsive: true});
}

for (const button of document.querySelectorAll("button[data-hours]")) {
  button.addEventListener("click", () => {
    document.querySelectorAll("button[data-hours]")
      .forEach((b) => b.classList.remove("active"));
    button.classList.add("active");
    hours = button.dataset.hours;
    draw();
  });
}
setInterval(() => {
  if (document.getElementById("refresh").checked) draw();
}, 30000);
draw();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def reply(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def reply_html(self, text):
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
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
            store_measurement(device, data)
            self.reply({"result": "ok", "device_last_modified": now()})
        elif path == "/v1/measurements":
            # Batch upload: JSON array of measurement objects.
            try:
                entries = json.loads(raw)
            except ValueError:
                entries = []
            for entry in entries:
                store_measurement(device, entry)
            self.reply({"result": "ok", "device_last_modified": now()})
        else:
            print(f"[{now()}] unknown POST {path} {data}")
            self.reply({"result": "error", "message": "unknown endpoint"})

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/v1/software/latest":
            # Offer the running version: the firmware only updates
            # when the offered version is newer.
            self.reply({"result": "ok", "version": "0.4.2-olimex", "url": ""})
        elif parsed.path == "/":
            self.reply_html(DASHBOARD)
        elif parsed.path == "/api/measurements":
            params = parse_qs(parsed.query)
            hours = None
            if "all" not in params:
                try:
                    hours = float(params.get("hours", ["24"])[0])
                except ValueError:
                    hours = 24
            device = params.get("device", [None])[0]
            rows, duplicates, skipped = read_measurements(hours, device)
            self.reply({
                "result": "ok",
                "count": len(rows),
                "duplicates_removed": duplicates,
                "skipped": skipped,
                "measurements": rows,
            })
        else:
            self.reply({"result": "error", "message": "unknown endpoint"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"tRacket local server on http://0.0.0.0:{port}/ "
          f"(dashboard at /, measurements -> {STORE})")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
