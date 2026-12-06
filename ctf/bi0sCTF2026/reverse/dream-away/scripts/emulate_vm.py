#!/usr/bin/env python3
"""Emulate dr34m_lib.dll (ARM64) VM step-by-step with Unicorn.

The DLL living inside DR34M.exe is a PE with Machine = 0x8664 but AArch64 code.
`dispatcher` decrypts 8 bytes of a guest ARM64 program, injects them at
0x180001000 and runs them on a fiber; each call advances the VM by 1-2
instructions.  This harness reimplements SwitchToFiber, stubs the imports and
lets the guest program run to completion.

Usage:
  python3 emulate_vm.py [DR34M.exe] [--seed 0xea223344] [--salt 0xc2b2ae35]
                        [--spell nN0IvjJzQO60pFdq] [--steps 6000]
"""
import argparse
import re
import struct
from pathlib import Path

from unicorn import (Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM,
                     UC_HOOK_CODE, UC_HOOK_MEM_READ_UNMAPPED)
from unicorn.arm64_const import *

DLL_OFF, DLL_LEN = 0x2EA0, 27648
BASE, STACK, FSTACK = 0x180000000, 0x30000000, 0x38000000
STUB = BASE + 0x20000
SENTINEL = 0xDEADBEEF
IMPORTS = [
    "FlushInstructionCache", "GetCurrentProcess", "GetCurrentProcessId",
    "GetCurrentThreadId", "GetSystemTimeAsFileTime", "IsProcessorFeaturePresent",
    "LoadLibraryA", "QueryPerformanceCounter", "RtlLookupFunctionEntry",
    "RtlVirtualUnwind", "SetUnhandledExceptionFilter", "TerminateProcess",
    "UnhandledExceptionFilter", "ConvertThreadToFiber", "CreateFiber",
    "InitializeSListHead", "RtlCaptureContext", "SwitchToFiber",
]


