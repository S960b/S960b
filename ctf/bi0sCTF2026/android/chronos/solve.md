# Chronos: solving path

[Russian original](solve.ru.md) | [Challenge overview](README.md)

## 0. Complete plan

The objective is to recover the secret that the application displays only when given the correct six "runes." In `ChronosActivity.work(input)`, the embedded Chaquopy Python module `chronos_engine.recover(input)` produces values used by a cascade of HMAC, HKDF-like derivation, and AES-GCM. This decrypts `grimoire.enc`, unlocks a SQLCipher database, extracts VM bytecode and a 32-byte "essence," and runs `chronos_run_vm` to print the flag.

Instead of using an Android phone, reproduce the pipeline locally:

1. Unpack the APK; inspect `ChronosActivity`, `NativeBridge`, `Sigil`, and `Assets` smali classes.
2. Recover the Chaquopy Python module `chronos_engine.py` from the assets and determine the six rune bytes.
3. Execute `recover("e273b2eb915c")` to obtain state, chronicle, and seed.
4. Call `chronos_derive_material` with a libc shim.
5. Derive the AES key, decrypt `grimoire.enc), and recover the SQLCipher password.
6. Decrypt `grimoire.db`, extract `prog` and `ess`.
7. Reverse the VM instruction set and run `scripts/vmfix2.py`. The output is stored at `mem[0x40:0x60]`.

## 1. APK and smali logic

Unpack the APK with `unzip` and disassemble `classes.dex` with baksmali. The relevant classes under `out3/com/example/chronos/` are:

- `ChronosActivity`: accepts user input and invokes `work()` asynchronously.
- `NativeBridge`: declares the JNI methods:

```java
System.loadLibrary("chronos");
public static native byte[] deriveMaterial(byte[] st);
public static native byte[] runVm(byte[] sd, byte[] m, byte[] prog, byte[] ess);
```

- `Sigil`: contains the cryptographic constants and functions.

```text
INK  = "julius-novachrono-grimoire-seal"
MARK = "chronos/grimoire/v1"
SEAL = "CHRONOS1"
bind(k, m)   = HMAC-SHA256(k, m)
stretch(ikm, salt, label, n) = application-specific HKDF-style expansion
open(k, blob, aad) = AES/GCM/NoPadding, 12-byte nonce at the start of blob
```

- `Assets`: reads and copies `grimoire.enc` and `grimoire.db`.

The call chain from `ChronosActivity.work` is:

```text
chronos_engine.recover(input) --> state : chronicle : seed
m = NativeBridge.deriveMaterial(state)
tag = Sigil.bind(INK, m)
joined = m || tag
k = Sigil.stretch(joined, chronicle, MARK, 32)
pw = Sigil.open(k, grimoire.enc, "CHRONOS1")
SQLCipher.openOrCreateDatabase(grimoire.db, pw)
SELECT glyphs FROM scrolls WHERE ward='arcane' ORDER BY page --> prog
SELECT essence FROM relics WHERE id=1                         --> ess
NativeBridge.runVm(seed, m, prog, ess) --> text displayed on screen
```

## 2. Chaquopy: finding the runes

The APK stores its embedded Python code in compressed `.imy` / `.bin` assets. The recovered `chronos_engine.py` contains a six-stage state filter:

```python
_M = 0xFFFFFFFF
_INIT = 0x43524E53
_ST = [
    (3096507783,24,14,55630), (4209941527,25,13,61631),
    (3799989677,5,8,11345),   (2990314313,11,4,57299),
    (1819402633,24,7,7844),  (3768532149,19,4,38116)
]

def _step(s, rune, i, k, r):
    x = (s ^ (((rune + 1) * k) & _M)) & _M
    x = _rotl(x, r)
    x = (x * 0x9E3779B1 + i + 1) & _M
    return x ^ (x >> 15)

def feed(self, rune):
    if self.stage >= len(_ST): return False
    k, r, sh, t = _ST[self.stage]
    s = _step(self.s, rune & 0xFF, self.stage, k, r)
    if ((s >> sh) & 0xFFFF) != t: return False
    self.s = s
    self.log.append(rune & 0xFF)
    self.stage += 1
    return True

def seal(self):
    state = self.s.to_bytes(4, "big")
    chronicle = sha256(b"CHRONOS|" + log + state).digest()[:16]
    seed = sha256(chronicle + b"opmap").digest()[:4]
    return state, chronicle, seed
