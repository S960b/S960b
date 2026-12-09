# Chronos (Android / Reverse + Cryptography + VM)

[Russian version](README.ru.md) | [Detailed solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/36)

**bi0sCTF 2026 | Android | 100 points | Solved**

The flag was accepted by the platform: `bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}`.

## Provided materials

An APK application containing a "grimoire", Chaquopy (Python 3.10 embedded in the APK), the native libraries `libchronos.so` and `libsqlcipher.so`, and the assets `grimoire.enc` and `grimoire.db`.

## Solution outline

1. Unpack the APK and inspect the smali code. `ChronosActivity.work()` invokes `chronos_engine.recover(input)` through Chaquopy to produce the state, chronicle, and seed. The Java layer then derives cryptographic material and decrypts `grimoire.enc`.
2. Recover the six input "runes": `e273b2eb915c`.
3. Extract and execute `chronos_engine.py` locally to obtain the state, chronicle, and seed.
4. Call native `chronos_derive_material` with a **libc shim** that satisfies the library's external dependencies, yielding `m`.
5. Reproduce the HMAC/HKDF-like and AES-GCM operations (`CHRONOS1` AAD) to recover the SQLCipher password: `8d4e985d0f97664c44cb9fd7ae2aaeaf`.
6. Open `grimoire.db` with the SQLCipher settings documented in the detailed solution (page size 4096, KDF iterations 4096, HMAC-SHA512), then extract the 360-byte `prog` and 32-byte `ess` from `scrolls` and `relics`.
7. Reverse the opcode map and register semantics of `chronos_run_vm`; execute the Python emulator `scripts/vmfix2.py`. The VM writes the flag at `mem[0x40:0x60]`.

See [solve.md](solve.md) for all intermediate stages, command output, the VM instruction table, and the failed hypotheses. Original scripts and artifacts remain in [scripts/](scripts/) and [assets/](assets/).
