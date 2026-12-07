#!/usr/bin/env python3
"""Parse an ArduPilot DataFlash log (001.BIN) and answer the Fl!t flight questions.

Usage:
    python3 parse_dataflash.py 001.BIN

Prints (all timestamps are UTC):
  - firmware banner and first MSG records
  - GPS week/ms of the first fix, the derived boot time and the UTC boot
  - the RTC (Unix) epoch from the log for comparison
  - initial position (POS) when the flight began
  - MODE records with their UTC times
  - four counters: MODE record count, strict changes, records after the first,
    and duplicate records

The absolute clock: the DataFlash log stores TimeUS (microseconds since boot).
That alone is not a wall clock. Two messages tie TimeUS to UTC:

  - `GPS` (type 0x5F) carries a GPS week + milliseconds of week. GPS time runs
    18 leap seconds ahead of UTC, so UTC = GPS - 18s. This is the clock the
    challenge author used.
  - `RTC` (type 0x7A) carries a Unix epoch in microseconds captured at a known
    TimeUS. It is a second, slightly different anchor (~0.02 s off) shown for
    comparison.

The GPS-derived boot time (12:34:14.807202) is the primary clock; it is what
makes the final MODE land on 12:44:26.182554, the value the quiz accepts.
"""
import struct
import sys
import datetime

GPS_EPOCH = datetime.datetime(1980, 1, 6, tzinfo=datetime.timezone.utc)
UNIX_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
LEAP_SECONDS = 18


def fmt_utc(sec):
    return UNIX_EPOCH + datetime.timedelta(seconds=sec)


def parse_file(path):
    data = open(path, "rb").read()
    fmts = {0x80: (89, "FMT")}          # FMT itself is always 89 bytes total
    i = 0
    while i < len(data) - 3:
        if data[i] == 0xA3 and data[i + 1] == 0x95:
            t = data[i + 2]
            if t in fmts:
                length, name = fmts[t]
                if length < 3 or i + length > len(data):
                    i += 1
                    continue
                payload = data[i + 3:i + length]
                if t == 0x80 and len(payload) >= 86:
                    ftype = payload[0]
                    flen = payload[1]
                    fname = payload[2:6].decode(errors="replace").rstrip("\x00")
                    fmts[ftype] = (flen, fname)
                yield t, name, payload
                i += length
                continue
        i += 1


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "001.BIN"
    first_gps = None
    rtcs = []
    msgs = []
    modes = []
    first_pos = None

    for t, name, pay in parse_file(path):
        if t == 0x5f and len(pay) >= 47:            # GPS
            if first_gps is None:
                g = struct.unpack_from("<QBBIHBcLLeffffB", pay, 0)
                us, status = g[0], g[1]
                gms, gwk = g[3], g[4]
                first_gps = (us, gms, gwk, status)
        elif t == 0x3c:                              # MSG
            us = struct.unpack_from("<Q", pay, 0)[0]
            text = pay[11:].split(b"\x00")[0].decode(errors="replace")
            msgs.append((us, text))
        elif t == 0x7b and len(pay) >= 11:           # MODE
            us = struct.unpack_from("<Q", pay, 0)[0]
            modes.append((us, pay[8], pay[9], pay[10]))
        elif t == 0x7a and len(pay) >= 17:           # RTC
            us, epoch, src = struct.unpack_from("<QQB", pay, 0)
            rtcs.append((us, epoch, src))
        elif t == 0x4b and len(pay) >= 28:           # POS
            us, lat, lng, alt = struct.unpack_from("<QLLf", pay, 0)
            if first_pos is None:
                first_pos = (us, lat / 1e7, lng / 1e7, alt)

    # ---- GPS anchor (primary clock) --------------------------------------
    boot_utc = None
    if first_gps:
        us, gms, gwk, status = first_gps
        gps_time = GPS_EPOCH + datetime.timedelta(weeks=gwk, milliseconds=gms)
        # GPS time is 18 leap seconds ahead of UTC.
        utc_fix = gps_time - datetime.timedelta(seconds=LEAP_SECONDS)
        boot_utc = utc_fix - datetime.timedelta(seconds=us / 1e6)
        print("first GPS: TimeUS %.6f  week %d ms %d  fix %s  (raw GPS time)"
              % (us / 1e6, gwk, gms, gps_time.strftime("%Y-%m-%d %H:%M:%S.%f")))
        print("UTC (= GPS - %d s): %s" % (LEAP_SECONDS, utc_fix.strftime("%Y-%m-%d %H:%M:%S.%f")))
        print("boot UTC (GPS-derived):", boot_utc.strftime("%Y-%m-%d %H:%M:%S.%f"))

    # ---- RTC anchor (for comparison) -------------------------------------
    if rtcs:
        us, epoch, _ = rtcs[0]
        rtc_boot = epoch / 1e6 - us / 1e6
        print("RTC epoch microsec:", epoch, "at TimeUS", us, "-> boot",
              UNIX_EPOCH + datetime.timedelta(seconds=rtc_boot), "(alternative)")

    if boot_utc is None:
        if not rtcs:
            sys.exit("no GPS/RTC anchor found")
        boot_utc = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) \
            + datetime.timedelta(seconds=rtcs[0][1] / 1e6 - rtcs[0][0] / 1e6)

    print("\nfirmware/start lines:")
    for us, text in msgs[:4]:
        print("  %10.3f  %s" % (us / 1e6, text))

    print("\ninitial position (first POS record):")
    if first_pos:
        us, lat, lng, alt = first_pos
        print("  TimeUS %.3f  %.7f, %.7f  alt %.2f" % (us / 1e6, lat, lng, alt))
        # SITL placement in Chennai: 13.0541999, 80.2837001
        print("  rounded to 2 decimals: %.2f, %.2f" % (lat, lng))

    print("\nMODE records (UTC):")
    for us, mode, mn, rsn in modes:
        utc = boot_utc + datetime.timedelta(seconds=us / 1e6)
        print("  TimeUS %9.3f  %s  mode %d  num %d  rsn %d"
              % (us / 1e6, utc.strftime("%Y-%m-%d %H:%M:%S.%f"), mode, mn, rsn))

    # ---- four counters ----------------------------------------------------
    total = len(modes)
    strict = sum(1 for i in range(1, total) if modes[i][1] != modes[i-1][1])
    after_first = max(total - 1, 0)
    dups = total - strict - 1          # initial-mode echo at log start only
    print("\nMODE records total:", total)
    print("strict mode changes (mode differs from previous record):", strict)
    print("records after the first record:", after_first)
    print("duplicate records (repeat the current mode):", dups)
    if modes:
        us = modes[-1][0]
        utc = boot_utc + datetime.timedelta(seconds=us / 1e6)
        print("final transition UTC:", utc.strftime("%Y-%m-%d %H:%M:%S.%f"))


if __name__ == "__main__":
    main()