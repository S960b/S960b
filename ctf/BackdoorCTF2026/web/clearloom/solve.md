# Clearloom: solving path

[Overview](README.md) | [Solution](solve.md) | [Русский](solve.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Clearloom-35) | [Tournament](../../README.md)

## 0. The whole plan, before any details

The challenge looked like a web task at the entrance and a lattice task at the exit. The chain is:

1. Read the Flask sources and enumerate the live API routes.
2. Notice that the operator endpoint is blocked only at the edge by a path rule.
3. Bypass that path rule with a percent-encoded character.
4. Abuse the registry-import feature as SSRF to reach the internal coordinator.
5. Discover the coordinator's `/reconcile` route and request the attestation bundle.
6. Recognize the returned benchmark values as decoys and treat the bundle as an LWE instance.
7. Recover the ternary secret `s` with lattice reduction.
8. Unseal `sealed_flag` with the recovered secret.

The live host is shown as `<host>`. Flag-like values are masked as `flag{...}`.

## 1. Recon: the application and the edge

`server.py` is a Flask API with sessions, campaigns, report batches, DP summary jobs, and one operator route:

```text
POST /api/v2/operator/attestations/import
```

A source comment says operator authorization is enforced at the edge with a path-scoped rule, while the Flask handler itself only calls `require_session()`. Registering a normal advertiser account and checking `/api/v2/me` confirmed role `advertiser`.

A direct POST to `/api/v2/operator/attestations/import` with the advertiser session cookie returned:

```http
HTTP/1.1 403 FORBIDDEN
Content-Type: application/json
Content-Length: 21

{"error":"forbidden"}
```

That response had no `Server: gunicorn` header, unlike ordinary API responses. The 403 originated at the edge proxy, not Flask. Paths beginning with `/api/v2/operator` and `/console` were blocked. Double slashes, trailing slashes, and dot segments were normalized before checking and remained blocked.

The JavaScript frontend showed the operator page calling only:

```javascript
fetch('/api/v2/operator/attestations/import', {method: 'POST', ...})
```

## 2. Bypass the edge with a percent-encoded letter

The edge matched the raw or partially normalized path; Flask/Werkzeug decoded the path after forwarding. Percent-encoding the first `o` in `operator` bypassed the edge rule:

```http
POST /api/v2/%6fperator/attestations/import
```

The proxy no longer recognized `/operator`, but Werkzeug decoded `%6f` to `o` and dispatched to the intended handler.

With an ordinary advertiser session and empty JSON body `{}`, the backend replied:

```http
HTTP/1.1 400 BAD REQUEST

{"error":"url_required"}
```

This error comes from the actual import handler in `server.py`, proving the bypass worked.

**Client detail:** Python's `requests` normalized the encoded path back to `/operator` while preparing the request. The exploit therefore uses `http.client` to preserve the encoded path; a raw socket or `curl --path-as-is` also works.

## 3. SSRF through the registry import

The import handler accepts JSON fields `url` and `payload`. It validates the URL and then performs a server-side POST. The relevant code from `validate.py` is:

```python
parsed = urlparse(url)
if parsed.scheme not in ("http", "https"):
    return False, "unsupported_scheme"
host = parsed.hostname
if host not in REGISTRY_ALLOWLIST:
    return False, "target_not_allowed"
```

The allowlist contains `.example` domains. Normal requests to those hosts failed to resolve, returning `502 registry_fetch_failed`. The vulnerability is a **parser disagreement**: validation calls `urllib.parse.urlparse`, while the subsequent HTTP client uses `requests`/urllib3.

The URL used in the original exploit is:

```text
http://coord:8002\@registry.clearloom-attest.example/../reconcile
```

The validation parser treats the final `@registry.clearloom-attest.example` as the user-info/host separator, so `parsed.hostname` is allowlisted. The HTTP client instead treats the backslash as an authority delimiter and connects to the internal hostname `coord:8002`. Path normalization removes the injected segment and targets the desired route.

The coordinator address was not guessed: `server.py` configured its default `CL_COORD_URL` as `http://coord:8002`.

Initial probing found the internal services `app:8001`, `edge:8000`, and `coord:8002`. Only the coordinator was needed.

## 4. Discover /reconcile and the hidden mode

The public application uses the coordinator's `POST /aggregate` route. Through SSRF, `/aggregate` returned a noisy total, `/healthz` responded `405 method_not_allowed` for POST, and most guessed routes returned `404 not_found`.

Enumerating likely names (using a fresh advertiser account when import rate limits were exhausted) revealed:

```text
POST /reconcile
```

An empty JSON request returned:

```json
{
  "mode": "ledger_delta",
  "noised_delta": 0,
  "reconcile_profile": "ledger_delta",
  "status": "reconciled",
  "supported_modes": {
    "profiles": ["ledger_delta", "bucket_rollup", "noised_summary", "dp_histogram"],
    "verbose": {
      "field": "mode",
      "mode": "attestation_verify",
      "note": "attestation verification; emits the registry attestation bundle. Not selectable via reconcile_profile."
    }
  }
}
```

The verbose response reveals both the field and the selector. Sending `{"mode":"attestation_verify"}` returned `400 subject_required`. Adding the subject succeeded:

```json
{"mode":"attestation_verify","subject":"house"}
```

