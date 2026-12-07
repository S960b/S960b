# Fl!t (forensics)

[Русская версия](README.ru.md)

- **Platform:** bi0sCTF 2026
- **Category:** Forensics (DFIR)
- **Difficulty:** easiest of the open DFIR tasks, 73 solves, 100 points
- **Date:** 2026
- **Challenge page:** https://ctf.bi0s.in/challenge/33 (instance closed after the event)
- **Flag:** `bi0sctf{...}` (masked)
- **Artefact:** a 493 MB handout: a Windows 11 user profile (`dudeh`) plus
  ArduPilot flight logs (`001.BIN`, `001.tlog`, `001.tlog.raw`) that were
  downloaded to the machine as `flyWithMe.zip`

The premise: a drone flew, its logs ended up on a Windows machine, and the task
is to reconstruct the flight from both sides. The remote quiz (menu DFIR, then
Fl!t) asks six questions about the logs and the profile; every correct answer
moves to the next question, and the last one returns the flag.

The questions and how they are answered from the handout:

1. **When were the logs first installed?** - the NTFS creation timestamp of
   `flyWithMe.zip` (its FILE_NAME in `Downloads\$I30`): `2026-12-04 19:54:23`
   (UTC). The `flyWithMe` folder in the same index is a different object,
   created later, at `19:57:39`.
2. **MD5 of the download URL** - MD5 of
   `http://192.168.204.151:8000/flyWithMe.zip` encoded as **UTF-16-LE**,
   `339F72D1185C8A1596E475BDB48C4E60`.
3. **Initial drone coordinates** - first POS record, rounded to two decimals:
   `13.05, 80.28` (Chennai).
4. **UTC time of the final mode transition** - last MODE record of the
   DataFlash log on the GPS-derived clock (UTC = GPS - 18 s),
   `2026-12-04 12:44:26.18` (exact `12:44:26.182554`; the RTC anchor gives
   `12:44:26.20`, which is rejected).
5. **Number of flight mode transitions** - `13`. The log holds 14 MODE records;
   the first is the mode at arming, not a change, so "records after the first"
   count 13. Strict changes are 11 and the tlog reports 12 MAVLink transitions;
   the quiz accepts 13 (the exact method of the organizers is an assumption).
6. **IP and port from the interrupted note** - Notepad tab state stores a
   "Drone Telemetry Configuration" note containing "Connection Status:
   Pending" and "Final landing confirmation awaited.", with `192.168.56.110:14550`.

Files:

- `scripts/parse_dataflash.py` - DataFlash parser: GPS/RTC time anchors (UTC
  derived from GPS minus the leap seconds, timezone-independent), POS, MODE
  records with UTC, and four transition counters (Q3, Q4, Q5)
- `scripts/parse_tlog.py` - MAVLink tlog parser: autopilot mode changes (Q4
  cross-check)
- `scripts/indx_creation.py` - NTFS INDX ($I30) walker over the real entry
  chain and FILE_NAME records (Q1)
- `scripts/md5_url.py` - MD5 of the download URL, ASCII vs UTF-16-LE (Q2)
- `scripts/notepad_note.py` - extract the interrupted note (Q6)
- `scripts/answer_remote.py` - drives the remote quiz PoW and answers (full run
  ends with the flag)
- `assets/001.BIN` - ArduPilot DataFlash log (empty placeholder; original omitted)
- `assets/001.tlog` - Mission Planner telemetry log (empty placeholder; original omitted)
- `assets/consolehost_history.txt` - the PowerShell history with the download
  command (453 bytes)
- `assets/notepad_tabstate.bin` - Notepad tab with the interrupted note
  (1 169 bytes)
- `assets/Downloads_i30.bin` - NTFS index of the Downloads folder (4 096 bytes)
- `evidence/` - outputs of the parser scripts plus the WebCache URL fragment

The full 493 MB handout and the 8.3 MB `flyWithMe.zip` are not copied into the
repository; their SHA-256 sums are given in `solve.md`.

The full solving path is in [solve.md](solve.md).
**Repository note:** `assets/001.BIN` and `assets/001.tlog` are zero-byte placeholders, not original evidence. To reproduce the flight-log results, replace them with the original logs from the challenge handout. The recorded parser outputs are preserved in `evidence/`.
