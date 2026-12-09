# Weeping Trees (Crypto / PRNG + DPF)

[Russian version](README.ru.md) | [Detailed solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/44)

**bi0sCTF 2026 | Crypto | 100 points | Solved**

The challenge exposes a tree-guardian TCP menu with three data sources:

- `cmd <i>` for `i = 0..71`: a DPF key (correction words and `cw_last`) for voice `i`.
- `strip <i>` for `i = 0..23`: public tokens of the form `T = MOD*q + r` for selected voices.
- `vault`: the encrypted flag `enc`, constructed by XORing the flag with a SHAKE256 mask derived from `seal = sha256(all 48 hidden messages)`.

A single nonlinear 64-bit PRNG seed governs the secret key material. The solution uses a lattice attack on the noisy public tokens to recover the `q_i`, extracts 768 known bits of PRNG output, solves for the 64-bit seed with a SAT encoding of the nonlinear filter, and reconstructs the DPF roots. The correction words then recover all 72 messages. Hashing the final 48 messages produces the flag mask.

**Recovered seed:** `0x65CBC1A32B047B43`.

**Locally reproduced flag:** `bi0sCTF{h4s_i7_b33n_s0_l0ng_ymir}`.

The captured instance was `3.111.13.29:33541`. All 72 DPF keys, 24 tokens, and encrypted flag were collected from one TCP session; reconnecting would generate a new seed. See [solve.md](solve.md) for the lattice, DPLL and DPF reconstruction, including original script names.