class Vm:
    def __init__(self, dll: bytes):
        self.dll = dll
        self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        mu = self.mu
        mu.mem_map(BASE, 0x40000)
        mu.mem_map(STACK, 0x20000)
        mu.mem_map(FSTACK, 0x200000)
        mu.mem_map(0x40000000, 0x1000)
        self._load_image()
        self._patch_pac()
        self._build_stubs()
        self.main_ctx = self.fiber_ctx = None
        self.fiber_started = False
        self.fiber_start, self.fiber_param = 0x180001000, 0
        mu.hook_add(UC_HOOK_CODE, self._on_code)

    # ---- setup -------------------------------------------------------
    def _load_image(self):
        b = self.dll
        pe = struct.unpack("<I", b[0x3C:0x40])[0]
        nsec = struct.unpack("<H", b[pe + 6:pe + 8])[0]
        opt = struct.unpack("<H", b[pe + 20:pe + 22])[0]
        so = pe + 24 + opt
        for i in range(nsec):
            s = b[so + i * 40: so + (i + 1) * 40]
            vs, va, rs, ra = struct.unpack("<IIII", s[8:24])
            self.mu.mem_write(BASE + va, b[ra:ra + min(rs, vs)])

    def _patch_pac(self):
        # pointer-auth instructions are no-ops for us; Unicorn may reject them
        text = bytearray(self.dll[0x600:0x600 + 8262])
        for off in range(0, len(text) - 3, 4):
            w = int.from_bytes(text[off:off + 4], "little")
            if 0xDAC10000 <= (w & 0xFFFFF000) <= 0xDAC13FFF and (w & 0x1F) == 0x1F:
                text[off:off + 4] = (0xD503201F).to_bytes(4, "little")
        self.mu.mem_write(BASE + 0x2000, bytes(text))

    def _build_stubs(self):
        for i in range(64):
            self.mu.mem_write(STUB + i * 4, (0xD65F03C0).to_bytes(4, "little"))
        for i, _ in enumerate(IMPORTS):
            self.mu.mem_write(BASE + 0x6000 + i * 8, struct.pack("<Q", STUB + i * 4))

    # ---- fiber scheduler --------------------------------------------
    _REGS = [UC_ARM64_REG_X0 + i for i in range(31)] + [
        UC_ARM64_REG_SP, UC_ARM64_REG_LR, UC_ARM64_REG_PC]

    def _save(self):
        c = {r: self.mu.reg_read(r) for r in self._REGS}
        c["nzcv"] = self.mu.reg_read(UC_ARM64_REG_NZCV)
        return c

    def _restore(self, c):
        for r, v in c.items():
            if r == "nzcv":
                self.mu.reg_write(UC_ARM64_REG_NZCV, v)
            else:
                self.mu.reg_write(r, v)

    def _on_code(self, mu, addr, size, _):
        if STUB <= addr < STUB + 0x100:
            idx = (addr - STUB) // 4
            name = IMPORTS[idx] if idx < len(IMPORTS) else f"imp{idx}"
            if name == "CreateFiber":
                self.fiber_start = mu.reg_read(UC_ARM64_REG_X1)
                self.fiber_param = mu.reg_read(UC_ARM64_REG_X2)
                mu.reg_write(UC_ARM64_REG_X0, 0x55550010)
            elif name == "ConvertThreadToFiber":
                mu.reg_write(UC_ARM64_REG_X0, 0x55550000)
            elif name == "GetCurrentProcess":
                mu.reg_write(UC_ARM64_REG_X0, 0xFFFFFFFFFFFFFFFF)
            elif name == "SwitchToFiber":
                self._switch(mu.reg_read(UC_ARM64_REG_X0))
                return
            else:
                mu.reg_write(UC_ARM64_REG_X0, 0)
            mu.reg_write(UC_ARM64_REG_PC, mu.reg_read(UC_ARM64_REG_LR))
            return
        if addr == SENTINEL:
            mu.emu_stop()

    def _switch(self, target):
        mu = self.mu
        lr = mu.reg_read(UC_ARM64_REG_LR)
        cur = self._save()
        cur[UC_ARM64_REG_PC] = lr          # resume after the call
        if target == 0x55550010:           # main -> fiber
            self.main_ctx = cur
            if not self.fiber_started:
                self.fiber_started = True
                mu.reg_write(UC_ARM64_REG_X0, self.fiber_param)
                mu.reg_write(UC_ARM64_REG_SP, FSTACK + 0x1F0000)
                mu.reg_write(UC_ARM64_REG_PC, self.fiber_start)
                mu.reg_write(UC_ARM64_REG_LR, 0)
            else:
                self._restore(self.fiber_ctx)
        elif target == 0x55550000:         # fiber -> main
            self.fiber_ctx = cur
            self._restore(self.main_ctx)

    # ---- API ---------------------------------------------------------
    def call(self, fn, args=(), maxins=200_000):
        mu = self.mu
        mu.reg_write(UC_ARM64_REG_SP, STACK + 0x18000)
        mu.reg_write(UC_ARM64_REG_LR, SENTINEL)
        for i, a in enumerate(args):
            mu.reg_write(UC_ARM64_REG_X0 + i, a & 0xFFFFFFFFFFFFFFFF)
        mu.reg_write(UC_ARM64_REG_PC, fn)
        try:
            mu.emu_start(fn, SENTINEL, count=maxins)
        except UcError as e:
            return ("ERR", str(e))
        return ("OK", mu.reg_read(UC_ARM64_REG_X0))

    def init(self, spell, seed, salt):
        self.main_ctx = self.fiber_ctx = None
        self.fiber_started = False
        self.mu.mem_write(0x40000000, spell.ljust(16, b"\0"))
        r = self.call(BASE + 0x26D0, (seed, 0x40000000, salt & 0xFFFFFFFF, 0))
        return r

    def step(self):
        return self.call(BASE + 0x2758)

    def run(self, steps):
        for i in range(steps):
            r = self.step()
            if r[1] != 0:
                return i + 1, r
        return steps, ("limit", 0)

    def strings(self):
        out = []
        for base, size in ((BASE, 0x40000), (FSTACK, 0x200000)):
            mem = bytes(self.mu.mem_read(base, size))
            out += [(base + m.start(), m.group())
                    for m in re.finditer(rb"[ -~]{6,}", mem)]
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exe", nargs="?", default="DR34M.exe")
    ap.add_argument("--seed", type=lambda s: int(s, 0), default=0xEA223344)
    ap.add_argument("--salt", type=lambda s: int(s, 0), default=0xC2B2AE35)
    ap.add_argument("--spell", default="nN0IvjJzQO60pFdq")
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--reveal", action="store_true",
                    help="print the full flag instead of a masked one")
    a = ap.parse_args()

    exe = Path(a.exe).read_bytes()
    vm = Vm(exe[DLL_OFF:DLL_OFF + DLL_LEN])
    print("initialize:", vm.init(a.spell.encode(), a.seed, a.salt))
    n, r = vm.run(a.steps)
    print(f"dispatcher steps: {n}, last={r}")
    for addr, s in vm.strings():
        s = bytes(s)
        if b"bi0s" in s and not a.reveal:
            keep, tail = 15, 9
            s = s[:keep] + b"..." + s[-tail:]
        if b"n1ght" in s or b"bi0s" in s or s.strip() in (b"YAY", b"NAH", b"WRONG"):
            print(hex(addr), s)


if __name__ == "__main__":
    main()
