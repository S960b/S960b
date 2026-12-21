# Real Mario: the path to the solution

[Overview](README.md) | [Solution](solve.md) | [Русский](technical.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Real%20Mario-27) | [Tournament](../../README.md)

**Source clarification:** the visual PDF describes the initial five-byte decoy `Mario.exe`, while the technical archive records the 51,712-byte generated game. These are different stages, not necessarily different versions of the challenge.

## 0. The whole plan

Why this section: so the reader sees the chain down to the details and understands why every next
step is needed.

Given: an archive `real-mario.zip` (11,087,104 bytes) with two files, `challenge.exe` (23,301,120
bytes) and `Mario.exe` (51,712 bytes). The text of the task says nothing beyond the archive: find
the flag.

Goal: get the flag that the game prints after its checks.

The plan came out like this:

1. Fix the input files and their hashes and see what `challenge.exe` does with different lines.
2. Find the 32-hex Stage 1 Key that `challenge.exe` accepts and prove that it produces the real
   51,712-byte PE.
3. Inspect `Mario.exe`: .NET metadata, strings, methods and the 16-bit DOS part in the MZ stub.
4. Reverse the `Unlock Ping-Pong Warp` dialog and the 64-byte blob it checks.
5. Emulate the DOS part in Unicorn to get the 16-hex DOS Win Token.
6. Decode the obfuscated field tables of level 37 and level 11 and work out their rules.
7. Replay the state chain in a C# reflection harness and obtain the 32-hex DOS TOKEN.
8. Emulate the final DOS check `0x683` with the DOS TOKEN and read the flag.

## 1. What is given

Why this step: to pin down the input files and their hashes, so every later number belongs to a
verified copy.

```
$ unzip -l real-mario.zip
  Length      Date    Time    Name
---------  ---------- -----   ----
 23301120  2026-01-01 00:00   challenge.exe
    51712  2026-12-20 01:34   Mario.exe
---------                     -------
 23352832                     2 files

$ sha256sum challenge.exe Mario.exe
d298e10aa1ba8f23db1f9ee97ae8ee845d79852eb62a6dbe5486badc7f63196f  challenge.exe
709a943395ddd2fae89b042d7de23587efbb458927ab2d895c4d44b28ce81604  Mario.exe
```

`challenge.exe` is a PE64 binary of 23,301,120 bytes. `Mario.exe` is a PE32 file of 51,712 bytes.
It is included in `assets/Mario.exe` (the 23 MB generator is not copied because of its size; see
`README.md`). Its SHA-256 is `709a943395ddd2fae89b042d7de23587efbb458927ab2d895c4d44b28ce81604`, and
every offset and field number in this writeup belongs to exactly this file.

A quick look at the headers explains why the file is unusual:

```
e_lfanew = 0x1940
machine = 0x14c (PE32)
.NET metadata: 25 types, 51 methods, 90 FieldRVA rows
```

The PE header starts only at `0x1940`, and the range `0x40..0x1940` (6400 bytes) is not padding: it
is a complete 16-bit DOS program. So the same 51 KB file is a .NET WinForms platformer under
Windows and a text-mode DOS game under DOSBox.

The WinForms screen has a status line like `MARIO 009100 COINS x09 LVL 37 TIME 350 LIVES 3 | OBJ
C:9/9 E:FF/FF`, and pressing `K` opens the window `Unlock Ping-Pong Warp` with two fields:

- `Stage 1 Key (or key:win_tok):`
- `DOS Win Token (16 hex from DOS Stage 2):`

Useful user strings in the assembly confirm the whole route:

```
Mario Level {0:D2}
Mario Level {0:D2} [WARP UNLOCKED]
Unlock Ping-Pong Warp
Stage 1 Key (or key:win_tok):
DOS Win Token (16 hex from DOS Stage 2):
Mario Level {0:D2} [WARP STAGE 1]
Mario Level {0:D2} [WARP STAGE 2]
COURSE CLEAR! LEVEL {0:D2}
```

