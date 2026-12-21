#!/usr/bin/env python3
"""Unseal the Clearloom flag from a recovered ternary secret."""
import argparse
import json
import struct

from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def serialize(s):
    return struct.pack(">H", len(s)) + b"".join(struct.pack("b", x) for x in s)


def unseal(s, ct, tag):
    material = HKDF(
        algorithm=SHA256(), length=44, salt=None, info=b"clearloom-attest-seal-v1"
    ).derive(serialize(s))
    key, nonce = material[:32], material[32:44]
    blob = bytes.fromhex(ct) + bytes.fromhex(tag)
    try:
        return ChaCha20Poly1305(key).decrypt(nonce, blob, None)
    except Exception:
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", default="bundle.json")
    parser.add_argument("--sol", default="sol.json")
    args = parser.parse_args()

    bundle = json.load(open(args.bundle, encoding="utf-8"))
    sol = json.load(open(args.sol, encoding="utf-8"))
    s = sol["s"] if isinstance(sol, dict) else sol
    sealed = bundle["sealed_flag"]
    flag = unseal(s, sealed["ct"], sealed["tag"])
    if flag is None:
        raise SystemExit("AEAD tag did not verify: wrong secret")
    text = flag.decode()
    print(text)


if __name__ == "__main__":
    main()
