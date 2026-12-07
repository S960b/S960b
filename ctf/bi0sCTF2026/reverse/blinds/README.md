# Blinds (reverse / Android)

[Русская версия](README.ru.md) | [Challenge](https://ctf.bi0s.in/challenge/35) | [Full solving path](solve.md)



> **Publication note:** `assets/libblinds.so` in GitHub is an empty placeholder because binary transfer is limited. The original file from the archive passed the independent hash checks and all four tests. To reproduce, restore the original library from the archive or extract it from the APK with `python3 scripts/extract_assets.py /path/to/blinds.apk`.

**bi0sCTF 2026 | Reverse Engineering | 100 points | Author: b3ytii**

> Clown blinds, jokers lie, fools follow.

One file was supplied: `blinds.apk` (49,971,311 bytes), an Android application. The flag format is `bi0s{...}`. The challenge deliberately shows several plausible validation paths; the working ones are modified **at runtime**.

## The artifact

- Original APK SHA-256: `7f30e05928f559f4bcde3b28c071c254eda5ac299ae37a40dacfb7ec0acf552c`.
- `classes3.dex` contains the small Java classes `CardLayout`, `KeySchedule`, `ShuffleCore`, `Sealer` and `VaultEngine`.
- `libblinds.so` contains native validation, `JNI_OnLoad` and interposed libc function calls.
- `libfridagadget.config.so` enables the embedded QuickJS script `libfridagadget.script.so`. The 971-byte bytecode names `mix_bytes`, `apply_mask`, and the Android classes it replaces.
- The displayed Java logic recovers a plausible **decoy** with the wrong `bios{...}` prefix. The actual Java path uses the embedded hook and yields one fragment. The native checker, including PLT-interposed `rand`/`random`/`memcmp`, yields the other fragment.
- The two fragments are assembled into the flag; the offline solver performs separate **50/50-byte forward checks** for each path. Submission to the CTF server was not performed as part of this artifact verification.

## Repository files

| Path | Purpose |
| --- | --- |
| `assets/classes3.dex` | Relevant original DEX extracted from the APK (7,232 bytes) |
| `assets/libblinds.so` | Original x86-64 native library from the APK (362,168 bytes) |
| `assets/libfridagadget.script.so` | Original embedded Frida QuickJS bytecode (971 bytes) |
| `assets/libfridagadget.config.so` | Original Frida configuration (135 bytes) |
| `scripts/solve_blinds.py` | Offline inverse transforms and roundtrip verification |
| `scripts/inspect_qjs.py` | Static inspection of QuickJS atoms and bytecode signatures |
| `scripts/extract_assets.py` | Extract only the small needed files from a local APK copy |
| `scripts/test_solver.py` | Four regression tests |
| `evidence/` | Masked solver output and QJS inspection result |
| `solve.md`, `solve.ru.md` | Detailed English and Russian walk-throughs |

The full APK and the large Frida Gadget runtime are **not included**. The four extracted artifacts are sufficient to reproduce the offline solution. No executable APK code is run.

## Reproduction

```sh
python3 scripts/inspect_qjs.py
python3 scripts/solve_blinds.py
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

To extract from your own local copy of the full challenge:

```sh
python3 scripts/extract_assets.py /path/to/blinds.apk
```

The default solver output masks the flag to follow this repository's publication rules. To display the computed result **locally**, run `python3 scripts/solve_blinds.py --reveal`. The source files and committed evidence contain no hard-coded complete flag.