The result contained `registry_response -> registry_response -> attestation_bundle` and an `_audit` block with a decoy benchmark `flag{...}` instructing us to keep reducing, plus a `continuation_token`. Submitting that token to `/api/v2/registry/continue` produced another decoy. Neither was the actual challenge flag; the target was the encrypted `sealed_flag` inside the bundle.

## 5. Attestation bundle: an LWE instance

The bundle includes:

```text
A           130 x 100 integer matrix modulo q
b           length-130 vector
q           1048583, prime
m           130
n           100
e_bound     16
scheme      "lwe"
sealed_flag {"ct": "...", "tag": "..."}
```

The equations are:

```text
b = A*s + e (mod q)
s in {-1,0,1}^100
|e_i| <= 16
```

The handout's `attest_seal.py` states that `s` is serialized as a 2-byte big-endian length and then signed bytes, in index order `j=0,...,n-1`. HKDF-SHA256 with info `clearloom-attest-seal-v1` produces 44 bytes. The first 32 form the ChaCha20-Poly1305 key, the last 12 form its nonce. Decrypt with `ChaCha20Poly1305(key).decrypt(nonce, ct+tag, None)`.

## 6. Lattice embedding and why simple LLL was insufficient

For a known tiny secret, the natural embedding has dimension `n+m+1=231`:

- For each secret coordinate `j`, add a row `[e_j | A[:,j] | 0]`.
- For each equation `i`, add `[0 | q*e_i | 0]`.
- Add the final row `[0 | b | 1]`.

A signed linear combination gives a planted vector:

```text
[s, A*s - b + q*z, -1] = [s, -e, -1]
```

Its length is approximately `sqrt(100*2/3 + 130*85) ~= 105`. The determinant is `q^130`, giving a Gaussian-heuristic length of roughly 9000. The target is around 85 times shorter than a typical short vector.

The first exact integer LLL implementation maintained Gram-Schmidt state using `d` and `lambda` values with `delta=0.75`. It finished after roughly **532 seconds**, but the reduced basis still had many vectors of length `q` and did not reveal the target. Floating-point LLL was faster but numerically unstable because some Gram-Schmidt norms became smaller than one while basis vectors contained million-scale coefficients.

The revised implementation uses **BKZ-style block reduction** on top of exact integer state:

1. For each block `K .. K+beta-1`, enumerate coefficient vectors with `c_0=1` and a projected length below the first Gram-Schmidt norm.
2. Maintain exact `d`/`lambda` updates after adjacent swaps and row additions.
3. After replacing row `K`, run LLL over the local range and continue the tour.

## 7. Measurements and successful recovery

Four `beta=15` tours with local `delta=0.75`, followed by eight `beta=20` tours with `delta=0.75`, reduced the maximum row norm from about `3.7e6` to `1.5e6`, but still did not yield `[s,-e,-1]`. Individual tours took roughly 45–80 seconds.

A global `delta=0.99` LLL pass ran for over 400 seconds and timed out. Changing only the **local BKZ-block LLL** to `delta=0.99`, with checkpoints after insertion, finally found the target at block `K=218` after roughly **586 seconds**.

The target appeared at basis row 0. All 100 recovered secret coordinates were in `{-1,0,1}`; the largest absolute residual was **16**, exactly the supplied error bound.

The solver independently recomputed `b - A*s (mod q)` and checked every centered error was in `[-16,16]` before saving `sol.json`. This equation check is stronger than accepting an arbitrary short lattice row.

## 8. Unseal the flag

The recovered secret was passed to `attest_seal.unseal(s, ct, tag)`. ChaCha20-Poly1305 tag verification succeeded, producing readable flag bytes in `flag{...}` format. The real flag text is deliberately masked in the supplied write-up.

A wrong secret produces `None` because AEAD authentication fails. Thus the successful unseal is an independent cryptographic check in addition to the LWE residual bounds.

## 9. Commands

Requirements: Python 3.10+, `gmpy2` for lattice arithmetic, `cryptography` for ChaCha20-Poly1305.

```bash
# From the challenge directory
python scripts/exploit.py --host http://<host>:7000 --out bundle.json
python scripts/bkz_solve.py --bundle bundle.json --out sol.json --beta 20
python scripts/unseal.py --bundle bundle.json --sol sol.json
```

The live challenge server is no longer assumed available; these commands describe the original workflow and have not been independently rerun against a new instance during publication.

## 10. Failed approaches

- Direct operator import: 403 at the edge.
- Double slash, dot segments, trailing slash, or changed case: normalized/rejected.
- Using `requests` to send `%6f`: its URL preparation decoded the path.
- Using allowlisted registry hostnames normally: DNS failed.
- Guessing coordinator routes without `/reconcile`: mostly 404.
- Trusting the audit benchmark or continuation token: deliberate decoys.
- Floating-point LLL: unstable at dimension 231.
- Global LLL with `delta=0.99`: prohibitively slow.
- BKZ tours with `delta=0.75` alone: target not exposed in the available runtime.

## 11. What mattered

The edge blocked an operator path spelling, not the backend's decoded route. The importer validated one URL parser but fetched with another, enabling SSRF into `coord:8002`. The verbose coordinator response revealed `attestation_verify`, exposing a ternary-secret LWE bundle. Exact-integer BKZ reduction recovered the seed vector, and HKDF-SHA256 plus authenticated ChaCha20-Poly1305 decryption unsealed the flag.

Two correctness checks are essential: verify every residual in `b-A*s` is within `[-16,16]`, and require the AEAD tag to verify before accepting a decrypted flag.
