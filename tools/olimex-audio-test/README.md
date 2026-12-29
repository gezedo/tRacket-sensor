# Olimex audio test

Bench tool for the Olimex ESP32-S3-DevKit-LiPo with an Adafruit
SPH0645 breakout on six consecutive header pins: SEL GPIO7,
LRCL GPIO15, DOUT GPIO16, BCLK GPIO17, GND GPIO18 (wired to GND),
3V GPIO8 (wired to +3.3V). GPIO18 and GPIO8 sit on power rails and
must stay high-impedance inputs, never outputs.

On boot it immediately streams unfiltered 48 kHz mono PCM16
little-endian samples on the native USB port (ACM0), preceded by
one marker line: `AUDIO-START 48000 16 1` (24 bytes with CRLF, an
even count so direct playback stays aligned on PCM16 samples;
the marker is heard as a short click at the start).

Build and flash:

    pio run -t upload

Listen on Linux:

    ffplay -f s16le -ar 48000 -ch_layout mono -af volume=23dB -i /dev/ttyACM0

The level is low by design: the SPH0645 gives -26 dBFS at 94 dB SPL,
so normal speech lands near -60 dBFS. Add gain at playback and
listen to what rises with it: steady hiss is the microphone floor,
hum or whine would be power or wiring defects.