The types are named `GameMode`, `ScreenState`, `Enemy`, `PowerUp`, `FloatingText`, `Particle`, the
main form `_x83b0fe._x3cd509` and the static storage `_x83b0fe._x875b1c`. There are 51 methods:
`OnGameTick`, `HitBlockFromBelow`, `GetTile`, `DrawHud`, `DrawEndOverlay`, plus obfuscated helpers
such as `_xfcff3a` (method 14, warp unlock), `_x26f4c7` (method 11, blob decrypt) and `_xbccdaf`
(method 36, finish check). The field numbers in the rest of the text are metadata row IDs
(`FieldDef` RID), which is how the harness addresses them through reflection.

## 2. challenge.exe: decoys and the Stage 1 Key

Why this step: the archive generator is the first filter. It creates `Mario.exe` from one input
line, and the output size tells at once whether the line is right.

`challenge.exe` prints `> `, reads one line and writes `Mario.exe` into the current directory. It
is a PE64 binary protected by an obfuscated virtual machine; reversing its check gave the valid
32-hex string `a9f597a8c6860148b74406034b152096`. The black-box check is short and shows the
difference between the decoys and the real build:

```
$ python3 scripts/01_probe_challenge.py /path/to/challenge.exe
wrong    rc=0 Mario.exe=5 bytes stub sha256=e647a1ad81540b0c4e11048cba1eeae8a9993052a1186a6dd9acf575c834ba83
         content: b'flag2'
stage1   rc=0 Mario.exe=51712 bytes PE32 sha256=709a943395ddd2fae89b042d7de23587efbb458927ab2d895c4d44b28ce81604
```

Any other line produces a 5-6 byte stub with text `flagN` (`flag5`, `flag13`, `flag15`, `flag26`,
...). Those are not flags and not even PE files: the game simply does not exist until the Stage 1
Key is supplied. There are up to 38 such decoys, but only one input creates the real 51,712-byte
build.

## 3. What Mario.exe is: a .NET game and a DOS game in one file

Why this step: to know where the logic can live before spending time on disassembly.

The .NET part is a WinForms game: 40 level tables, level 24 is playable immediately, the hidden
warp starts after the `K` dialog is unlocked. The GUI has normal platformer logic, block hits,
power-ups, enemies, coins, a flagpole and `COURSE CLEAR` overlays.

The DOS part is the MZ stub of the PE. It is visible in DOSBox: start the same `Mario.exe` (or the
copy `MARIOBP.EXE` used in the DOSBox config) and the screen shows:

```
MARIO LEVEL 24   | SCORE:00000 | COINS:00 | LIVES:3
A/D:Move W/SPC:Jump T:Token R:Reset ESC:Quit
```

![DOS part at the start of level 24](assets/dos_start_level24.png)

Inside the 51,712 bytes there is no literal flag: a search for `flag{` and for the body fragments
returns zero matches. The real check lives in the 16-bit code and produces the result only at
runtime, so static string search cannot help.

## 4. Unlock Ping-Pong Warp: the dialog and the 64-byte blob

Why this step: level 24 alone never opens level 37. The `K` dialog is the only bridge, and it has
two inputs, so we need to understand exactly what it checks.

The dialog contains two fields, `Stage 1 Key (or key:win_tok):` and `DOS Win Token (16 hex from DOS
Stage 2):`; the first field also accepts a single string `key:token`. Method 14 (`_xfcff3a`, RID 14)
returns `true` only for one pair and then sets the warp flag. The data it checks is a 64-byte blob
in the static storage `_x875b1c` (field RID 120):

```
c5775716cdf3e901ed5218baf44d2bc78d8808b3ddb4e4c6d4b7b1cc39ab743c44
9b0271ad382c197c2da61c908a531ed30b69fc3e746a973e468e30b70650fa
```

The blob is `iv[16] || AES-CTR ciphertext[32] || HMAC-SHA256 tag[16]`. The key derivation uses
both fields:

```
h    = SHA256(key + ":" + token.lower())
kenc = SHA256(b"WIN_ENC:" + h)
kmac = SHA256(b"WIN_MAC:" + h)
tag  = HMAC-SHA256(kmac, iv || ciphertext)[:16]
```

If the MAC matches, the 32-byte ciphertext is decrypted with AES-CTR using a 128-bit big-endian
counter that starts at `int.from_bytes(iv, "big")`. The script
`scripts/02_decrypt_warp_blob.py` repeats the check and the decryption:

