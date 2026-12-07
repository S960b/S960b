#!/usr/bin/env python3
"""Parse a Mission Planner tlog (001.tlog) and list autopilot mode changes.

Usage:
    python3 parse_tlog.py 001.tlog

The tlog stores every MAVLink packet prefixed by an 8-byte big-endian Unix
microsecond timestamp. HEARTBEAT (msgid 0) from the autopilot (sysid 1, compid 1)
carries the current flight mode in custom_mode. Each change of custom_mode is a
mode transition; the last one answers the "final transition" question when
compared against the DataFlash clock.
"""
import struct
import sys
import datetime


def packets(path):
    data = open(path, "rb").read()
    i = 0
    while i + 8 < len(data):
        ts = struct.unpack_from(">Q", data, i)[0]
        p = i + 8
        if not (1.70e15 <= ts <= 1.90e15):      # invalid timestamp: resync
            i += 1
            continue
        magic = data[p] if p < len(data) else None
        if magic == 0xFD:                        # MAVLink v2
            ln = data[p + 1]
            inc = data[p + 2]
            sign = 13 if (inc & 1) else 0
            end = p + 10 + ln + sign + 2
            if end > len(data):
                break
            msgid = data[p + 7] | (data[p + 8] << 8) | (data[p + 9] << 16)
            payload = data[p + 10:p + 10 + ln]
            sysid, comp = data[p + 5], data[p + 6]
            i = end
        elif magic == 0xFE:                      # MAVLink v1
            ln = data[p + 1]
            end = p + 6 + ln + 2
            if end > len(data):
                break
            msgid = data[p + 5]
            payload = data[p + 6:p + 6 + ln]
            sysid, comp = data[p + 3], data[p + 4]
            i = end
        else:
            i += 1
            continue
        yield ts, sysid, comp, msgid, payload


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "001.tlog"
    modes = []
    prev = None
    for ts, sysid, comp, msgid, payload in packets(path):
        if msgid == 0 and (sysid, comp) == (1, 1) and len(payload) >= 5:
            cm = struct.unpack_from("<I", payload, 0)[0]
            if cm != prev:
                utc = datetime.datetime(1970, 1, 1) + datetime.timedelta(
                    microseconds=ts
                )
                modes.append((utc, cm))
                prev = cm
    for utc, cm in modes:
        print(utc.strftime("%Y-%m-%d %H:%M:%S.%f"), "custom_mode", cm)
    print("autopilot mode transitions:", len(modes) - 1)


if __name__ == "__main__":
    main()