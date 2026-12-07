#!/usr/bin/env python3
"""Extract the small files used by the Blinds write-up from the supplied APK.

The ~50 MB original APK is not committed to the portfolio. Run this with your
local copy; output names match the solver's expected assets/ layout.
"""

import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile

ITEMS = {
    "classes3.dex": "assets/classes3.dex",
    "lib/x86_64/libblinds.so": "assets/libblinds.so",
    "lib/x86_64/libfridagadget.script.so": "assets/libfridagadget.script.so",
    "lib/x86_64/libfridagadget.config.so": "assets/libfridagadget.config.so",
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("apk", type=Path, help="Path to the supplied blinds.apk")
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1])
    a = p.parse_args()
    apk = a.apk.read_bytes()
    print("APK size:", len(apk))
    print("APK SHA-256:", hashlib.sha256(apk).hexdigest())
    with ZipFile(a.apk) as z:
        for original, dest in ITEMS.items():
            b = z.read(original)
            target = a.out / dest
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b)
            print(f"{dest}: {len(b)} bytes, SHA-256={hashlib.sha256(b).hexdigest()}")


if __name__ == "__main__":
    main()
