#!/usr/bin/env python3
"""Offline solver for bi0sCTF 2026 Blinds.

Reads only APK-extracted, GitHub-sized artifacts in ../assets/.
No flags are hard-coded. Default output masks the final flag according to the
S960b/bi0sCTF2026 repository publishing convention; --reveal prints it locally.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

N = 50
PAYLOAD_MARKER = bytes.fromhex("00 03 01 00 32 00 00 00")
ROW_ORDER = [3, 0, 2, 4, 1]
COL_ORDER = [7, 2, 9, 0, 5, 1, 8, 4, 6, 3]


def dex_tables(dex: bytes) -> tuple[bytes, bytes]:
    """Find DEX fill-array-data payloads for KeySchedule and VaultEngine."""
    positions = []
    start = 0
    while True:
        start = dex.find(PAYLOAD_MARKER, start)
        if start < 0:
            break
        positions.append(start)
        start += 1
    if len(positions) != 2:
        raise ValueError(f"Expected 2 byte[50] payloads; found {len(positions)}")
    mask, raw = (
        dex[off + len(PAYLOAD_MARKER) : off + len(PAYLOAD_MARKER) + N]
        for off in positions
    )
    if len(mask) != N or len(raw) != N:
        raise ValueError("Truncated DEX payload")
    return mask, raw


def java_hook_forward(data: bytes, mask: bytes) -> bytes:
    """The two replacements installed by the embedded Frida QJS script."""
    if len(data) != N or len(mask) != N:
        raise ValueError("Expected exactly 50 bytes")
    stage = [data[ROW_ORDER[i % 5] * 10 + COL_ORDER[i // 5]] for i in range(N)]
    out = bytearray(N)
    previous = 0x39
    for i, value in enumerate(stage):
        output = ((value ^ mask[(17 * i + 9) % N]) + previous) & 0xFF
        out[i] = output
        previous = output
    return bytes(out)


def java_hook_inverse(raw: bytes, mask: bytes) -> bytes:
    """Undo chained mask, then undo the 5x10 CardLayout permutation."""
    if sorted(ROW_ORDER) != list(range(5)) or sorted(COL_ORDER) != list(range(10)):
        raise ValueError("Row/column order is not a permutation")
    previous = 0x39
    stage = bytearray(N)
    for i, value in enumerate(raw):
        stage[i] = ((value - previous) & 0xFF) ^ mask[(17 * i + 9) % N]
        previous = value
    original = bytearray(N)
    for i in range(N):
        original[ROW_ORDER[i % 5] * 10 + COL_ORDER[i // 5]] = stage[i]
    assert java_hook_forward(original, mask) == raw, "Java hook roundtrip failed"
    return bytes(original)


class JavaRandom:
    """java.util.Random 48-bit LCG; only used to demonstrate the Java decoy."""

    def __init__(self, seed: int):
        self.state = (seed ^ 0x5DEECE66D) & ((1 << 48) - 1)

    def next(self, bits: int) -> int:
        self.state = (self.state * 0x5DEECE66D + 11) & ((1 << 48) - 1)
        return self.state >> (48 - bits)

    def next_int(self, bound: int) -> int:
        if bound <= 0:
            raise ValueError("bound must be positive")
        if (bound & (bound - 1)) == 0:
            return (bound * self.next(31)) >> 31
        while True:
            bits = self.next(31)
            result = bits % bound
            if bits - result + bound - 1 < (1 << 31):
                return result


def java_decoy_inverse(raw: bytes) -> bytes:
    """Undo the apparent Java implementation, not the Frida-overridden one."""
    rng = JavaRandom(0xB11D0022)
    data = bytearray(c ^ rng.next_int(256) for c in raw)
    rng = JavaRandom(0x5EED0011)
    swaps = [(i, rng.next_int(i + 1)) for i in range(N - 1, 0, -1)]
    for i, j in reversed(swaps):
        data[i], data[j] = data[j], data[i]
    return bytes(data)


def java_decoy_forward(data: bytes) -> bytes:
    z = bytearray(data)
    rng = JavaRandom(0x5EED0011)
    for i in range(N - 1, 0, -1):
        j = rng.next_int(i + 1)
        z[i], z[j] = z[j], z[i]
    rng = JavaRandom(0xB11D0022)
    for i in range(N):
        z[i] ^= rng.next_int(256)
    return bytes(z)


def read_native_tables(lib: bytes) -> tuple[bytes, list[int], list[int], bytes, bytes]:
    """Constants from x86_64 ELF .rodata (file offsets for this specific build)."""
    if lib[:4] != b"\x7fELF" or lib[4] != 2 or lib[18:20] != b"\x3e\x00":
        raise ValueError("Expected bundled ELF64 x86_64 libblinds.so")
    key = lib[0xDC40:0xDC50]
    if len(key) != 16:
        raise ValueError("ELF key missing")

    def unpack_stream(offset: int, n: int) -> list[int]:
        out = []
        for i in range(n):
            obfuscated = int.from_bytes(lib[offset + 4*i : offset + 4*i + 4], "little")
            block = bytes(key[(4*i + j) % 16] for j in range(4))
            out.append((obfuscated ^ int.from_bytes(block, "little")) & 0x7FFFFFFF)
        return out

    rand_values = unpack_stream(0xDC50, N - 1)
    random_values = unpack_stream(0xDD20, N)
    # The first comparator in native code uses a decoy expected value.
    decoy_expected = bytes(lib[0xDC00 + i] ^ lib[0xDBD0 + i % 16] for i in range(N))
    # The PLT-interposed memcmp uses this other, correct expected value.
    expected = bytes(lib[0xDDF0 + i] ^ key[i % 16] for i in range(N))
    return key, rand_values, random_values, expected, decoy_expected


def native_forward(data: bytes, rand_values: list[int], random_values: list[int]) -> bytes:
    """Reimplement the native validator's 50-byte transform with hooked PRNGs.

    The validator's byte-wise status XOR is zero because both return status
    constants are multiples of 256. The checksum seed enables hooked PRNGs.
    """
    z = bytearray(data)
    for i in range(N, 1, -1):
        j = rand_values[N - i] % i
        z[i - 1], z[j] = z[j], z[i - 1]
    for i in range(N):
        z[i] ^= random_values[i] & 0xFF
    for i in range(N):
        z[i] = ((i ^ 0xA5) - 105 * z[i]) & 0xFF
    for i in range(1, N):
        z[i] = (z[i] + z[i - 1]) & 0xFF
    for i in range(N - 2, -1, -1):
        z[i] = (z[i] + z[i + 1]) & 0xFF
    return bytes(z)


def native_inverse(expected: bytes, rand_values: list[int], random_values: list[int]) -> bytes:
    # Undo the right-to-left cumulative sum.
    left_scan = bytearray((expected[i] - expected[i + 1]) & 0xFF for i in range(N - 1))
    left_scan.append(expected[-1])
    # Undo the left-to-right cumulative sum.
    affine = bytearray([left_scan[0]])
    affine.extend((left_scan[i] - left_scan[i - 1]) & 0xFF for i in range(1, N))
    inverse_minus_105 = pow(-105, -1, 256)  # 39
    unmasked = bytearray(N)
    for i in range(N):
        value = ((affine[i] - (i ^ 0xA5)) * inverse_minus_105) & 0xFF
        unmasked[i] = value ^ (random_values[i] & 0xFF)
    swaps = [(i, rand_values[N - i] % i) for i in range(N, 1, -1)]
    for i, j in reversed(swaps):
        unmasked[i - 1], unmasked[j] = unmasked[j], unmasked[i - 1]
    assert native_forward(unmasked, rand_values, random_values) == expected, "Native roundtrip failed"
    return bytes(unmasked)


def nonzero_window(data: bytes) -> tuple[int, bytes]:
    """Return the start offset and contiguous nonzero meaningful text."""
    start = next((i for i, b in enumerate(data) if b), -1)
    if start < 0:
        raise ValueError("No nonzero data")
    end = data.find(b"\0", start)
    if end == -1:
        end = len(data)
    if any(data[end:]):
        raise ValueError("Unexpected interleaved nonzero data")
    return start, data[start:end]


def solve(dex: bytes, lib: bytes) -> dict:
    mask, raw = dex_tables(dex)
    java_plain = java_hook_inverse(raw, mask)
    decoy = java_decoy_inverse(raw)
    if java_decoy_forward(decoy) != raw:
        raise ValueError("Java decoy test failed")
    key, rands, randoms, expected, decoy_expected = read_native_tables(lib)
    native_plain = native_inverse(expected, rands, randoms)
    java_start, prefix = nonzero_window(java_plain)
    native_start, suffix = nonzero_window(native_plain)
    if java_start != 10 or native_start != 0:
        raise ValueError("Unexpected recovered fragment positions")
    if not prefix.startswith(b"bi0s{") or not suffix.endswith(b"}"):
        raise ValueError("Fragments are not a plausible flag")
    candidate = prefix + suffix
    if len(candidate) >= N * 2 or not candidate.startswith(b"bi0s{") or candidate.count(b"}") != 1:
        raise ValueError("Invalid candidate shape")
    return dict(candidate=candidate, prefix=prefix, suffix=suffix,
                java_start=java_start, native_start=native_start,
                java_plain=java_plain, native_plain=native_plain,
                decoy=decoy, raw=raw, mask=mask, key=key,
                expected=expected, decoy_expected=decoy_expected)


def main() -> None:
    repo = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dex", type=Path, default=repo / "assets/classes3.dex")
    parser.add_argument("--lib", type=Path, default=repo / "assets/libblinds.so")
    parser.add_argument("--reveal", action="store_true", help="Print complete recovered flag to local terminal")
    args = parser.parse_args()
    r = solve(args.dex.read_bytes(), args.lib.read_bytes())
    start = r["java_start"]
    print("Java decoy: 50/50 roundtrip; prefix does not match bi0s format")
    print(f"Java QJS hook: 50/50 roundtrip; fragment offset={start}; fragment length={len(r['prefix'])}")
    print(f"Native hooked PLT: 50/50 roundtrip; fragment offset=0; length={len(r['suffix'])}")
    print("Full candidate: bi0s{...} [masked for repository]")
    print("Candidate SHA-256:", hashlib.sha256(r["candidate"]).hexdigest())
    print("External platform verification: not performed by this script")
    if args.reveal:
        print("Locally recovered flag:", r["candidate"].decode("ascii"))


if __name__ == "__main__":
    main()
