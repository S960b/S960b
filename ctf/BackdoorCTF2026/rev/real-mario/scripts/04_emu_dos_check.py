#!/usr/bin/env python3
"""Emulate the 16-bit DOS final check of Mario.exe in Unicorn and verify the DOS token.

Mario.exe is a PE32 file whose DOS stub (file offsets 0x40..0x1940, 6400 bytes)
is the 16-bit DOS game itself.  The final token check is subroutine 0x683:
it reads the progress conditions in low memory, the 16-byte token at 0x265e,
and writes the result string to 0x2957 (the flag or "You failed").

Usage:
    python3 scripts/04_emu_dos_check.py [path/to/Mario.exe] [--full]
By default the flag body is masked; pass --full to print it as-is.
Needs:
    pip install unicorn
"""
import argparse
import struct
from pathlib import Path

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16
from unicorn.x86_const import (
    UC_X86_REG_CS,
    UC_X86_REG_DS,
    UC_X86_REG_ES,
    UC_X86_REG_SS,
    UC_X86_REG_SP,
    UC_X86_REG_AX,
    UC_X86_REG_BX,
    UC_X86_REG_SI,
)

DOS_TOKEN = "c0a61437ecfb8eb48f3de667b87f7fc3"
OLD_KEY = "a9f597a8c6860148b74406034b152096"
STUB_LO, STUB_HI = 0x40, 0x1940


def mask_flag(text):
    if "{" not in text or "}" not in text:
        return text
    pre, rest = text.split("{", 1)
    body, post = rest.rsplit("}", 1)
    if len(body) > 8:
        body = body[:3] + "..." + body[-3:]
    return pre + "{" + body + "}" + post


def run_check(stub, token_hex):
    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, 0x100000)
    uc.mem_write(0, stub)

    sentinel = 0x8000
    uc.mem_write(sentinel, b"\xf4")  # HLT
    for reg in (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS):
        uc.reg_write(reg, 0)

    # The INT 1/INT 3 anti-emulation pair has the net effect [0x267e] = 0x9dff.
    uc.mem_write(0x301, b"\xc7\x06\x7e\x26\xff\x9d\xc3")

    def call(addr):
        uc.reg_write(UC_X86_REG_SP, 0xF000)
        uc.mem_write(0xF000, struct.pack("<H", sentinel))
        uc.emu_start(addr, sentinel, timeout=30000000)

    uc.mem_write(0x266e, bytes.fromhex("8f74015601695805ce6975b7dfa83a76"))
    for addr in (0x2701, 0x2702, 0x2705, 0x2706, 0x2707, 0x18D0, 0x18EA, 0x18D6, 0x18D7, 0x18DB):
        uc.mem_write(addr, b"\x00")
    for addr in (0x26F9, 0x26FB, 0x26FD, 0x26FF):
        uc.mem_write(addr, b"\x00\x00")
    uc.mem_write(0x18D3, b"\x00\x00")
    uc.mem_write(0x2702, b"\x01")
    uc.mem_write(0x2705, b"\x01")
    uc.mem_write(0x2703, bytes([14]))
    uc.mem_write(0x2704, bytes([16]))

    # 14 DOS coins: row 11 columns 40..46, then row 8 columns 76..82.
    for row, col in [(11, c) for c in range(40, 47)] + [(8, c) for c in range(76, 83)]:
        cur = struct.unpack("<H", uc.mem_read(0x18D3, 2))[0]
        uc.mem_write(0x18D3, struct.pack("<H", cur + 1))
        uc.reg_write(UC_X86_REG_AX, row)
        uc.reg_write(UC_X86_REG_BX, col)
        call(0x4CD)
        call(0x545)

    # Kill the 8 enemies listed at DS:0x1976, 8 bytes per entry.
    for i in range(8):
        uc.reg_write(UC_X86_REG_SI, 0x1976 + 8 * i)
        call(0xF18)

    win_line = bytes(uc.mem_read(0x2690, 24)).split(b"\0")[0].decode("latin1")

    # Finish: height 0 at 0x2709, finish flag 0x18ea, progress bits 0x18db, token flag 0x18da.
    uc.mem_write(0x2709, struct.pack("<H", 0))
    uc.mem_write(0x18EA, b"\x01")
    uc.mem_write(0x18DB, b"\x07")
    uc.mem_write(0x18DA, b"\x01")
    uc.mem_write(0x265E, bytes.fromhex(token_hex))
    call(0x683)

    result = bytes(uc.mem_read(0x2957, 0x40)).split(b"\0")[0].decode("latin1", "replace")
    return win_line, result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mario", nargs="?", default=str(Path(__file__).resolve().parent.parent / "assets" / "Mario.exe"))
    ap.add_argument("--full", action="store_true", help="print the full flag instead of mask")
    args = ap.parse_args()

    image = Path(args.mario).read_bytes()
    stub = image[STUB_LO:STUB_HI]
    for label, token in (("DOS TOKEN", DOS_TOKEN), ("old key", OLD_KEY)):
        win, result = run_check(stub, token)
        shown = result if args.full else mask_flag(result)
        print(f"{label:10s} token={token}")
        print(f"  WIN after stages : {win}")
        print(f"  result at 0x2957 : {shown}")


if __name__ == "__main__":
    main()
