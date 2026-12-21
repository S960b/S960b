# Scripts

The scripts follow the two stages of the challenge: fetch the attestation bundle through the
web chain, then recover the ternary secret from the LWE instance and unseal the flag.

Requirements:

- Python 3.10+
- `gmpy2` for large integer arithmetic in the lattice routines
- `cryptography` for the AEAD in `assets/clearloom/attest_seal.py`

Stage 1: bundle retrieval

```
python exploit.py --host http://<host>:7000 --out bundle.json
```

`exploit.py` registers an advertiser account, logs in, sends a raw HTTP request to
`/api/v2/%6fperator/attestations/import` (the percent-encoded character bypasses the path
rule at the edge while Werkzeug decodes the route), and asks the coordinator through the
backslash/allowlist SSRF for the house attestation bundle. It writes the `attestation_bundle`
object to `bundle.json`.

Stage 2: lattice attack and unseal

```
python bkz_solve.py --bundle bundle.json --out sol.json --beta 20
python unseal.py --bundle bundle.json --sol sol.json
```

`bkz_solve.py` builds the 231-dimensional Kannan embedding for the small-secret LWE instance
and runs exact integer LLL plus BKZ-style block reduction. A positive result is a row that
has the shape `[s, -e, -1]`, where `s` is ternary and every entry of `e` is in `[-16, 16]`.
`unseal.py` checks the candidate secret and decrypts `sealed_flag` with the same HKDF and
ChaCha20-Poly1305 construction as `attest_seal.py`.

The helper files are:

- `lll_int.py` - Gram matrix, exact Gram-Schmidt state and integer LLL
- `lattice_tools.py` - exact updates for row operations and adjacent swaps
- `unseal.py` - HKDF-SHA256 key derivation and AEAD decryption

The live host is never hard-coded. Pass it with `--host`; the writeup uses `<host>` instead.
