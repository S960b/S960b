#!/usr/bin/env python3
"""Inspect the 971-byte Frida QuickJS blob without evaluating untrusted code.

The bytecode contains two implementation overrides. This script extracts atom
names and locates characteristic opcode spans, not a full QuickJS decompiler.
"""

import argparse
import hashlib
from pathlib import Path

PATTERNS = {
    "mask index (i * 17 + 9) % 50": bytes.fromhex("bf11c99bbf099ebf329d"),
    "initial chain byte = 0x39": bytes.fromhex("bf39cc"),
    "CardLayout row/column selectors": bytes.fromhex("41f0000000c20043f1000000"),
}


def read_leb(buf, pos):
    value = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise ValueError("Truncated LEB128")
        c = buf[pos]
        pos += 1
        value |= (c & 0x7F) << shift
        if c < 0x80:
            return value, pos
        shift += 7
        if shift > 35:
            raise ValueError("Oversized LEB128")


def atom_list(buf):
    if not buf or buf[0] != 2:
        raise ValueError("Expected QuickJS serialized bytecode version 2")
    n, pos = read_leb(buf, 1)
    names = []
    for _ in range(n):
        head, pos = read_leb(buf, pos)
        size = head >> 1
        wide = head & 1
        b = buf[pos : pos + size * (2 if wide else 1)]
        if len(b) != size * (2 if wide else 1):
            raise ValueError("Truncated QuickJS string atom")
        names.append(b.decode("utf-16le" if wide else "utf-8"))
        pos += len(b)
    return names, pos


def main():
    p = argparse.ArgumentParser(description=__doc__)
    repo = Path(__file__).resolve().parents[1]
    p.add_argument("script", nargs="?", type=Path,
                   default=repo / "assets/libfridagadget.script.so")
    args = p.parse_args()
    buf = args.script.read_bytes()
    atoms, start = atom_list(buf)
    print("QuickJS bytecode version:", buf[0])
    print("Script size:", len(buf))
    print("Script SHA-256:", hashlib.sha256(buf).hexdigest())
    print(f"Atoms: {len(atoms)}, bytecode begins at 0x{start:x}")
    for i, atom in enumerate(atoms):
        print(f"  {i:02d}: {atom}")
    for name in ("mix_bytes", "apply_mask", "get_row_order", "get_column_order", "get_mask_table"):
        if name not in atoms:
            raise AssertionError(f"Missing hook atom {name}")
    for name, signature in PATTERNS.items():
        off = buf.find(signature)
        if off == -1:
            raise AssertionError(f"Missing opcode signature: {name}")
        print(f"Signature {name!r}: 0x{off:x}")
    print("No execution of APK or QJS script performed")


if __name__ == "__main__":
    main()
