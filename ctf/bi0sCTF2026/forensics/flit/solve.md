# Fl!t: the path to the solution

[Русская версия](solve.ru.md) | [Challenge overview](README.md)

## 0. Task, author and plan

Why this section: so the reader sees the chain down to the details and understands why every next
step is needed.

**Task.** Fl!t is a Forensics (DFIR) challenge from bi0sCTF 2026, 100 points, 73 solves. Challenge
page: `https://ctf.bi0s.in/challenge/33` (the instance is closed after the event). The author is
not recorded in the data we kept; the page itself was not reachable after the event. Flag format:
`bi0sctf{...}`.

The premise: a drone flew, its logs ended up on a Windows machine, and the puzzle is to rebuild the
flight from both sides. A remote service (menu DFIR, choice 3, Fl!t) asks six questions about the
logs and the profile; every correct answer moves to the next question, and the last one returns the
flag. Each question is wrapped in a trivial proof-of-work ("find the remainder of a division").

Given: a 493 MB handout - a Windows 11 profile of user `dudeh` plus ArduPilot flight logs
(`001.BIN` DataFlash, `001.tlog` and `001.tlog.raw` Mission Planner telemetry) inside
`flyWithMe.zip`. The profile has no `$MFT`; the collection ships standalone `$I30` blocks instead.

Goal: answer all six questions, get the flag.

The plan came out like this:

1. Unpack the handout and find where the logs and the download evidence live.
2. Establish the Windows side: when the `.zip` arrived, from which URL, and where the user was
   taking notes.
3. Parse the DataFlash log: tie its internal time to UTC with the GPS anchor, read the coordinates
   and the mode history.
4. Build the answers one by one against the live quiz, because several of them depend on how the
   author counts.

## 1. What is given and where things are

Why this step: to know exactly which artefacts exist before reasoning about timestamps.

The handout is a user profile extracted from a Windows 11 machine. The important parts:

```
Downloads/
  flyWithMe.zip                        <- the archive with the logs
  flyWithMe/flyWithMe/01/logs/001.BIN  <- ArduPilot DataFlash
  flyWithMe/flyWithMe/01/logs/001.tlog <- Mission Planner telemetry (timestamps)
  flyWithMe/flyWithMe/01/logs/001.tlog.raw
  $I30                                 <- NTFS index of the Downloads folder
AppData/Roaming/Microsoft/Windows/PowerShell/PSReadLine/ConsoleHost_history.txt
AppData/Local/Packages/Microsoft.WindowsNotepad.../LocalState/TabState/<guid>.bin
AppData/Local/Microsoft/Windows/WebCache/WebCacheV01.dat
AppData/Local/Microsoft/Edge/User Data/Default/History
```

The small artefacts that fit in a repo are kept under `assets/` (so the `001.BIN` and `001.tlog`
are now shipped, too); the 8.3 MB `flyWithMe.zip` and the 493 MB handout are not copied. Their
hashes, for reproducibility:

```
$ sha256sum flyWithMe.zip
c17874562c08a6b2b71ebe3bc2d6bbf2962ce66eaaa88d2015dc05f85c7594ca  flyWithMe.zip
$ sha256sum flit_handout.zip
02bea69900d2cae044017ed4bce48e6ba1a1cfa68847460492c92c41a85d4f62  flit_handout.zip
$ sha256sum 001.BIN 001.tlog 001.tlog.raw
23ca84b8b1a3f5584a4d6ec663fa43e8a4bbb23bf8982d72216267b6b90af8cd  001.BIN
11bba03adfbad141c16543f1f4b1cd71789a1ae96668498eddfcfcd943dcfd5d  001.tlog
bb7c4e1a5f03c92d5c687c9a028953af754d12da7f8576f4b92c5dd9e7bab613  001.tlog.raw
```

`001.BIN` is an ArduPilot DataFlash log. Its messages start with the two-byte header `0xA3 0x95`
followed by a message type; the length of every message is defined by the FMT messages at the
start of the file. That is the structure my parser walks.

## 2. The Windows side: how the logs got there

Why this step: Q1 and Q2 come from the download, and Q6 from a note, so all three are Windows
forensics, not flight forensics.

The PowerShell history is plain text and is the fastest win:

