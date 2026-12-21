# Clearloom (Web)

[Overview](README.md) | [Solution](solve.md) | [Русский](README.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Clearloom-35) | [Tournament](../../README.md)

**BackdoorCTF 2026 | Web | 452 points earned | Solved**

Clearloom is an advertiser-facing clean-room API. The public entry point is an edge proxy in front of the Flask application; the application talks to an internal coordinator that aggregates conversion reports and holds the sealed attestation bundle. The operator console is served through the same edge.

## What the sources reveal

- `server.py` implements registration, login, campaigns, report batches, differential-privacy summary jobs, and the operator batch-import endpoint `/api/v2/operator/attestations/import`.
- The operator route is protected by a path-scoped edge rule, but the Flask handler checks only for a normal authenticated session.
- `validate.py` checks registry URLs against a small host allowlist, then fetches the URL with `requests.post(..., allow_redirects=False)`.
- `attest_seal.py` defines the attestation bundle: an LWE instance with `m=130`, `n=100`, `q=1048583`, a ternary secret in `{-1,0,1}^100`, errors bounded by 16, and a `sealed_flag` encrypted with ChaCha20-Poly1305 under an HKDF-SHA256-derived key.

## Goal and attack chain

Reach the internal coordinator via the operator import feature, retrieve the attestation bundle, recover the ternary secret from the LWE equations, and decrypt `sealed_flag` to obtain the `flag{...}` value.

The solution has two parts: **edge authorization bypass + SSRF**, then **lattice reduction + authenticated decryption**.

## Files

- `assets/clearloom-handout.zip`: original handout archive.
- `assets/clearloom/`: extracted handout, including `server.py`, `validate.py`, `attest_seal.py`, and `requirements.txt`.
- `scripts/exploit.py`: edge path bypass, SSRF construction, and bundle retrieval.
- `scripts/lll_int.py`, `scripts/lattice_tools.py`: exact integer LLL helpers.
- `scripts/bkz_solve.py`: 231-dimensional lattice embedding and BKZ-style search for the secret.
- `scripts/unseal.py`: HKDF and ChaCha20-Poly1305 decryption.
- `scripts/README.md`: commands and dependencies.

The live host is masked as `<host>`; the flag text is masked as `flag{...}`. A full step-by-step explanation is in [solve.md](solve.md).
