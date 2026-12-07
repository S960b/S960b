# Blinds: the path to the solution

[Русская версия](solve.ru.md) | [Challenge overview](README.md)



> **Publication note:** `assets/libblinds.so` in GitHub is an empty placeholder because binary transfer is limited. The original file from the archive passed the independent hash checks and all four tests. To reproduce, restore the original library from the archive or extract it from the APK with `python3 scripts/extract_assets.py /path/to/blinds.apk`.

## 0. The whole plan

Why this section: the description provides no algorithm, only an Android APK and a warning that people may lie. Instead of assuming that the first successful-looking comparison is real, I traced what the application *actually calls*.

1. Inventory the APK and identify the small, challenge-specific DEX and ELF library.
2. Invert the obvious Java validator to establish a baseline. Observe its deliberately incorrect prefix.
3. Find the embedded Frida Gadget configuration and inspect the compiled QuickJS hooks.
4. Reimplement the **hooked** Java permutation and chained mask, then invert them to recover the first part.
5. Follow the native validator. Notice that `srand`, `rand`, `srandom`, `random` and `memcmp` are intercepted, so the apparent libc calls do not have their usual behaviour.
6. Decode the embedded PRNG streams and the **hooked** comparison target, invert the native transforms and recover the second part.
7. Join the parts. Check both recovered 50-byte buffers by applying the forward transforms, not by trusting that the result merely looks readable.

The repository masks full flags; `scripts/solve_blinds.py --reveal` prints the computed candidate only in the local terminal.

## 1. What we were given

Why this step: hashes identify the exact sample, and ZIP contents show whether we are analysing Java alone or a native application.

```sh
$ stat -c '%s' blinds.apk
49971311
$ sha256sum blinds.apk
7f30e05928f559f4bcde3b28c071c254eda5ac299ae37a40dacfb7ec0acf552c  blinds.apk
$ unzip -l blinds.apk | grep -E 'classes3.dex|libblinds.so|libfridagadget.script.so|libfridagadget.config.so'
```

The relevant files are:

```text
classes3.dex                            7,232 bytes
lib/x86_64/libblinds.so              362,168 bytes
lib/x86_64/libfridagadget.script.so      971 bytes
lib/x86_64/libfridagadget.config.so      135 bytes
```

The extracted files live in `assets/`. Their individual SHA-256 values can be regenerated with `sha256sum assets/*`. Because the APK is about 50 MB, it is not duplicated in the public portfolio. `scripts/extract_assets.py` extracts exactly the needed paths if the original APK is available.

## 2. First attempt: the Java comparison

Why this step: `classes3.dex` contains straightforward-sounding names that invite a quick solve: `VaultEngine`, `ShuffleCore` and `Sealer`.

The visible validation path, simplified to its relevant operations, is:

```text
prepare_input(text): UTF-8 bytes copied into a zero-filled 50-byte array
ShuffleCore.mix_bytes(array, 0x5EED0011): Java Random Fisher-Yates shuffle
Sealer.apply_mask(array, 0xB11D0022): XOR with Java Random.nextInt(256)
compare the result with VaultEngine.RAW_KEY_SEED
```

The static DEX data holds two 50-byte `fill-array-data` payloads. The first is `KeySchedule.MASK_TABLE`; the second is `VaultEngine.RAW_KEY_SEED`. A DEX byte-array payload starts with:

```text
00 03 01 00 32 00 00 00
|----| |----| |---------|
opcode  width=1 length=50
```

The actual `RAW_KEY_SEED` begins `5d c8 59 ba 65 44 08 1f`. A direct inverse of the visible Java operations is possible. Undo the XOR stream, then undo the 49 Fisher-Yates swaps in reverse order. My small Python implementation recreates `java.util.Random` with its 48-bit LCG, rather than substituting Python's unrelated PRNG.

The roundtrip check passes **50/50 bytes**. But the recovered text starts with `bios{...}`, not the required `bi0s{...}`. This is a decoy, despite matching the visible table perfectly. Changing that single character is not an explanation, and the task's wording warns against following an apparent answer.

This also explains why just grepping for `RAW_KEY_SEED` or trying its visible transformations fails: those methods are not necessarily the ones the process uses.

## 3. Where the Java methods are changed

Why this step: a prepackaged instrumentation script can modify runtime behaviour without modifying `classes3.dex`. The APK contains exactly such a mechanism.

`assets/libfridagadget.config.so` is JSON despite its `.so` name:

```json
{
  "interaction": {
    "type": "script",
    "path": "libfridagadget.script.so",
    "on_change": "ignore"
  },
  "runtime": "qjs"
}
```

The referenced 971-byte file is **compiled QuickJS bytecode**, not a normal ELF shared library. A static scan with `scripts/inspect_qjs.py` reads its version-2 string atom table, without executing the code:

```text
Java, perform, /blinds-hooks.js, CardLayout, KeySchedule,
ShuffleCore, Sealer, use, mix_bytes, implementation,
apply_mask, rowOrder, colOrder, get_row_order,
get_column_order, mask, previous, maskIdx, get_mask_table
```