```
$ cat AppData/Roaming/Microsoft/Windows/PowerShell/PSReadLine/ConsoleHost_history.txt
cd ~
Test-NetConnection 192.168.204.151 -Port 8000
pwd
cd .\Documents\
pwd
certutil -urlcache -split -f "http://192.168.204.151:8000/flyWithMe.zip" "C:\Users\dudeh\Documents"
certutil -urlcache -split -f "http://192.168.204.151:8000/flyWithMe.zip" "C:\Users\dudeh\Documents"
certutil -urlcache -split -f "http://192.168.204.151:8000/flyWithMe.zip" "C:\Users\dudeh\Documents\flyWithMe.zip"
pwd
Get-Item "C:\Users\dudeh\Documents\flyWithMe.zip"
```

So the operator first checked reachability of `192.168.204.151:8000` with `Test-NetConnection`,
then pulled `flyWithMe.zip` from `http://192.168.204.151:8000/flyWithMe.zip` with `certutil`.
That gives Q2 its URL almost for free - but the hash turns out to be subtle (section 4.1).

The original analysis also recorded the URL in the WebCache ESE database (see the extracted fragment in `evidence/webcache_url.txt`; the database itself is not included):

```
$ strings -el AppData/Local/Microsoft/Windows/WebCache/WebCacheV01.dat | grep flyWithMe
http://192.168.204.151:8000/flyWithMe.zip
flyWithMe[1].zip
```

Why this step ends at the flag: the URL string is the input of Q2.

### 2.1 When the zip was created: NTFS INDX

The profile has no `$MFT`, so the "date created" of `flyWithMe.zip` has to come from the directory
index. NTFS keeps, for every directory, an index of its entries that ends up on disk as the
`$I30` attribute; a profile collection ships a standalone copy of the block
(`Downloads/$I30`, 4096 bytes here). The block is one INDX record: signature `INDX`, a fixup
(update-sequencing) array, an INDEX_HEADER, then a chain of INDEX_ENTRY records. In a directory
index the key of every entry is the FILE_NAME value itself - first the parent file reference, then
four FILETIMEs (created / modified / mft-changed / accessed) in 100 ns units since 1601-01-01, then
the name length and namespace, then the name as UTF-16-LE.

`scripts/indx_creation.py` walks these real structures (applies the fixup, reads the
INDEX_HEADER, follows the entry chain and decodes each FILE_NAME), so the timestamp-to-name mapping
is exact, not a pointer/heuristic:

```
$ python3 scripts/indx_creation.py assets/Downloads_i30.bin
name                     ns  created                      modified                     mft
desktop.ini               3  2026-12-05 08:00:46.135371   2026-12-05 08:00:46.139388   2026-12-05 08:00:46.139388
flyWithMe                 1  2026-12-04 19:57:39.547211   2026-12-04 19:57:39.585843   2026-12-04 19:57:39.765723
flyWithMe.zip             1  2026-12-04 19:54:23.975286   2026-12-04 19:54:23.975286   2026-12-04 19:57:11.653368
FLYWIT~1                  2  2026-12-04 19:57:39.547211   2026-12-04 19:57:39.585843   2026-12-04 19:57:39.765723
FLYWIT~1.ZIP              2  2026-12-04 19:54:23.975286   2026-12-04 19:54:23.975286   2026-12-04 19:57:11.653368
```

An independent check confirmed the two offsets in the raw block: the `flyWithMe.zip` name starts at
`0x162` and its created time is `2026-12-04 19:54:23.975286`; the `flyWithMe` name starts at `0xFA`
and its created time is `2026-12-04 19:57:39.547211`. These are two different objects - the
directory `flyWithMe` (ns 1, where the logs were unpacked afterwards) and the file `flyWithMe.zip`
(ns 1, the downloaded archive), each with its 8.3 short name (ns 2). The .zip was created first,
at `19:54:23`; the unpacked folder named `flyWithMe` came a few minutes later, at `19:57:39`.
"The first time the logs were installed" is therefore `2026-12-04 19:54:23`, the creation of the
downloaded archive, and that is the Q1 answer.

Why this step ends at the flag: an exact UTC second that the quiz accepts verbatim.

## 3. The flight side: what the logs say

Why this step: Q3, Q4, Q5 need the flight itself, and the DataFlash log is the ground truth.

