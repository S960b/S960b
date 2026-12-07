#!/usr/bin/env python3
"""Q6: read the interrupted Notepad note from the Windows 11 Notepad tab state.

The new (Windows 11) Notepad stores each open tab as a binary blob under
LocalState\\TabState\\<guid>.bin. The note text is stored as UTF-16-LE with a
few bytes of framing; extracting all printable UTF-16 text is enough.

Usage:
    python3 notepad_note.py TabState/<guid>.bin
"""
import sys

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "49a450e6-ad6a-474f-8fa8-43304e62de6d.bin"
    data = open(path, "rb").read()
    txt = data.decode("utf-16le", errors="ignore")
    # keep printable run only
    clean = "".join(ch if ch.isprintable() and ch not in "\x00" else "\n" for ch in txt)
    for line in clean.splitlines():
        line = line.strip()
        if line:
            print(line)