The key fact is the combination of `mix_bytes`, `apply_mask` and `implementation`: it tells us to examine Frida Java method replacements rather than the original DEX implementation. The relevant bytecode paths give the following two replacements. The formulas below were checked by applying them forward to the recovered bytes and comparing all 50 bytes to the DEX constant; the inspector script is a *partial bytecode inspector*, not a general QuickJS decompiler.

### 3.1. The replacement shuffle is a 5 × 10 card layout

`CardLayout` supplies two permutations:

```python
ROW_ORDER = [3, 0, 2, 4, 1]
COL_ORDER = [7, 2, 9, 0, 5, 1, 8, 4, 6, 3]
```

The QJS `mix_bytes(data, seed)` replacement copies the original data and rewrites it according to:

```python
for i in range(50):
    row = ROW_ORDER[i % 5]
    col = COL_ORDER[i // 5]
    data[i] = original[10 * row + col]
```

Why that matters: this is **not** Fisher-Yates, and `seed` is not used to select the order. The arrays form a one-to-one permutation of all 50 positions, so reversing it is simply an index assignment:

```python
for i in range(50):
    original[10 * ROW_ORDER[i % 5] + COL_ORDER[i // 5]] = unmasked[i]
```

### 3.2. The replacement mask depends on the previous output byte

The second hook, replacing `Sealer.apply_mask`, loads `KeySchedule.MASK_TABLE` and uses:

```python
previous = 0x39
for i in range(50):
    mask_idx = (17 * i + 9) % 50
    mixed = (data[i] & 0xFF) ^ (mask[mask_idx] & 0xFF)
    out = (mixed + previous) & 0xFF
    data[i] = out - 256 if out > 127 else out
    previous = out
```

The signed-byte assignment is normal for Java `byte[]`; on disk we can work with unsigned values 0–255. Unlike the visible XOR-only Java routine, each byte depends on the previously **encoded** byte. The correct inverse is therefore:

```python
previous = 0x39
for i, encoded in enumerate(raw_key_seed):
    mixed = (encoded - previous) & 0xFF
    unmasked[i] = mixed ^ mask[(17 * i + 9) % 50]
    previous = encoded
```

Then undo the 5 × 10 permutation. The result is a 50-byte buffer with **ten leading zero bytes**, a 16-byte printable fragment beginning `bi0s{`, and trailing zeros.

The solver runs the reconstructed hooks forward on this buffer: **all 50 bytes match** `RAW_KEY_SEED`. This establishes the Java fragment without using the misleading vanilla Java shuffle and mask.

## 4. Native validation: libc calls that are not libc

Why this step: the Java fragment stops before the closing brace. The other part must come from the second validation path.

`libblinds.so` is an ELF64 x86-64 library, and its symbol table exports `JNI_OnLoad`. In its initialization the program resolves and patches selected PLT call targets. The relevant names are stored obfuscated with XOR `0x5A`, and decode to:

```text
srand
rand
srandom
random
memcmp
```

The native routines from this build can be inspected with `objdump -d -M intel`. Useful virtual addresses are `0x1bda0` for the transformation and `0x1c5e0` for the `memcmp` replacement; the PRNG wrappers are near `0x1bf70`, `0x1c0d0`, `0x1c1c0` and `0x1c3d0`.

This changes two assumptions. First, `rand()` and `random()` deliver values from encoded tables, not values generated by the host operating system. Second, the validator's visible comparison table at `0xDC00` is a decoy. The interposed `memcmp` checks a different target derived from `0xDDF0` and a 16-byte key at `0xDC40`.

All offsets in this section refer to **the x86-64 ELF shipped here**. They are not universal addresses for the ARM libraries.

### 4.1. Decode the two PRNG tables

The native code derives a 16-byte key from bytes at file offset `0xDC40`:

```text
bda39577ee2b894f45b5f68d9586e510
```

The `rand` sequence has 49 encoded 32-bit words starting at `0xDC50`; the `random` sequence has 50 words starting at `0xDD20`. Decode each word as follows:

```python
word = int.from_bytes(lib[offset + 4*i : offset + 4*i + 4], 'little')
key_word = int.from_bytes(bytes(key[(4*i + j) % 16] for j in range(4)), 'little')
value = (word ^ key_word) & 0x7FFFFFFF
```

The first ten `rand` values, for cross-checking, are:

```text
55081929, 21404014, 304400658, 1786842, 363409270,
391375461, 146281594, 137734334, 395125961, 134289958
```

The Java checksum is `0x1337C0DE ^ 0x2CBDD21B = 0x3F8A12C5`. Native code calls `srand(checksum ^ 0x5EED1234)`, producing `0x616700F1`, which activates the hooked stream. Calling the system `rand()` outside this hooked context would generate the wrong shuffle.

### 4.2. Use the *interposed* `memcmp` target

The apparent target is:

```python
visible_target[i] = lib[0xDC00 + i] ^ lib[0xDBD0 + i % 16]
```

The target used by the `memcmp` hook is instead:

```python
hooked_target[i] = lib[0xDDF0 + i] ^ lib[0xDC40 + i % 16]
```

The actual 50-byte hooked target, shown as hex, is:

```text
10ae3da47f80e3353370341c4742e163fc97c2f118876f78edade833a30c8eb1be80da83d53e64bfe914fe15814582a2fc98
```

The distinction is essential. Inverting the visible target gives no sensible fragment, while reversing the target selected by the hook does.

## 5. Inverting the native transform

Why this step: we now know exactly what buffer must arrive at the hooked comparison. Every transformation is reversible, so we do not need to guess text or brute-force anything.

The main transformation (simplified) takes a 50-byte, zero-padded input:

1. XOR with a bit of the Java status. Both relevant Java status constants have low byte `0x00`, so this step leaves the buffer unchanged.
2. Fisher-Yates shuffle, from `i=50` down to `2`: swap positions `i-1` and `rand_value % i`.
3. XOR each byte with `random_value & 0xFF`.
4. Replace byte `x[i]` with `((i ^ 0xA5) - 105 * x[i]) & 0xFF`.
5. Accumulate from left to right: `x[i] = (x[i] + x[i-1]) & 0xFF`.
6. Accumulate from right to left: `x[i] = (x[i] + x[i+1]) & 0xFF`.
7. Compare with the hooked 50-byte target.

To reverse the procedure, reverse the steps in the opposite order.

**Undo the rightward dependency first:**

```python
p[49] = target[49]
for i in range(49):
    p[i] = (target[i] - target[i+1]) & 0xFF
```

**Undo the other accumulation:**

```python
a[0] = p[0]
for i in range(1, 50):
    a[i] = (p[i] - p[i-1]) & 0xFF
```

**Undo the affine byte map:** `-105` has a modular inverse modulo 256, namely `39`:

```text
(-105 * 39) mod 256 = 1
```

So each byte becomes:

```python
x[i] = ((a[i] - (i ^ 0xA5)) * 39) & 0xFF
x[i] ^= random_values[i] & 0xFF
```

Finally replay the 49 swaps **in reverse order**, using the decoded `rand` values. That gives another 50-byte buffer: a printable suffix ending in `}`, followed by zero padding. Reapplying every native step to that buffer matches the hooked target **50/50 bytes**.

This is the crucial verification: the suffix is recovered by *inverting the actual native comparator*, not by searching readable strings in the binary.

## 6. Assemble and verify

The Java hook yields a 16-byte fragment after ten zero bytes. The native hook yields a 28-byte fragment starting at offset zero. The first starts with `bi0s{`, and the second ends with `}`. Concatenation gives a 44-byte candidate in the expected format.

Run from this directory:

```sh
$ python3 scripts/inspect_qjs.py
QuickJS bytecode version: 2
Atoms: 35, bytecode begins at 0x17e
...
$ python3 scripts/solve_blinds.py
Java decoy: 50/50 roundtrip; prefix does not match bi0s format
Java QJS hook: 50/50 roundtrip; fragment offset=10; fragment length=16
Native hooked PLT: 50/50 roundtrip; fragment offset=0; length=28
Full candidate: bi0s{...} [masked for repository]
Candidate SHA-256: c3b76ef24eb52d84073cfb518d37a914e60214bac59e3f1c983110f42d7f6cb7
External platform verification: not performed by this script
```

For a local, unmasked result:

```sh
python3 scripts/solve_blinds.py --reveal
```

Regression tests:

```sh
$ python3 -m unittest discover -s scripts -p 'test_*.py' -v
...
Ran 4 tests in 0.001s
OK
```

The checks verify two independent 50-byte roundtrips, the Java decoy and a SHA-256 digest of the final assembled candidate. The digest does **not** replace a platform acceptance check; no platform submission was performed here.

## 7. Dead ends and why they failed

- **Treat the Java methods as authoritative.** Inversion works mathematically but yields the wrong format. The embedded Frida script replaces these methods at runtime.
- **Call system `rand()`/`random()` to emulate the native validator.** The library interposes those functions and serves precomputed decoded values. Host libc state is irrelevant.
- **Invert the obvious native expected bytes.** The interposed `memcmp` checks another table. The visible table is a second decoy.
- **Search for a plaintext flag in the APK.** Both useful fragments are represented indirectly: a chained/permuted Java table and a native affine/shuffled comparison target.

The lesson of this specific task is not “try more brute force.” It is to reconstruct the *effective runtime call graph* before attempting inversion.

## 8. Scope and reproducibility

This analysis is **static/offline**. It does not execute the APK or its bundled Frida Gadget, and it does not depend on device architecture or emulator services. For the QuickJS part, the 971-byte atom table and distinctive bytecode spans were inspected; the reconstructed hook formulas were verified by a full forward match. `scripts/inspect_qjs.py` is not advertised as a general-purpose decompiler.

The original APK is intentionally omitted from GitHub; the four small extracted artifacts are sufficient. All binary offsets are for the provided SHA-256 sample. Flags are masked in published Markdown and evidence, following the existing `bi0sCTF2026` repository policy.
