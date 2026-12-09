# frostyy: solving path

[Russian original](solve.ru.md) | [Challenge overview](README.md)

## 0. Complete plan

The challenge is a TCP service (`socat` running `python3 challenge.py`) implementing a FROST2-like threshold signature protocol with **n = 4** and **threshold = 3**.

The service selects honest parties `h0,h1` and compromised parties `c0,c1`. Its opening banner includes the verification key, a message, the compromised parties' **secret shares** `x_c0,x_c1`, one PPO token (nonce commitment pair) for each honest party, and access to a single PSignO request that signs only on behalf of `h0`. Finally, the service accepts a claimed complete `(R,z)` signature and checks it with `FROST2.verify`.

The goal is to forge a threshold signature with only **one** honest partial signature and two compromised shares. We exploit the malicious leader's ability to forge the nonce commitment for `c0`. Let the signing and target interpolation sets be:

```text
S = {h0,h1,c0}       set used for the honest partial-sign request
T = {h0,c0,c1}       desired full-signature interpolation set
rho = lambda(h0,T) * inverse(lambda(h0,S)) mod q
```

By canceling the other signers' contributions in the aggregate commitment, we force it to be a `rho` power of the contribution for `h0`. This makes it possible to rescale the sole honest partial signature and complete it with our compromised shares.

## 1. Protocol in frost2.py

The multiplicative group uses a 2048-bit RFC 3526 prime `p`, subgroup order `q = (p-1)/2`, and generator `g = 2`. Shamir shares are `sk_i = f(i) mod q`, with verification key `vk = g^f(0)`.

Each party's PPO nonce commitment is:

```text
P_i = (A_i,B_i) = (g^r_i, g^s_i) mod p
```

The request binds the message, signing set, and all commitments through:

```text
d = H1(vk, encode(message, S, {P_i}))
R = product over i in S of (A_i * B_i^d) mod p
c = H2(vk, message, R)
```

A party's partial signature is:

```text
z_i = r_i + d*s_i + c*lambda(i,S)*sk_i  (mod q)
```

The final Schnorr-style verifier checks:

```text
g^z == R * vk^c   (mod p)
```

`PSignO(h0,request)` signs with the Lagrange coefficient `lambda(h0,S)`. After the query, the service tracks `S2`, the honest parties that actually produced a partial signature, and `S3`, honest parties whose **genuine** PPO tokens were included in the request.

The anti-triviality check compares `S2 == S3` and `len(S2) >= h`, with `h = threshold - len(corrupt)`. We include the genuine PPO commitments of *both* honest parties, so `S3={h0,h1}`, whereas `S2={h0}`: this construction does not trigger the same-set criterion.

## 2. Forging the leader's commitment

The ideal secret-term contribution for the target interpolation set `T` is:

```text
c * (lambda(h0,T)*x_h0 + lambda(c0,T)*x_c0 + lambda(c1,T)*x_c1)
```

However, we only receive a partial signature from `h0`, calculated under coefficient `lambda(h0,S)`. Define `rho=lambda(h0,T)/lambda(h0,S)` modulo `q` and submit the following forged PPO pair for `c0`:

```text
A_c0 = A_h0^(rho-1) * A_h1^(-1) mod p
B_c0 = B_h0^(rho-1) * B_h1^(-1) mod p
```

These are valid group elements and pass `_is_element`. Because the hash-derived exponent `d` applies to every commitment in the same request, the aggregate collapses algebraically:

```text
R = (A_h0*B_h0^d) * (A_h1*B_h1^d) * (A_c0*B_c0^d)
  = (A_h0*B_h0^d)^rho
  = g^(rho*(r_h0+d*s_h0))
```

Then `PSignO(h0)` returns:

```text
z_h0 = r_h0+d*s_h0+c*lambda(h0,S)*x_h0  (mod q)
```

Multiply by `rho` and add the compromised shares' contributions:

```text
z = rho*z_h0
  + c*lambda(c0,T)*x_c0
  + c*lambda(c1,T)*x_c1       (mod q)
```

Since `rho*lambda(h0,S)=lambda(h0,T)`, interpolation over `T` reconstructs the correct signing key contribution, while the nonce contribution matches `R`. Therefore:

```text
g^z = R * vk^c (mod p)
```

The local verifier accepts the forged `(R,z)`.

## 3. Exploit implementation

The original `scripts/solve.py`:

1. Parses the service banner: public key, message, honest/compromised party IDs and the compromised `x_<id>` shares.
2. Sets `S=(h0,h1,c0)`, `T=(h0,c0,c1)`, calculates `rho` from Lagrange coefficients.
3. Uses menu item `1` to obtain the real `[A,B]` PPO token for each honest signer.
4. Submits the algebraically forged token pair for `c0`.
5. Uses item `2` (PSignO) to obtain the only honest partial response `R,z_h0`.
6. Computes `c=H2(vk,message,R)`, constructs `z`, and locally verifies `pow(g,z,p)==R*pow(vk,c,p)%p`.
7. Submits `hex(R),hex(z)` with menu item `3` and reads the response.

The script uses Python's standard library. The source write-up gives:

```bash
python3 solve.py <host> <port>
```

In this repository the solver is located at `scripts/solve.py`; provide the actual file path when invoking it from the challenge root.

## 4. Local and remote result

The local `challenge.py` contains a placeholder:

```python
flag = "bi0sCTF{REDACTED}"
```

A successful local run proves the signature forgery but cannot reveal the real flag. The live instance at `3.111.13.29:39145` produced:

```text
[+] Forged signature passed local verification
bi0sCTF{frost2_ts_uf_3_a_malicious_leader_can_turn_one_honest_partial_sign_and_compromised_shares_into_a_full_forgery}
```

**Flag:** `bi0sCTF{frost2_ts_uf_3_a_malicious_leader_can_turn_one_honest_partial_sign_and_compromised_shares_into_a_full_forgery}`.

This value was recorded from the live service output in the original solving session. The key issue is not a failure of Schnorr verification itself, but the ability of a malicious coordinator to control commitments and change the effective interpolation set when the honest signing oracle is constrained.