```

Each stage checks a 16-bit slice of the derived state. `assets/data/bf.py` searches at most 256 candidate bytes per stage and finds:

```text
runes = e273b2eb915c
```

`recover("e273b2eb915c")` then produces `state:chronicle:seed` as hexadecimal strings. The later VM run uses:

```text
seed = e2d864e7
m    = 89015210f016b8c97067def18d89af3c
```

The latter value is the derived native material; the original notes sometimes describe it as "32 bytes," although the displayed hexadecimal string itself is 16 bytes. The verbatim original and `scripts/vmfix2.py` are authoritative for actual buffer handling.

## 3. Native material derivation using a libc shim

The APK includes `libchronos.so` with `chronos_derive_material(state[4], out[32])`. Because its native dependencies expect Android libc and related symbols (`__stack_chk_fail`, `pthread_create`, etc.), the working approach was a minimal **libc shim** rather than a full Android emulator.

A shim supplies the referenced functions, and a small harness calls the target:

```c
extern int chronos_derive_material(const unsigned char*, unsigned char*);
int main(int argc, char **argv) {
    unsigned char st[4], out[64];
    for (int i=0; i<4; i++) {
        unsigned v;
        sscanf(argv[1] + 2*i, "%2x", &v);
        st[i] = v;
    }
    memset(out, 0, 64);
    int r = chronos_derive_material(st, out);
    printf("ret=%d m=", r);
    for (int i=0; i<32; i++) printf("%02x", out[i]);
    printf("\n");
    return 0;
}
```

The supplied materials include `assets/work/shim.c`, `h.c`, and `ver.map` for this stage. The recorded derived material starts with `89015210f016b8c97067def18d89af3c`.

## 4. Decrypt grimoire.enc

Following the `Sigil` methods:

```java
tag    = Sigil.bind(INK, m);
joined = m || tag;
k      = Sigil.stretch(joined, chronicle, MARK, 32);
pw     = Sigil.open(k, grimoire.enc, SEAL);
```

Reimplement HMAC-SHA256, the app's HKDF-like expansion and AES-GCM with AAD `CHRONOS1`. The encrypted asset is **60 bytes**: 12-byte nonce and 48 bytes of ciphertext plus a 16-byte tag.

The recovered database password was:

```text
8d4e985d0f97664c44cb9fd7ae2aaeaf
```

## 5. Open the SQLCipher database

`grimoire.db` uses SQLCipher. The original detailed investigation reports the working parameters: page size **4096**, KDF iteration count **4096**, and **HMAC-SHA512**, with the file salt. These were established by checking the database and trying standard combinations.

Run the SQL queries:

```sql
SELECT glyphs FROM scrolls WHERE ward='arcane' ORDER BY page;
SELECT essence FROM relics WHERE id=1;
```

They yield `prog.bin` (360 bytes, starting `f9 05 01 00 f9 07 00 01`) and `ess.bin` (32 bytes, starting `46 f8 91 21`, ending `15 2f 63 8e`). These files and the encrypted/decrypted databases are under `assets/data/`.

## 6. Reverse chronos_run_vm

The native VM has a 256-byte opcode map `T`, registers, and a 256-byte memory space. The opcode map is not simply a fixed set of opcodes 0–15: `T[byte0]` maps instruction bytes to operations. Its source pieces (A and B, 64 bytes each) were recovered from the native binary and memory under the shim.

Each instruction is four bytes:

```python
b0,b1,b2,b3 = prog[pc*4:pc*4+4]
op = T[b0]
a, b, c, ci = b1&7, b2&7, b3, b3&7
imm = (c << 8) | b2
```

The recovered instruction semantics:

```text
 0 nop                         1 reg[a] = imm
 2 reg[a] = reg[b]             3 reg[a] = reg[ci] + reg[b]
 4 reg[a] = reg[b] - reg[ci]   5 reg[a] = reg[ci] ^ reg[b]
 6 reg[a] = rol(reg[b], c)     7 reg[a] = reg[ci] * reg[b]
 8 reg[a] = reg[ci] & reg[b]   9 reg[a] = reg[b] >> (c&31)
10 reg[a] = mem[reg[b]&255]   11 mem[reg[a]&255] = reg[b]&255
12 if reg[a] != 0: pc += signed(imm)
13 pc += signed(imm)          14 break
15 reg[a] = rol(reg[b], reg[ci])
```

The decisive discovery: arithmetic and logic instructions use **`reg[c & 7]` as the third operand**, not an immediate constant. Earlier guesses made the VM loop indefinitely.

## 7. Python VM emulator and result

The working implementation is `scripts/vmfix2.py`. It fills the opcode table `T` from the recovered 64-byte chunks, reads the 360-byte program and 32-byte essence, initializes the memory and registers, then runs up to two million instructions. The core dispatch is:

```python
op = T[b0]
if op == 3: reg[a] = (reg[ci] + reg[b]) & 0xFFFFFFFF
elif op == 4: reg[a] = (reg[b] - reg[ci]) & 0xFFFFFFFF
elif op == 5: reg[a] = (reg[ci] ^ reg[b]) & 0xFFFFFFFF
elif op == 7: reg[a] = (reg[ci] * reg[b]) & 0xFFFFFFFF
elif op == 8: reg[a] = reg[ci] & reg[b]
elif op == 15: reg[a] = rol(reg[b], reg[ci])
```

Run it with the original assets in their expected locations:

```bash
python scripts/vmfix2.py
```

Recorded output:

```text
steps 1436 pc 78
mem40 b'bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}'
mem40hex 626930737b434c305633525f74316d335f73743070735f345f6e305f306e337d
```

The app would display the bytes at VM memory `0x40..0x60` as UTF-8 text.

## 8. Flag submission

The flag was submitted at `/challenge/36` and accepted for 100 points.

```text
bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}
```

## 9. Approaches that failed

- Running the Android-native VM directly on Windows failed because of libc/JNI dependencies. We used the shim only for native derivation and Python for VM execution.
- Initial guesses about opcodes (`reg[b] + reg[a]` and an immediate third operand) ran for hundreds of thousands or millions of steps without changing `mem40`.
- The opcode map had to be extracted from the actual library (the original notes specify a memory dump at `rbp-0x350`), not guessed.
- `grimoire.db` could not be opened without both the recovered password and matching SQLCipher parameters.

## 10. Repository files

```text
scripts/
  vmfix2.py           final working Python VM emulator
  vmul3.py            alternate opcode-map experiment
  vm6.c               native harness
  vmfix.py, vmfinal.py, vmul.py, vmul2.py    intermediate attempts
assets/
  smali/              ChronosActivity, NativeBridge, Sigil, Assets
  data/               grimoire.enc, grimoire.db, grimoire_plain.db,
                      prog.bin, ess.bin, A0.bin, chronos_engine.py, bf.py, t.py
  work/               shim.c, h.c, ver.map
```

The original solving notes record that `vmfix2.py` was rerun locally and returned the exact flag above.
