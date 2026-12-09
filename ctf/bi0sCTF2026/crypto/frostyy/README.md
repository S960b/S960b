# frostyy (Crypto)

[Russian version](README.ru.md) | [Detailed solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/9)

**bi0sCTF 2026 | Crypto | 100 points | Author: 4nk1th | Solved**

> Can you forge a FROST2 signature as a malicious leader with a few (< threshold) compromised parties?

The challenge is a FROST2-like threshold signature protocol with `n = 4` and `threshold = 3`. The service discloses two compromised signing shares, one PPO token for each honest party, and a single partial signature from honest participant `h0`.

The malicious-leader attack forges a nonce-commitment pair for `c0` so that the aggregate commitment is the `rho`-th power of `h0`'s commitment, where

```text
rho = lambda(h0,T) * inverse(lambda(h0,S)) mod q
S = {h0,h1,c0}; T = {h0,c0,c1}
```

Then the honest partial signature and the two compromised secrets can be combined into a complete signature that passes `verify` while avoiding the challenge's trivial-forgery check. The original exploit was run against `3.111.13.29:39145`.

**Flag observed from the live service:**

```text
bi0sCTF{frost2_ts_uf_3_a_malicious_leader_can_turn_one_honest_partial_sign_and_compromised_shares_into_a_full_forgery}
```

Materials: `assets/chall.zip` (original handout), `assets/frostyy/README.md`, `assets/frostyy/src/challenge.py`, `assets/frostyy/src/frost2.py`, `assets/frostyy/src/Dockerfile`, `scripts/solve.py` (stdlib-only exploit), and `FLAG_frostyy.txt`. Full derivation: [solve.md](solve.md).