```
$ python3 scripts/02_decrypt_warp_blob.py
key                   a9f597a8c6860148b74406034b152096
token                 a9fd0a7f8b5304fc
HMAC-SHA256[:16]      d30b69fc3e746a973e468e30b70650fa
stored tag            d30b69fc3e746a973e468e30b70650fa
MAC valid             True
plaintext (32 bytes)  57160a002501ff09e49d0eff219aea8f2c72090a27a20fb038000d0900000000
  W (marker)           87
  F77                  22
  F78                  10
  F79                  0
  F80 (level)          37
  reqBig               1
  F82 (enemy mask)     255
  F83 (coins)          9
  F84 (min column)     56
  F85                  0
  F86 (power-up col)   13
  F87 (power-up row)   9
  F96 (seed)           e49d0eff219aea8f2c72090a27a20fb0
  tail                 00000000
matches expected STAGE 1 config: True
```

The plaintext is the WARP STAGE 1 configuration. Byte 0 is the marker `'W'` (`0x57`, 87), byte 4
is level 37, byte 5 requires the big state, byte 6 is the enemy mask `0xFF`, byte 7 is 9 coins,
bytes 8-23 are the seed `F96`, byte 24 is the minimum column 56, and bytes 26-27 are the power-up
block `(13, 9)`. The Stage 1 Key is correct, so the only unknown left is the 16-hex DOS Win Token.

If we pass a real DOSBox token, for example `43e7811fccc1abaa`, the same script reports
`MAC valid False`: the stored tag is `d30b69fc3e746a973e468e30b70650fa` while the computed one is
`5c10b3fd9c399c72f8d97bc23756d42a`. Therefore the DOS token has to be computed exactly.

With the correct pair the unlock returns `true`; the title changes to `Mario Level 24 [WARP
UNLOCKED]`. On level 24 we take the mushroom, reach the warp point in column 22, row 10 and press
`S` or the down arrow. The game loads level 37 with the title `Mario Level 37 [WARP STAGE 1]`.

![WinForms level 24 after COURSE CLEAR](assets/winforms_level24_clear.jpg)

## 5. DOS part and the DOS Win Token

Why this step: the WinForms dialog needs a 16-hex token that the DOS part shows after completing
its own level. The real game runs in DOSBox, but the token value can be obtained offline by
emulating the 16-bit checks.

In DOSBox the DOS part shows level 24 with 14 coins and 8 enemies. The finish condition requires
three stages of progress, 14 coins in a fixed order (row 11, columns 40-46, then row 8, columns
76-82), 8 killed enemies and a flagpole height no greater than 240. After the finish the lower right
corner shows a `WIN:` line with 16 hex chars. Real attempts gave different values:

- `WIN:43e7811fccc1abaa` after a score of 5800 with 14 coins;
- `WIN:anb6d6b10b07f62f` after a score of 9650 with 21 coins;
- `WIN:13245a72d706cb27` after a score of 7500 with 21 coins.

![DOS run with WIN:43e7811fccc1abaa](assets/dos_level24_win_43e7811fccc1abaa.png)
![DOS COURSE CLEAR followed by You failed](assets/dos_course_clear_failed.png)
![DOS run with WIN:anb6d6b10b07f62f](assets/dos_level24_win_anb6d6b10b07f62f.png)
![DOS run with WIN:13245a72d706cb27](assets/dos_level24_win_13245a72d706cb27.png)

All three fail the HMAC check in section 4. The reason is that `WIN:` is a digest of the current
state, not a fixed secret. The accepted token appears only when the DOS progress matches the
expected sequence exactly.

I mapped the 16-bit stub (file offsets `0x40..0x1940`, 6400 bytes) at address 0 in Unicorn and ran
its internal routines by their addresses. The setup in `scripts/04_emu_dos_check.py`:

- CS = DS = ES = SS = 0, stack at `0xF000` with both a `HLT` sentinel at `0x8000`;
- the INT 1/INT 3 anti-emulation pair in the stub has the net effect `mov word [0x267e], 0x9dff`
  (the patch `c7 06 7e 26 ff 9d c3` is written at `0x301`);
