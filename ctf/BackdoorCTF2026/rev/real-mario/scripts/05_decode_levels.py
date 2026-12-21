#!/usr/bin/env python3
"""Decode the XOR-obfuscated FieldRVA level tables from Mario.exe.

For level n (1-based), idx = n - 1:
    map table field  = 143 + idx   (encoded with ((idx*55 + i*29) & 0xff))
    meta table field = 183 + idx   (encoded with ((idx*91 + i*41) & 0xff))
Every byte is XORed with 0x18 and with the position-dependent mask.
Map bytecode:
    1 ch x1 y1 x2 y2  rectangle of tile ch (stored y is biased by +7)
    2/3/4 a b         entity/decoration record
    5 ch x y          single tile (stored y is biased by +7)
    255               end of stream

Usage:
    python3 scripts/05_decode_levels.py [assets/Mario.exe] [37 11]
Needs:
    pip install dnfile
"""
import argparse
from pathlib import Path

import dnfile


def raw_table(pe, field_rid):
    rows = pe.net.mdtables.FieldRva.rows
    row_idx = field_rid - 133
    row = rows[row_idx]
    nxt = rows[row_idx + 1].Rva if row_idx + 1 < len(rows) else row.Rva + 8
    return pe.get_data(row.Rva, nxt - row.Rva)


def decode_table(raw, idx, mul, stride):
    return bytes((b ^ 0x18 ^ ((idx * mul + i * stride) & 0xFF)) for i, b in enumerate(raw))


def parse_ops(data):
    ops = []
    i = 0
    while i < len(data):
        op = data[i]
        i += 1
        if op == 255:
            ops.append((255,))
            break
        if op == 1:
            ch, x1, y1, x2, y2 = data[i:i + 5]
            i += 5
            ops.append((1, ch, x1, y1 - 7, x2, y2 - 7))
        elif op in (2, 3, 4):
            a, b = data[i:i + 2]
            i += 2
            ops.append((op, a, b))
        elif op == 5:
            ch, x, y = data[i:i + 3]
            i += 3
            ops.append((5, ch, x, y - 7))
        else:
            ops.append(("unknown", op, i - 1))
            break
    return ops


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mario", nargs="?", default=str(Path(__file__).resolve().parent.parent / "assets" / "Mario.exe"))
    ap.add_argument("levels", nargs="*", type=int, default=[37, 11])
    args = ap.parse_args()

    pe = dnfile.dnPE(args.mario)
    for level in args.levels:
        idx = level - 1
        raw_map = raw_table(pe, 143 + idx)
        raw_meta = raw_table(pe, 183 + idx)
        map_bytes = decode_table(raw_map, idx, 55, 29)
        meta = decode_table(raw_meta, idx, 91, 41)
        print(f"=== level {level} (idx {idx}) ===")
        print(f"map: {len(map_bytes)} bytes, hex {map_bytes.hex()}")
        print(f"meta: {len(meta)} bytes, list {list(meta)}")
        print("ops:")
        for op in parse_ops(map_bytes):
            print(" ", op)


if __name__ == "__main__":
    main()
