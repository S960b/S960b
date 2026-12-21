#!/usr/bin/env python3
"""Probe challenge.exe: wrong keys give a small flagN stub, the Stage 1 Key gives the real PE.

Usage:
    python3 scripts/01_probe_challenge.py /path/to/challenge.exe
    python3 scripts/01_probe_challenge.py /path/to/challenge.exe <32-hex key> [more keys ...]
"""
import argparse
import hashlib
import subprocess
import tempfile
from pathlib import Path

DEFAULT_KEYS = [
    ("wrong", "00000000000000000000000000000000"),
    ("stage1", "a9f597a8c6860148b74406034b152096"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("challenge", help="path to challenge.exe (23,301,120 bytes, not in this archive)")
    ap.add_argument("keys", nargs="*", help="optional 32-hex keys to try")
    args = ap.parse_args()

    keys = [(k, k) for k in args.keys] if args.keys else DEFAULT_KEYS
    exe = str(Path(args.challenge).resolve())
    for label, key in keys:
        with tempfile.TemporaryDirectory(prefix="probe_chal_") as td:
            try:
                p = subprocess.run(
                    [exe],
                    input=key.encode() + b"\n",
                    cwd=td,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=120,
                )
            except subprocess.TimeoutExpired:
                print(f"{label:8s} timeout after 120 s")
                continue
            out = Path(td) / "Mario.exe"
            if not out.exists():
                print(f"{label:8s} rc={p.returncode} no Mario.exe; stdout={p.stdout[:120]!r}")
                continue
            data = out.read_bytes()
            is_pe = False
            if data[:2] == b"MZ" and len(data) > 0x40:
                e_lfanew = int.from_bytes(data[0x3C:0x40], "little")
                is_pe = data[e_lfanew:e_lfanew + 4] == b"PE\x00\x00"
            kind = "PE32" if is_pe else "stub"
            print(
                f"{label:8s} rc={p.returncode} Mario.exe={len(data)} bytes "
                f"{kind} sha256={hashlib.sha256(data).hexdigest()}"
            )
            if not is_pe:
                print(f"         content: {data[:40]!r}")


if __name__ == "__main__":
    main()