- the 14 coins are fed through the two coin routines `0x4cd` and `0x545` for `(row 11, col 40..46)`
  and `(row 8, col 76..82)`, with the counter at `0x18d3`;
- the 8 enemies are fed through `0xf18` from the table at DS:`0x1976` + 8 bytes per enemy;
- the stage fields are set: `[0x2703] = 14`, `[0x2704] = 16`, `[0x2702] = 1`, `[0x2705] = 1`.

After this sequence the string buffer at `0x2690` contains:

```
WIN:a9fd0a7f8b5304fc
```

So the correct **DOS Win Token** is `a9fd0a7f8b5304fc`. In the DOS game the `T` key opens the input
field `TOKEN (32 hex): ` which is used later for the second token, the DOS TOKEN.

With `Stage 1 Key = a9f597a8c6860148b74406034b152096` and `DOS Win Token = a9fd0a7f8b5304fc` the
dialog's HMAC is valid and the game is unlocked (section 4).

## 6. Static level tables and WARP STAGE 1 (level 37)

Why this step: the unlocked warp explains the rules only partially. To pass level 37 we need the
coin positions, the enemy count and the power-up coordinates, and they are stored in the
obfuscated FieldRVA tables of `Mario.exe`.

The level tables are arrays in the .NET FieldRVA data, XOR-obfuscated by the level index `idx =
level - 1`. For level 37 `idx = 36`. The map table is field RID `143 + idx`, the metadata table is
field RID `183 + idx`. The decoding formulas (from methods 22 and 23) are:

```
map[i]  = raw[i] ^ 0x18 ^ ((idx*55 + i*29) & 0xff)     // field 143 + idx
meta[i] = raw[i] ^ 0x18 ^ ((idx*91 + i*41) & 0xff)     // field 183 + idx
```

`scripts/05_decode_levels.py` decodes both levels:

```
$ python3 scripts/05_decode_levels.py assets/Mario.exe 37 11
=== level 37 (idx 36) ===
map: 120 bytes
meta: 8 bytes, list [28, 47, 64, 78, 88, 92, 100, 106]
ops:
  (1, 1, 0, 13, 139, 14)
  (5, 11, 13, 9)
  (1, 0, 21, 13, 23, 14)
  (1, 7, 21, 8, 23, 8)
  (1, 0, 38, 13, 40, 14)
  (1, 7, 38, 7, 40, 7)
  (1, 0, 54, 13, 56, 14)
  (1, 7, 54, 7, 56, 7)
  (1, 0, 71, 13, 72, 14)
  (1, 7, 71, 6, 72, 6)
  (1, 2, 104, 9, 110, 9)
  (5, 11, 107, 9)
  ...
```

The map bytecode uses opcode `1` for rectangles (`ch, x1, y1, x2, y2`), opcode `5` for single tiles
(`ch, x, y`), opcodes `2/3/4` for entity and decoration records, and `255` as the end marker. The
stored y coordinates are biased by +7. The key objects of level 37 are:

- 9 correct coins: row 8 columns 21-23, row 7 columns 38-40 and row 7 columns 54-56. There is also
  a pair of extra coins at row 6, columns 71-72; those must not be taken.
- a block `M` at column 13, row 9 (near the start) and another `M` at column 107, row 9 (near the
  castle);
- 8 enemies (the enemy mask is `0xFF`);
- the warp/exit area and the castle at the right end.

The rules of the finish check (method 36, `_xbccdaf`) follow from the fields and the tables:

1. 9 coins in the right order, so the visible counter is `C:9/9` and the hidden counter `F103` is 0.
   Extra coins go to `F103`; seeing `COINS x23` while `C:9/9` means 14 extra coins were taken.
2. All 8 enemies killed (`E:FF/FF`, `F105 = 0xFF`).
3. The last taken power-up is from block `(13, 9)` (`F106 = 13`, `F107 = 9`) and the player is big.
4. The flagpole is touched. Then CLR1 runs and loads WARP STAGE 2.

The last taken power-up is tracked by `F106/F107`. That is why the second `M` block at `(107, 9)`
is a trap: taking it after the first one overwrites the coordinates to `107/9` and the finish
becomes a normal `COURSE CLEAR` even with 9 coins and 8 enemies killed.