### 3.1 Tying log time to UTC

The DataFlash log stores `TimeUS` - microseconds since boot - in every message. That alone is
not a wall clock. Two message types bind it to an absolute clock:

- the `GPS` message (type `0x5F`) carries GPS week and milliseconds of week;
- the `RTC` message (type `0x7A`) carries `Epoch`, a Unix time in microseconds, captured at a
  known `TimeUS`.

The first GPS fix is `week 2447, ms 477386600`, i.e. GPS time `2026-12-04 12:36:26.600000`. GPS
time runs 18 leap seconds ahead of UTC, so UTC at that same instant is `12:36:08.600000`. The first
GPS message arrived at `TimeUS = 113.792798`, so boot (TimeUS 0) is

```
2026-12-04 12:36:08.600000 - 113.792798 s  =  2026-12-04 12:34:14.807202 UTC
```

This is the GPS-derived boot time, and it makes the numbers below match line by line with the
quiz (`scripts/parse_dataflash.py` prints it; note it is computed in pure arithmetic on the
FILETIME/GPS values, so it does not depend on the analyzer's local timezone):

```
$ python3 scripts/parse_dataflash.py 001.BIN
first GPS: TimeUS 113.792798  week 2447 ms 477386600  fix 2026-12-04 12:36:26.600000  (raw GPS time)
UTC (= GPS - 18 s): 2026-12-04 12:36:08.600000
boot UTC (GPS-derived): 2026-12-04 12:34:14.807202
RTC epoch microsec: 1796387768468962 at TimeUS 113642025 -> boot 2026-12-04 12:34:14.826937+00:00 (alternative)
```

The RTC message is the second, slightly different anchor (boot `12:34:14.826937`). The difference
of about 0.02 s matters only for the final transition (section 3.3): the GPS-derived clock is the
one the author used.

### 3.2 Initial coordinates

The `POS` message (type `0x4B`) carries the position as int32 values in 1e-7 degrees. The first
record of the log:

```
$ python3 scripts/parse_dataflash.py 001.BIN | grep -A2 "initial position"
initial position (first POS record):
  TimeUS 113.653  13.0541999, 80.2837001  alt 10.08
  rounded to 2 decimals: 13.05, 80.28
```

That is Chennai, India. Rounded to two decimals the quiz answer is `13.05, 80.28`.

Why this step ends at the flag: Q3 is an exact two-decimal pair.

### 3.3 Mode transitions and the final time

ArduPilot logs every mode change in a `MODE` message (type `0x7B`): the mode number, plus the
reason. The parser prints all of them with the GPS-derived UTC:

```
$ python3 scripts/parse_dataflash.py 001.BIN | sed -n '/MODE records/,/final/p'
MODE records (UTC):
  TimeUS   113.641  2026-12-04 12:36:08.448394  mode 4  num 4  rsn 2
  TimeUS   113.642  2026-12-04 12:36:08.449227  mode 4  num 4  rsn 2
  TimeUS   195.500  2026-12-04 12:37:30.307304  mode 5  num 5  rsn 2
  TimeUS   209.625  2026-12-04 12:37:44.432485  mode 4  num 4  rsn 2
  TimeUS   312.497  2026-12-04 12:39:27.304653  mode 2  num 2  rsn 2
  TimeUS   320.957  2026-12-04 12:39:35.764601  mode 4  num 4  rsn 2
  TimeUS   334.070  2026-12-04 12:39:48.876854  mode 9  num 9  rsn 2
  TimeUS   429.905  2026-12-04 12:41:24.711838  mode 4  num 4  rsn 2
  TimeUS   440.227  2026-12-04 12:41:35.034374  mode 4  num 4  rsn 2
  TimeUS   512.877  2026-12-04 12:42:47.684469  mode 5  num 5  rsn 2
  TimeUS   529.350  2026-12-04 12:43:04.157044  mode 4  num 4  rsn 2
  TimeUS   574.533  2026-12-04 12:43:49.339797  mode 2  num 2  rsn 2
  TimeUS   587.832  2026-12-04 12:44:02.639475  mode 4  num 4  rsn 2
  TimeUS   611.375  2026-12-04 12:44:26.182554  mode 9  num 9  rsn 2

MODE records total: 14
strict mode changes (mode differs from previous record): 11
records after the first record: 13
duplicate records (repeat the current mode): 2
final transition UTC: 2026-12-04 12:44:26.182554
```

The last record is the final transition. On the GPS-derived clock it is `2026-12-04
12:44:26.182554`, which truncates to two decimals as `12:44:26.18` - the value the quiz accepts.
On the RTC clock the same record sits at `12:44:26.202289`, truncated `12:44:26.20`, which is
rejected. The 0.02 s is exactly the boot-time offset from section 3.1, and it is why the official
answer uses the GPS anchor.

Why this step ends at the flag: Q4 is the last line of the MODE table, taken from the GPS clock.

### 3.4 Cross-check with the tlog

The tlog stores every MAVLink packet with an 8-byte big-endian Unix-microsecond timestamp
(`scripts/parse_tlog.py` parses it). The autopilot heartbeat (sysid 1, compid 1) carries the
mode in `custom_mode`; collecting the changes gives a second, independent list:

```
$ python3 scripts/parse_tlog.py 001.tlog | tail -4
2026-12-04 12:43:04.617092 custom_mode 4
2026-12-04 12:43:49.905788 custom_mode 2
2026-12-04 12:44:03.309876 custom_mode 4
2026-12-04 12:44:26.908960 custom_mode 9
autopilot mode transitions: 12
```

The last change here is `12:44:26.909` vs `12:44:26.183` in the BIN - about 0.7 s drift between
the ground station clock and the simulated autopilot. This is only a cross-check for Q4; the
tlog's own transition count (12) differs from the BIN's, which is the subject of the next section.

## 4. The three answers that depend on the author's counting

Why this step: Q2, Q5 and, partly, Q4 are not "read a number from the log" - they depend on how
the challenge author produced the answer.

### 4.1 The MD5 of the URL is UTF-16-LE

The obvious computation gives the wrong answer:

```
$ python3 -c "import hashlib; print(hashlib.md5(b'http://192.168.204.151:8000/flyWithMe.zip').hexdigest().upper())"
3E9647C13E6B015D07BB9FCB979AA11E
```

The original solve notes report that the quiz rejects this hash. Encoding the URL as UTF-16-LE
reproduces the accepted digest; the exact implementation of the organizer’s checker is not available:

```
$ python3 scripts/md5_url.py
MD5 of ASCII URL   : 3E9647C13E6B015D07BB9FCB979AA11E
MD5 UTF-16-LE (hit): 339F72D1185C8A1596E475BDB48C4E60
```

`339F72D1185C8A1596E475BDB48C4E60` is accepted.

Why this step ends at the flag: Q2 hash only matches in the encoding the artefact actually uses.

### 4.2 How many mode transitions?

There are four plausible counts, and they mean different things:

```
14  MODE records in the DataFlash log (every row in section 3.3)
11  strict mode changes (MODE records whose mode differs from the previous record)
13  MODE records after the first one (the first row is the mode at arming, not a change)
12  MAVLink custom_mode transitions reported by the tlog
```

Strictly, 11 records change the mode; the tlog sees 12 transitions because its first heartbeat
already carries the current mode, so the initial row is cut off there; "records after the first"
gives 13. The quiz accepts 13, i.e. the DataFlash count minus the first row. The exact way the
organizers reached 13 is an assumption on my side - 13 is what the platform accepts, and 11/12 are
each rejected. Since the quiz is remote and only says Correct or Wrong, iterating these few
plausible counts is the honest way to settle an ambiguity like this.

Why this step ends at the flag: Q5 is an integer, and the quiz itself confirms which counter is
the right one.

### 4.3 The interrupted note

The Windows 11 Notepad stores each open tab as a binary blob in
`LocalState\TabState\<guid>.bin`; the text sits inside as UTF-16-LE. The note is cut off mid-way
- "Final landing confirmation awaited" - which matches the question's wording ("interrupted
midway"):

```
$ python3 scripts/notepad_note.py assets/notepad_tabstate.bin
...
Drone Telemetry Configuration:
Vehicle: DR-204
Mission: SpeedRun
Communication protocol: MAVLink 2
SERIAL1_PROTOCOL: 2
SERIAL1_BAUD: 57
Telemetry stream rates:
SR1_POSITION: Enabled
Ground Station Details:
IP Address: 192.168.56.110
Port: 14550
Connection Status: Pending
Final landing confirmation awaited.
```

Answer: `192.168.56.110:14550`.

Why this step ends at the flag: Q6 wants exactly the IP:port pair from the note.

## 5. Driving the remote quiz

Why this step: the flag is only returned by the service after all six answers.

The service wraps every question in a proof-of-work (`"Find the remainder of this division:
A % B = ?"`), and the remainder changes on every step. `scripts/answer_remote.py` connects,
picks challenge 3 (Fl!t), solves the PoW before every question, sends the matched answer, and
keeps going:

```
$ python3 scripts/answer_remote.py <host> <port>
>>> When was the first time when the logs were first installed? => 2026-12-04 19:54:23
>>> What is the MD5 of the URL using which the .zip file has been downloaded? => 339F72...
...
FLAG: ['bi0sctf{...}']
```

The original solve notes report that all six answers were accepted and the service returned the flag.
The transcript was not preserved. The output above is an illustrative reconstruction, not an archived
session log; no live service was contacted during the independent review.

## 6. Dead ends

- **Zip timestamp = download time (wrong).** The `mtime` of `flyWithMe.zip` in the archive is
  what the zip stores, not necessarily the NTFS creation time. Only the `$I30` creation time is
  the true "first installed" moment, and the quiz confirms it.
- **Reading INDX by nearest strings (wrong).** The first pass paired FILETIMEs with the closest
  UTF-16 name and read the result as "two generations of the .zip". Parsing the real entry chain
  showed they are the directory `flyWithMe` and the file `flyWithMe.zip` - different objects.
- **ASCII MD5 (wrong).** `3E9647...` was my first guess for Q2; the quiz rejected it and pointed
  to the UTF-16-LE variant.
- **RTC clock for the final transition (wrong).** `12:44:26.20` was rejected; the accepted
  `.18` shows the author used the GPS-derived anchor.
- **Counts 11 and 12 (wrong).** Both a strict change count of the BIN and the tlog transition
  count were rejected; the quiz insisted on 13.

## 7. One-paragraph version

The logs got to the machine through a `certutil` download from an internal HTTP server; the NTFS
index dates the arrival at `2026-12-04 19:54:23`, and the same URL hashed as the database stores
it (UTF-16-LE) is the MD5 the quiz wants. Inside the DataFlash log, the GPS anchor (GPS time minus
18 leap seconds) ties the simulation clock to UTC: the flight starts at Chennai (`13.05, 80.28`),
wanders through 14 MODE records (13 counted after the first), and the last one, on the GPS clock,
is `12:44:26.18`; the interrupted Notepad note yields the ground station `192.168.56.110:14550`.
Answering all of those through the PoW wrapper returns `bi0sctf{...}`.

## 8. Lessons learned

- Windows forensics on a profile without `$MFT` still works: the `$I30` copies carry creation
  FILETIMEs, and the real entry chain gives an exact name-to-time mapping.
- When an artefact's string is hashed, hash it the way the artefact stores it - UTF-16-LE here,
  not the terminal's ASCII.
- A DataFlash log and its tlog run on two different clocks; when a quiz asks for "the UTC
  timestamp", be ready to try both anchors and let the quiz decide.
- Deriving absolute time from GPS needs the leap-second offset applied on top of the raw GPS
  clock, and doing it in pure arithmetic keeps the result free of the local timezone.
- The remote quiz is a fine oracle for small ambiguities (the transition count and the hundredth
  of a second) - iterate the few plausible values instead of guessing once.
## Independent verification

All five offline scripts were rerun against the included artifacts. The INDX, DataFlash, MAVLink and Notepad output matched the corresponding evidence files exactly. The URL MD5 was independently reproduced. Both flight log SHA-256 hashes matched the values above. DataFlash output was identical under UTC, Europe/Berlin, Asia/Kolkata and America/New_York. All six Python scripts compiled. The remote quiz and WebCache database were not independently re-tested.

**Repository note:** the two flight logs `assets/001.BIN` and `assets/001.tlog` are zero-byte placeholders in GitHub; the original logs were used for the recorded verification. Replace the placeholders with the original handout files before rerunning the flight-log parsers.
