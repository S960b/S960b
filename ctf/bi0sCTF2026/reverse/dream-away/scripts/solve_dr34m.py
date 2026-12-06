#!/usr/bin/env python3
"""bi0sCTF 2026 "dream away" - DR34M.exe solver (offline, no Unicorn).

Reproduces:
  * the PE resource directory and the embedded ARM64 DLL;
  * the (seed, salt) pair hidden in the .dr34m section padding;
  * the NIGHTMARESPELL that satisfies the guest-program checks;
  * the decoy XTEA message (project A: seed 0x11223344, salt 0x85ebca6b);
  * the flag                (project B: seed 0xea223344, salt 0xc2b2ae35).

The flag is printed masked by default; pass --reveal to print it in full.

Usage:
  python3 solve_dr34m.py [path-to-DR34M.exe] [--resources] [--reveal]
"""
import argparse
import hashlib
import struct
import sys
from pathlib import Path

EXE_SHA = "4e53f2a273b2ee036f75f4e82c0c0b46abbe1ed8d833613a0e4d94721efc2203"
DLL_OFF, DLL_LEN = 0x2EA0, 27648

M64 = (1 << 64) - 1
M32 = (1 << 32) - 1

C1, C2, C3 = 0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9
CHECK_V, CHECK_W = 0x0F9D849B12B947DA, 0xABB410D8514796AC

# XTEA ciphertexts as stored on the guest stack (order matters).
DECOY_BLOCKS = [
    0x98664F87CB54D19F, 0x0B3846A3970DCABA, 0x464BD4DDD1862D8B,
    0xD16EF005F248DD2B, 0x69CF2244FC27E05B,
]
REAL_BLOCKS = [
    0x7AA9ABA9C38DCD95, 0x1AA7C9CDDCC54AB4, 0xC8084208CE53F202,
    0x1E8CC593873790F4,
]
STUB_PATTERN = bytes.fromhex("1f2003d5e20303aa806886d24044bdf2a2c695d24256b8f2")
RES_NAMES = {0x0A: "RCDATA", 0x18: "MANIFEST", 10: "RCDATA", 24: "MANIFEST"}


def rol64(x, r):
    return ((x << r) | (x >> (64 - r))) & M64


def sections(b):
    pe = struct.unpack("<I", b[0x3C:0x40])[0]
    nsec = struct.unpack("<H", b[pe + 6:pe + 8])[0]
    opt = struct.unpack("<H", b[pe + 20:pe + 22])[0]
    so = pe + 24 + opt
    out = []
    for i in range(nsec):
        s = b[so + i * 40: so + (i + 1) * 40]
        vs, va, rs, ra = struct.unpack("<IIII", s[8:24])
        out.append((va, vs, ra, rs))
    return out


def rva2off(b, rva):
    for va, vs, ra, rs in sections(b):
        size = max(vs, rs)
        if va <= rva < va + size:
            return ra + (rva - va)
    return None


def list_resources(exe):
    secs = sections(exe)
    rsrc = next((s for s in secs if s[0] == 0x7000), None)
    if rsrc is None:
        return []
    base = rsrc[0]
    res = []

    def walk(drva, path):
        d = rva2off(exe, drva)
        n = struct.unpack("<H", exe[d + 12:d + 14])[0] + \
            struct.unpack("<H", exe[d + 14:d + 16])[0]
        for i in range(n):
            e = d + 16 + i * 8
            name, offv = struct.unpack("<II", exe[e:e + 8])
            child = base + (offv & 0x7FFFFFFF)
            if offv & 0x80000000:
                walk(child, path + [name & 0xFFFF])
                continue
            data = rva2off(exe, child)
            rva, size, cp, _ = struct.unpack("<IIII", exe[data:data + 16])
            res.append((path[0], path[1] if len(path) > 1 else 0,
                        path[2] if len(path) > 2 else 0, rva, size))
    walk(base, [])
    return res


def solve_spell():
    """Invert w = ror(u ^ v, 41) + C3; v = ror(r ^ u, 27) + C2; u = ror(l ^ r, 13) + C1."""
    u = rol64((CHECK_V - C3) & M64, 41) ^ CHECK_W
    r = rol64((CHECK_W - C2) & M64, 27) ^ u
    l = rol64((u - C1) & M64, 13) ^ r
    return struct.pack("<QQ", l, r)


def xtea_dec(block, key):
    k = list(struct.unpack("<4I", key))
    a, b = block & M32, (block >> 32) & M32
    total = 0xC6EF3720
    for _ in range(32):
        b = (b - (((((a << 4) & M32) ^ (a >> 5)) + a) ^ (total + k[(total >> 11) & 3]))) & M32
        total = (total - 0x9E3779B9) & M32
        a = (a - (((((b << 4) & M32) ^ (b >> 5)) + b) ^ (total + k[total & 3]))) & M32
    return struct.pack("<II", a, b)


def imm(insn):
    """imm16 << shift for MOVZ/MOVK."""
    return (((insn >> 5) & 0xFFFF) << (((insn >> 21) & 3) * 16))


def hidden_seed_salt(dll):
    off = dll.find(STUB_PATTERN)
    if off < 0:
        raise SystemExit("hidden stub not found")
    w = struct.unpack("<7I", dll[off:off + 28])
    return off, (imm(w[2]) | imm(w[3])), (imm(w[4]) | imm(w[5]))


def mask_flag(s, reveal):
    if reveal:
        return s
    keep = 12
    return s[:keep] + "..." + s[-8:] if len(s) > keep + 8 else "bi0sCTF{...}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exe", nargs="?", default="assets/DR34M.exe")
    ap.add_argument("--resources", action="store_true")
    ap.add_argument("--reveal", action="store_true",
                    help="print the full flag instead of a masked one")
    a = ap.parse_args()

    exe = Path(a.exe).read_bytes()
    if hashlib.sha256(exe).hexdigest() != EXE_SHA:
        raise SystemExit("unexpected DR34M.exe (hash mismatch)")
    dll = exe[DLL_OFF:DLL_OFF + DLL_LEN]
    if dll[:2] != b"MZ":
        raise SystemExit("embedded DLL offset mismatch")

    if a.resources:
        for typ, rid, lang, rva, size in list_resources(exe):
            name = RES_NAMES.get(typ, f"type_{typ:#x}")
            print(f"{name}  id {rid:#04x}  lang {lang:#06x}  "
                  f"RVA {rva:#06x}  size {size:#06x}")
        return

    print("exe sha256 :", hashlib.sha256(exe).hexdigest())
    print("dll sha256 :", hashlib.sha256(dll).hexdigest())
    off, seed, salt = hidden_seed_salt(dll)
    print(f"hidden stub: dll+{off:#x}  seed={seed:#010x}  salt={salt:#010x}")
    spell = solve_spell()
    print("spell      :", spell.decode())
    decoy = b"".join(xtea_dec(b, spell) for b in DECOY_BLOCKS)
    real = b"".join(xtea_dec(b, spell) for b in REAL_BLOCKS)
    print("decoy (A)  :", decoy.rstrip(b"\x00").decode())
    print("flag  (B)  :", mask_flag(real.rstrip(b"\x00").decode(), a.reveal))


if __name__ == "__main__":
    main()