This also explains the failed attempts on the screenshots. The score at the finish is computed as
time bonus (`TIME * 10`) plus 200 per coin, 100 per enemy, 1000 for the flagpole and 1000 per
mushroom. On the screenshot with `FINAL SCORE: 9100` and `TIME: 350`, the pre-finish part is
`9100 - 350*10 = 5600 = 9*200 + 8*100 + 1000 + 2*1000`, so two mushrooms were taken; the second one
at `(107, 9)` overwrote the last power-up position.

![WARP STAGE 1 attempt: score 10080, COINS x11](assets/warp_stage1_10080.png)
![WARP STAGE 1 attempt: score 9100, COINS x09, TIME 350](assets/warp_stage1_9100.png)
![WARP STAGE 1 attempt: score 9170, COINS x09, TIME 357](assets/warp_stage1_9170.png)

To prove the chain without playing the level by hand I built a C# reflection harness,
`scripts/03_real_mario_solver.cs`. It loads `Mario.exe` as an assembly, instantiates
`_x83b0fe._x3cd509`, unlocks the warp with the two codes and calls the internal methods with the
correct state. Build and run with the 32-bit .NET Framework compiler:

```
$ C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe /nologo /platform:x86 /out:RealMarioSolver.exe scripts/03_real_mario_solver.cs
$ RealMarioSolver.exe assets\Mario.exe 3
MD14=True
F74=24 F75=0 F76=True F94=True
F99unlock=6e158461da6d4ce8e467f17be9be534c7be0dfd373e18f61b2d198971c374d8e
...
loaded level 37 map=120
F101=9 F102=9 F103=0
F100=98a5ae8a98bb58e359da6aebccb9a825c2ba9fca85e7d40b0d8521aebe9d836b
F99clr1=f1c59f177a3cb08dd99ba4771e42cff73435b01ac892f0060e2b9f6c2dd2b5ad
payload=580bff0121d80beef55c92f48901a44a45436d0f0b5c011a0700000000000000
STAGE2 level=11 F88=255 F89=11 F90=92 F91=1 F92=26 F93=7 reqBig2=True
F99s2init=6be28cc08b9f2cdacd87256b53a2d89691a4cf042c556a58616d0272d95ee54d
```

After CLR1 the finish method calls the decrypt method 11, which returns the 32-byte STAGE 2
payload. Its layout is:

```
58 0b ff 01 21 d8 0b ee f5 5c 92 f4 89 01 a4 4a 45 43 6d 0f 0b 5c 01 1a 07 00 00 00 00 00 00 00
^  ^  ^  ^  ^------------------16 bytes F97----------------^  ^  ^  ^  ^  ^
|  |  |  |                                                    |  |  |  |  power-up row 7
|  |  |  |                                                    |  |  |  power-up column 26
|  |  |  |                                                    |  |  rule flag 1
|  |  |  |                                                    |  minimum column 92
|  |  |  |                                                    required coins 11
|  |  |  required big 1
|  |  enemy mask 255
|  level 11
marker 'X' (0x58)
```

The chain is continued with `F97 = 21d80beef55c92f48901a44a45436d0f`:
`F99s2 = SHA256(F99clr1 || F97) = 6be28cc08b9f2cdacd87256b53a2d89691a4cf042c556a58616d0272d95ee54d`.

## 7. WARP STAGE 2 (level 11) and the DOS TOKEN

Why this step: level 11 is the last Windows stage and its finish output is the 32-hex token that
the DOS part expects.

Level 11 (`idx = 10`) decodes with the same formulas:

```
=== level 11 (idx 10) ===
map: 216 bytes
meta: 8 bytes, list [14, 14, 15, 15, 113, 114, 115, 116]
ops:
  ...
  (1, 7, 15, 7, 19, 7)
  (1, 6, 26, 12, 26, 14)
  (5, 11, 26, 7)
  (1, 7, 34, 7, 39, 7)
  (1, 7, 54, 5, 58, 5)
  (5, 11, 76, 3)
  (1, 7, 92, 6, 98, 6)
  (1, 7, 111, 7, 114, 7)
  ...
```

The metadata list gives the enemy columns: 14, 14, 15, 15, 113, 114, 115, 116 (8 enemies). The
rules of level 11 are set by the STAGE 2 payload:

