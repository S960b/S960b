#!/usr/bin/env python3
"""Verify and decrypt the 64-byte Unlock Ping-Pong Warp blob from Mario.exe.

The blob is stored in the .NET static storage (_x875b1c, field RID 120):

    iv[16] || AES-CTR ciphertext[32] || HMAC-SHA256 tag[16]

Key derivation recovered from the unlock method (_xfcff3a, RID 14):

    h    = SHA256(key + ":" + token.lower())
    kenc = SHA256(b"WIN_ENC:" + h)
    kmac = SHA256(b"WIN_MAC:" + h)
    tag  = HMAC-SHA256(kmac, iv || ciphertext)[:16]

AES-CTR uses a 128-bit big-endian counter starting at int.from_bytes(iv, "big").
The 32-byte plaintext is the WARP STAGE 1 config (marker 'W' = 0x57).

Usage:
    python3 scripts/02_decrypt_warp_blob.py [stage1_key] [dos_win_token]
Needs:
    pip install pycryptodome
"""
import hashlib
import hmac
import sys

from Crypto.Cipher import AES

BLOB = bytes.fromhex(
    "c5775716cdf3e901ed5218baf44d2bc78d8808b3ddb4e4c6d4b7b1cc39ab743c"
    "449b0271ad382c197c2da61c908a531ed30b69fc3e746a973e468e30b70650fa"
)
KEY_DEFAULT = "a9f597a8c6860148b74406034b152096"
TOKEN_DEFAULT = "a9fd0a7f8b5304fc"

FIELD_POS = [
    ("W (marker)", 0),
    ("F77", 1),
    ("F78", 2),
    ("F79", 3),
    ("F80 (level)", 4),
    ("reqBig", 5),
    ("F82 (enemy mask)", 6),
    ("F83 (coins)", 7),
    ("F84 (min column)", 24),
    ("F85", 25),
    ("F86 (power-up col)", 26),
    ("F87 (power-up row)", 27),
]


def decrypt(key, token):
    iv, ct, tag = BLOB[:16], BLOB[16:48], BLOB[48:64]
    h = hashlib.sha256((key.strip() + ":" + token.strip().lower()).encode()).digest()
    kenc = hashlib.sha256(b"WIN_ENC:" + h).digest()
    kmac = hashlib.sha256(b"WIN_MAC:" + h).digest()

    calc = hmac.new(kmac, iv + ct, hashlib.sha256).digest()
    mac_ok = hmac.compare_digest(calc[:16], tag)
    print(f"key                   {key}")
    print(f"token                 {token}")
    print(f"HMAC-SHA256[:16]      {calc[:16].hex()}")
    print(f"stored tag            {tag.hex()}")
    print(f"MAC valid             {mac_ok}")
    if not mac_ok:
        return None

    out = bytearray()
    counter = int.from_bytes(iv, "big")
    for off in range(0, 32, 16):
        block = AES.new(kenc, AES.MODE_ECB).encrypt(counter.to_bytes(16, "big"))
        out += bytes(a ^ b for a, b in zip(ct[off:off + 16], block))
        counter = (counter + 1) & ((1 << 128) - 1)
    plain = bytes(out)
    print(f"plaintext ({len(plain)} bytes)  {plain.hex()}")
    for name, pos in FIELD_POS:
        print(f"  {name:20s} {plain[pos]}")
    print(f"  {'F96 (seed)':20s} {plain[8:24].hex()}")
    print(f"  {'tail':20s} {plain[28:].hex()}")
    return plain


def main():
    key = sys.argv[1] if len(sys.argv) > 1 else KEY_DEFAULT
    token = sys.argv[2] if len(sys.argv) > 2 else TOKEN_DEFAULT
    plain = decrypt(key, token)
    if plain is None:
        sys.exit(1)
    expected = bytes.fromhex("57160a002501ff09e49d0eff219aea8f2c72090a27a20fb038000d0900000000")
    print(f"matches expected STAGE 1 config: {plain == expected}")


if __name__ == "__main__":
    main()
