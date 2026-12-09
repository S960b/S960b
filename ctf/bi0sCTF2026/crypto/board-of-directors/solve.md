# Board of Directors: solving path

[Russian original](solve.ru.md) | [Challenge overview](README.md)

## 0. Plan

The challenge is a TCP service using a P-256 distributed key-generation (DKG) / threshold-decryption scheme. There are **N = 10** honest parties and **threshold t = 5**. The server encrypts the `CEO_TOKEN` as `enc_token`. Five valid decryption shares are required to decrypt it.

A new client can register with `user=True`. A `request_board_appeal` samples only four (`t-1`) parties; if our malicious client is sampled, the service calls `input()` to obtain our share. This both gives us a controllable ballot and exposes honest parties' responses across multiple appeal contexts.

The attack:

1. Understand `(Wi, ei, xi_pprime, zi_pprime)` and the small blinding noise in `xi_pprime = xi_prime + ei*xi`.
2. Register; make ten appeals, submitting a marker share whenever the server requests our input.
3. Collect observations across contexts and use LLL plus closest-vector decoding to recover the `xi` and `zi` secrets of enough honest participants.
4. Recover the context-dependent curve points `R` and `S` from two known secret shares and the corresponding observed `Wi`.
5. Forge five valid shares and submit `unanimous_approval`.

## 1. Protocol

`dkg.py::keygen()` creates the secret and its polynomial shares:

```python
x = randbelow(q)
X = G*x
xis = self.sharegen(x)
zis = self.sharegen(0)
Xis = {i: G*xis[i]}
Zis = {i: G*zis[i]}
skis = {i: {"i": i, "pri": (xis[i], zis[i])}}
```

`sharegen(e)` uses a polynomial of degree `t-1` with constant `e`. Encryption is Schnorr-like: choose `r`, compute `R = G*r`, `U = X*r`, derive `k = sha256(str((R,U)))`, then use AES-GCM with associated data. The ciphertext also includes context/proof elements `V`, `e`, and `r_pprime`.

For a participant `i` and decryption context `dc`:

```python
S = sha256(str((ad, dc, ctxt))) * G
Wi = xi*R + zi*S
```

Its proof includes `ei`, `xi_pprime`, and `zi_pprime`, with the same private `xi,zi` across contexts. `validatedecryptionshares` verifies the proof, and `decrypt` reconstructs the shared point from a threshold number of `Wi` values.

## 2. Malicious registration and the appeal leak

In `chall.py`, appealing increments a counter and, for the first ten appeals, selects four participants from the eleven registered clients:

```python
DC = f"BoardAppeal{S.appeals}"
interested_parties = SR.sample(S.clients, t-1)
votes = [share_to_json(ip.decryptionsharegen(DC, AD, enc_token))
         for ip in interested_parties]
```

For a user-controlled client:

```python
if self.user:
    return S.parse_share(loads(input()))
```

The probability of selection in any appeal is `4/11 ≈ 36%`. When selected, the server waits for a JSON response such as:

```json
{"i":0,"share":{"Wi":[0,0],"ei":0,"xi_pprime":0,"zi_pprime":0}}
```

The actual script supplies a valid point representation for `Wi` (the curve generator `G`) rather than arbitrary coordinates; the source's marker example is:

```python
{"i": 0,
 "share": {"Wi": [G.x, G.y], "ei": 0,
           "xi_pprime": 0, "zi_pprime": 0}}
```

The marker is included by the collection logic without being useful for decryption. Crucially, every appeal reveals three or four **honest** responses with `ei`, `xi_pprime`, and `zi_pprime`.

The blinding algorithm derives `xi_prime` and `zi_prime` using HKDF with 23-byte output each. Their magnitude is strictly below `2^184`. Thus:

```text
xi_pprime = (xi_prime + ei*xi) mod q
zi_pprime = (zi_prime + ei*zi) mod q
0 <= xi_prime, zi_prime < 2^184
```

This bounded-error relation leaks the otherwise secret shares.

## 3. Recover private shares via LLL/CVP

For the same participant in several contexts, collect pairs `(e_k, y_k)`:

```text
y_k = (e_k * x + noise_k) mod q
0 <= noise_k < 2^184
```

The `recover_small_nonce` routine in `scripts/solve_board.py`:

1. Takes at least four distinct observations.
2. Constructs a four-dimensional closest-vector lattice using a Hermite-normal-form basis over the modulus `q`.
3. LLL-reduces the basis (`delta = 3/4`).
4. Applies Babai's nearest-plane algorithm to target `y`.
5. Derives the candidate `x = close_i * inverse(e_i, q) mod q` and validates it against **all** observations with the bound `(y_k-e_k*x) mod q < 2^184`.

The same procedure yields `zi`. The supplied local checker `assets/scripts_used/verify_core.py` reportedly recovered all ten simulated participants from five samples each:

```text
secrets match skis: True
context recovered: True
validate: True
token: bi0sCTF{r3al_l0cal_t3st_flag}
```

This local token is a **test fixture**, not the live flag.

## 4. Recover context points and forge shares

For two participants with recovered `(xi,zi)` and known `Wi` within the same appeal:

```text
W_i = xi*R + zi*S
W_j = xj*R + zj*S
D = xi*zj - xj*zi
```

Solving the two-by-two system (curve arithmetic using scalar inverses):

```python
R = (zj*Wi - zi*Wj) / D
S = (-xj*Wi + xi*Wj) / D
```

`recover_context_points` checks both against all available shares in the context. To generate a consistent fake share for participant `i`:

```python
Xi = xi*G
Zi = zi*G
Wi = xi*R + zi*S
xi_prime, zi_prime = randbelow(q), randbelow(q)
Xi_prime, Zi_prime = xi_prime*G, zi_prime*G
Wi_prime = xi_prime*R + zi_prime*S
ei = H(S, Xi, Zi, Wi, Xi_prime, Zi_prime, Wi_prime) % q
xi_pprime = (xi_prime + ei*xi) % q
zi_pprime = (zi_prime + ei*zi) % q
```

Such shares pass `validatedecryptionshares`. With a threshold number of valid shares, `U = Σ(lambda_i*Wi) = x*R`, so the derived AES-GCM key matches the legitimate one.

## 5. Working exploit

`scripts/solve_board.py` performs:

1. `register` as `BoardCandidate`.
2. Ten `request_board_appeal` calls, answering with the marker when asked.
3. `recover_party_secrets` over accumulated observations.
4. `recover_context_points` for the final appeal.
5. `make_decryption_share` and `unanimous_approval`.
6. Parse the server response for `bi0sCTF{...}`.

```bash
pip install -r assets/requirements.txt
python scripts/solve_board.py HOST PORT --attempts 3 --timeout 60
```

Recorded live run (`3.111.13.29:36563`):

```text
[*] Attempt 1: connecting
[*] Appeal 1/10: collected 4 honest shares
...
[*] Appeal 10/10: collected 4 honest shares
[+] Recovered share for party 1: 6 samples
[+] Recovered share for party 5: 6 samples
[+] Recovered share for party 8: 4 samples
[+] Server response: {"decrypted_token":
 "bi0sCTF{1_ju5t_h0p3_7h1s_ch4l1_w4s_3nj0y4b13_4t_7h3_l3a5t}"}
```

The original report notes that three recovered party secrets were sufficient in that run to form the five submitted entries. The exact handling of repeated party indexes is defined by the original script and the service, rather than by a generic threshold-security assumption.

## 6. Verification

- A local simulation with the genuine `dkg.py` recovered shares matching `skis`, reconstructed the context, passed share validation, and decrypted a test token.
- The live server returned the actual `decrypted_token`:

```text
bi0sCTF{1_ju5t_h0p3_7h1s_ch4l1_w4s_3nj0y4b13_4t_7h3_l3a5t}
```

## 7. Failed approaches

- Direct decryption requires five correct `Wi` values; computing the P-256 discrete logarithm is not a viable shortcut.
- Randomly invented decryption shares do not reconstruct `U = x*R`.
- Appeals deliberately return only `t-1 = 4` shares, one below the threshold.
- Brute-forcing a 184-bit blinder is infeasible; the bounded-error lattice attack is necessary.

## 8. Summary

The DKG implementation reveals decryption responses with a linear private-share term plus an unusually **small 184-bit blinder**. The server supplies multiple contexts, and a malicious registered participant can affect collection. LLL/CVP extracts private shares from the bounded error, two known shares recover the context points, and forged proof-valid shares complete threshold decryption.

## 9. Lessons

- User-injected participants in a threshold protocol must be validated before their submissions enter trusted collection.
- Reusing secrets with small linear masking terms over many observable challenges can turn cryptographic secrecy into a lattice problem.
- A local reproduction with known `skis` is essential for testing recovery, context reconstruction, and proof validation before attacking the live instance.
