#!/usr/bin/env python3
"""Recover creation timestamps from an NTFS INDX ($I30) block.

Usage:
    python3 indx_creation.py Downloads/$I30

The $I30 is the directory index of a folder. On disk it is a sequence of INDX
records (one per 4096-byte block); each record starts with the signature
"INDX", a fixup array, an INDEX_HEADER and then a list of INDEX_ENTRY records.
Every INDEX_ENTRY points at a FILE_NAME attribute that carries four FILETIMEs
(created / modified / mft-changed / accessed) in 100 ns units since 1601-01-01
and the file name as UTF-16-LE.

This script walks the real structures (fixup application, INDEX_HEADER, entry
chain, FILE_NAME layout) instead of guessing which FILETIME belongs to which
string. The created time of the entry named `flyWithMe.zip` is the Q1 answer.
"""
import struct
import sys
import datetime

FT_EPOCH = datetime.datetime(1601, 1, 1)


def filetime(value):
    if value == 0:
        return None
    try:
        return FT_EPOCH + datetime.timedelta(microseconds=value // 10)
    except OverflowError:
        return None


def apply_fixup(block):
    """Apply the update sequence array (USA) so the block is readable."""
    usa_off, usa_cnt = struct.unpack_from("<HH", block, 4)
    if usa_cnt == 0:
        return block
    data = bytearray(block)
    usn = data[usa_off:usa_off + 2]
    for i in range(1, usa_cnt):
        pos = i * 512 - 2
        if pos + 2 <= len(data) and data[pos:pos + 2] == usn:
            data[pos:pos + 2] = data[usa_off + i * 2:usa_off + i * 2 + 2]
    return bytes(data)


def parse_file_name(attr):
    """Decode a FILE_NAME attribute value (without the attribute header).

    Layout (see ntfs.h FILE_NAME): parent ref (8), creation (8), last
    modification (8), last change (8), last access (8), allocated size (8),
    real size (8), file flags (4), reparse tag (4), name length (1),
    namespace (1), then the name as UTF-16-LE starting at 0x42.
    """
    parent_ref = struct.unpack_from("<Q", attr, 0)[0]
    ctime, mtime, mft_time, atime = struct.unpack_from("<QQQQ", attr, 8)
    alloc, real = struct.unpack_from("<QQ", attr, 0x28)
    name_len = attr[0x40]
    ns = attr[0x41]
    name = attr[0x42:0x42 + name_len * 2].decode("utf-16le", errors="replace")
    return {
        "name": name,
        "namespace": ns,
        "created": filetime(ctime),
        "modified": filetime(mtime),
        "mft": filetime(mft_time),
        "accessed": filetime(atime),
        "size": real,
    }


def entries(block):
    """Yield FILE_NAME entries from one INDX record."""
    if block[:4] != b"INDX":
        return
    block = apply_fixup(block)
    # INDEX_HEADER sits at 0x18: entries offset (relative to 0x18), total size,
    # allocated size, flags.
    first_entry_rel, _total, _alloc, _flags = struct.unpack_from("<IIII", block, 0x18)
    pos = 0x18 + first_entry_rel
    while pos + 0x10 <= len(block):
        file_ref, entry_len, key_len, eflags = struct.unpack_from("<QHHH", block, pos)
        if entry_len == 0 or pos + entry_len > len(block):
            break
        if eflags & 0x02:                        # last entry, no key
            break
        # In a directory index the key of every entry IS the FILE_NAME value
        # (parent reference first, then the four FILETIMEs), stored without
        # an attribute header.
        key = block[pos + 0x10:pos + 0x10 + key_len]
        if len(key) >= 0x42:
            yield parse_file_name(key)
        pos += entry_len


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "$I30"
    data = open(path, "rb").read()
    print("%-24s %-6s %-26s %-26s %-26s" % ("name", "ns", "created", "modified", "mft"))
    for off in range(0, len(data), 4096):
        block = data[off:off + 4096]
        for e in entries(block):
            fmt = lambda d: d.strftime("%Y-%m-%d %H:%M:%S.%f") if d else "-"
            print("%-24s %-6d %-26s %-26s %-26s" % (
                e["name"], e["namespace"], fmt(e["created"]),
                fmt(e["modified"]), fmt(e["mft"])))


if __name__ == "__main__":
    main()