- 11 coins with `column >= 92` (`F89 = 11`, `F90 = 92`, `F91 = 1`): row 6, columns 92-98 (7 coins)
  and row 7, columns 111-114 (4 coins);
- the other coin groups - row 5 columns 54-58, row 7 columns 15-19 and row 7 columns 34-39 - must
  not be taken;
- the power-up is taken only from the block `M` at `(26, 7)`; the block at `(76, 3)` must not be
  touched;
- 8 enemies killed, big state, flagpole touched.

The same C# harness in mode 3 sets the second-stage state, feeds the 11 correct coins and the 8
enemies, sets the power-up `(26, 7)` and the big state, and calls the finish method:

```
S2 F101=11 F102=11 F103=0
S2 F100=6692064f12ca46a8473c8ab38f127f4fc1e64341c2f650d1c83fdaf8195a0d79
F99final=f858a422b5bbe42f873b07a0a1b8cd3bcac36f0bfa5fce136a5e8a70b2ca28d4
TOKEN_FULL=c0a61437ecfb8eb48f3de667b87f7fc3415383edabe7c6fc1d7d15c764b6229d
DOS TOKEN: c0a61437ecfb8eb48f3de667b87f7fc3
```

The DOS TOKEN is the first 16 bytes of the hash:

```
F98 = c93b6e4100b94473c9fa75ee5cde2bc599e127c68c34f23971d5f03c94066f79
SHA256(F98 || F99final) =
c0a61437ecfb8eb48f3de667b87f7fc3415383edabe7c6fc1d7d15c764b6229d
DOS TOKEN = c0a61437ecfb8eb48f3de667b87f7fc3
```

`scripts/06_verify_token.py` recomputes both hash relations without the harness:

```
$ python3 scripts/06_verify_token.py
F99 after STG2 init : 6be28cc08b9f2cdacd87256b53a2d89691a4cf042c556a58616d0272d95ee54d
expected            : 6be28cc08b9f2cdacd87256b53a2d89691a4cf042c556a58616d0272d95ee54d match: True
full token hash     : c0a61437ecfb8eb48f3de667b87f7fc3415383edabe7c6fc1d7d15c764b6229d
DOS TOKEN (32 hex)  : c0a61437ecfb8eb48f3de667b87f7fc3
```

I did not finish level 11 in the GUI by hand; the state machine was replayed by the reflection
harness with the exact coin and power-up coordinates from the tables.

## 8. Final: DOS TOKEN, check 0x683 and the flag

Why this step: `DOS TOKEN` is not the flag yet. It is the 16-byte value (32 hex chars) that must be
entered in the DOS part, and only the 16-bit check turns it into the answer.

In DOSBox the `T` key opens `TOKEN (32 hex): `; the token can also be passed as the command-line
argument of the DOS executable. Paste `c0a61437ecfb8eb48f3de667b87f7fc3`, then complete the DOS
stage: 3 progress stages, 14 coins (row 11 columns 40-46, then row 8 columns 76-82), 8 enemies,
height at the finish `<= 240`, and progress bits `7`.

The final check is subroutine `0x683`. It reads:

- progress byte `[0x2701] == 3`, finish flag `[0x18ea] == 1`, token flag `[0x18da] == 1`;
- height word `[0x2709] <= 240`, progress mask `word [0x18db] & 7 == 7`;
- the 16 token bytes at `0x265e` (the 32 hex chars are decoded into bytes there).

The result string is written to `0x2957`. The same emulator from section 5, with the token inserted
at `0x265e`, gives:

```
$ python3 scripts/04_emu_dos_check.py assets/Mario.exe
DOS TOKEN  token=c0a61437ecfb8eb48f3de667b87f7fc3
  WIN after stages : WIN:a9fd0a7f8b5304fc
  result at 0x2957 : flag{p1n...1p3}
old key    token=a9f597a8c6860148b74406034b152096
  WIN after stages : WIN:a9fd0a7f8b5304fc
  result at 0x2957 : You failed
```

With `--full` the script prints the unmasked string; the repository keeps the mask `flag{p1n...1p3}`
and does not store the full value. The recovered flag was accepted on the platform.

