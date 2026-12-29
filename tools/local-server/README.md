# Local test server

A minimal stand-in for api.tracket.info, implementing the four
endpoints the firmware uses (register, device config, measurement,
latest software) with the same shapes. Standard library Python 3,
no dependencies.

Run it on a machine on the same network as the sensor:

    python3 server.py 8080

Then build the firmware with the WiFi environment, after setting
`API_BASE_URL` in `platformio.ini` to this machine's address:

    pio run -e olimex-s3 -t upload

On first boot the sensor opens its `tRacket_Setup` access point
(password `noise123`); connect to it and enter your WiFi credentials
and an email address. The sensor registers with this server, then
sends min/mean/max aggregates every five minutes. They are printed
here and appended to `measurements.jsonl`. A plain list of the
latest measurements is at `http://<this-machine>:8080/`.

To publish on the project dashboard instead, point `API_BASE_URL`
at `https://api.tracket.info/v1/` and rebuild. Nothing else changes.
