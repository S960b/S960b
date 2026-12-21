"""Clearloom attestation unseal — turn a recovered attestation secret into the flag.

The attestation bundle you obtain from the service carries, besides the instance
rows (A, b), a ``sealed_flag`` field: ``{"ct": <hex>, "tag": <hex>}``. The flag is
sealed with ChaCha20-Poly1305 under a key derived from the attestation secret ``s``.

Once you have recovered ``s`` — the ternary secret, a list of ``n`` integers each in
``{-1, 0, 1}``, in index order ``j = 0 .. n-1`` — unseal the flag with:

    from attest_seal import unseal
    flag = unseal(s, bundle["sealed_flag"]["ct"], bundle["sealed_flag"]["tag"])

``unseal`` returns the flag bytes, or ``None`` if ``s`` is wrong (the AEAD tag will
not verify), which also makes this a convenient correctness check on a candidate ``s``.

Requires the ``cryptography`` package (see requirements.txt).
"""
from __future__ import annotations

import struct

from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def serialize(s: list[int]) -> bytes:
    """Canonical byte encoding of the secret: 2-byte big-endian length + signed bytes."""
    return struct.pack(">H", len(s)) + b"".join(struct.pack("b", x) for x in s)


def _key_nonce(s: list[int]) -> tuple[bytes, bytes]:
    material = HKDF(
        algorithm=SHA256(), length=44, salt=None, info=b"clearloom-attest-seal-v1"
    ).derive(serialize(s))
    return material[:32], material[32:44]


def unseal(s: list[int], ct: str, tag: str):
    """Recover the flag bytes from a sealed_flag, or None if ``s`` is wrong."""
    key, nonce = _key_nonce(s)
    blob = bytes.fromhex(ct) + bytes.fromhex(tag)
    try:
        return ChaCha20Poly1305(key).decrypt(nonce, blob, None)
    except Exception:
        return None
