# Local test server

A minimal stand-in for api.tracket.info, implementing the
endpoints the firmware uses (register, device config, measurement,
batch measurements, latest software) with the same shapes.
Standard library Python 3, no dependencies.

Run it on a machine on the same network as the sensor:

    python3 server.py 8080

Then build the firmware with the WiFi environment, after setting
`API_BASE_URL` in `platformio.ini` to this machine's address:

    pio run -e olimex-s3 -t upload

On first boot the sensor opens its `tRacket_Setup` access point
(password `noise123`); connect to it and enter your WiFi credentials
and an email address. The sensor registers with this server, then
sends min/mean/max aggregates every five minutes. They are printed
here and appended to `measurements.jsonl`.

Measurements are stored in `measurements.db` (SQLite, standard
library) and also appended to `measurements.jsonl` as a
plain-text log. Storage is idempotent: (device, timestamp) is
the primary key, so a measurement already stored is
acknowledged but not stored again, and a sensor retrying after
a lost reply cannot create duplicates. An existing
`measurements.jsonl` is imported into the database on start,
including lines an older server version appended in the
meantime; duplicate lines in it are collapsed at import.
Queries are indexed by timestamp, so the duplicate check and
the dashboard stay fast as the data grows: at one measurement
a minute a year is about 525,000 rows, and a 24 h chart reads
only its 1,440.

## Dashboard

Open `http://<this-machine>:8080/` for an interactive chart of
min/mean/max in dBA, drawn in the browser with Plotly.js (the
library family behind the project dashboard) and refreshed every
30 seconds. Range buttons cover 1 h to all stored data; the chart
supports zoom, pan and hover, and breaks its lines across gaps
where the sensor was silent. The page needs internet access to
load Plotly.js from its CDN; without it, the data is still
available as JSON.

The same data is at `http://<this-machine>:8080/api/measurements`,
with optional `?hours=24`, `?all=1` and `?device=<id>` parameters.
Timestamps are UTC; the chart converts them to the browser's
local time.

To publish on the project dashboard instead, point `API_BASE_URL`
at `https://api.tracket.info/v1/` and rebuild. Nothing else changes.