## 9. What did not work and why

- Treating `flagN` files from `challenge.exe` as flags. Wrong inputs give 5-6 byte files with
  `flag5`, `flag13`, `flag15`, `flag26`; only the Stage 1 Key produces the real 51,712-byte PE.
- Searching for a literal flag in `Mario.exe`. There are zero occurrences of `flag{` and body
  fragments; the check is in the 16-bit DOS code and writes the result at runtime.
- Using a `WIN:` token from a real DOSBox run (`43e7811fccc1abaa`, `anb6d6b10b07f62f`,
  `13245a72d706cb27`). All fail the blob's HMAC: the stored tag is
  `d30b69fc3e746a973e468e30b70650fa`, while the computed one for `43e7811fccc1abaa` is
  `5c10b3fd9c399c72f8d97bc23756d42a`. The accepted token `a9fd0a7f8b5304fc` comes from the exact
  emulated progress sequence.
- Taking extra coins on level 37. The HUD shows `C:9/9` while `COINS x23`; the extra 14 coins go
  to `F103`, which must be zero, so the finish stays a normal `COURSE CLEAR`.
- Taking the second mushroom at `(107, 9)` on level 37. It overwrites the last power-up position
  `F106/F107` with `107/9`, and the rule `F106 = 13, F107 = 9` fails. This is why the runs with
  scores 10080, 10360, 14010, 9100 (TIME 350) and 9170 (TIME 357) did not open the warp: the
  arithmetic `9100 - 350*10 = 5600 = 9*200 + 8*100 + 1000 + 2*1000` shows two mushrooms were taken.
- Taking the wrong power-up on level 11 (`(76, 3)`) instead of `(26, 7)`.
- Entering the old Stage 1 Key as the DOS TOKEN. Check `0x683` then prints `You failed`.
- Relying on manual play for level 11. The reflection harness replayed the same internal methods
  and state checks, which was faster and gave the exact hash chain.

## 10. In one paragraph

The archive contains a 23 MB generator `challenge.exe` and a 51 KB game `Mario.exe`. Wrong lines in
the generator produce `flagN` stubs; the line `a9f597a8c6860148b74406034b152096` creates the real
PE32, which is both a .NET WinForms platformer and a 16-bit DOS game in its MZ stub. Pressing `K`
opens `Unlock Ping-Pong Warp`, which checks a 64-byte blob: `HMAC-SHA256` then `AES-CTR` with keys
derived from `SHA256(key + ":" + token.lower())`. Emulating the DOS stub in Unicorn with the right
progress sequence gave the DOS Win Token `a9fd0a7f8b5304fc`; with it the blob decrypts to the STAGE
1 config (level 37, 9 coins, power-up `(13, 9)`, seed `F96`). Decoding the XOR-obfuscated FieldRVA
level tables and replaying the state chain in a C# reflection harness gave WARP STAGE 2 (level 11,
11 coins with column `>= 92`, power-up `(26, 7)`) and the 32-hex DOS TOKEN
`c0a61437ecfb8eb48f3de667b87f7fc3`. Subroutine `0x683` of the DOS stub converts this token, with
the DOS progress conditions met, into the flag `flag{p1n...1p3}`, which was accepted on the
platform.

## 11. Conclusions

- One PE can carry two completely different programs: the .NET layer contains the GUI and the
  static tables, while the real flag check lives in the tiny 16-bit MZ stub. Searching strings in
  the .NET metadata is not enough.
- The unlock blob is a compact authenticated container: HMAC catches wrong pairs before any
  decryption, and AES-CTR with the IV as counter gives a deterministic 32-byte config.
- A state hash (`WIN:`) is not a password: it depends on the exact progress sequence. Offline
  emulation of the 16-bit routines gave the accepted value without guessing.
- The score is also a check: `9100` at `TIME 350` decomposes into `9*200 + 8*100 + 1000 + 2*1000`,
  exposing the extra mushroom that broke the transition.
- Level tables are small bytecode programs; once the XOR formula is known, `dnfile` plus a few
  lines of Python reconstruct all rules: coins, enemies and power-up blocks.
- When a state machine is large, a reflection harness that calls the original methods with the
  proper state is more reliable than repeating the logic by hand.
