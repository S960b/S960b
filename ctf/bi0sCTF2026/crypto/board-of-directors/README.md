# Board of Directors (Crypto / DKG threshold decryption)

[Russian version](README.ru.md) | [Detailed solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/7)

**bi0sCTF 2026 | Crypto | 100 points | Author: ch4n7u | Solved**

The challenge description reads: "The CEO of a multi-trillion dollar company just resigned and the board of directors are seeking a new oppurtunistic candidate. Can you make it in?" It references [ePrint 2025/279, "A construction"](https://eprint.iacr.org/2025/279).

## Challenge files

- `assets/src/chall.py`: TCP service supporting registration, appeals (four shares supplied by selected honest parties), and "unanimous approval" to decrypt the CEO token.
- `assets/src/dkg.py`: P-256 distributed key-generation and threshold-decryption scheme; `decryptionsharegen`, `validatedecryptionshares`, and `decrypt`.
- `assets/src/position.py`: `CEO_TOKEN` (the handout contains the placeholder `f4k3_fl4g`).
- `assets/Dockerfile`, `assets/requirements.txt`.

## Exploit summary

The server permits a malicious participant to register as `user=True`. A board appeal randomly selects `t-1 = 4` participants; if it selects our account, it reads our decryption share from standard input. A marker share can be inserted, and successive appeals expose honest participants' `(ei, xi_pprime, zi_pprime)` values across different contexts.

The blinded component satisfies `xi_pprime = xi_prime + ei*xi (mod q)`, with the blinder `xi_prime < 2^184`. Sufficient observations let LLL/CVP recover the private share `xi`; the same method recovers `zi`. Recovered secrets and observed `Wi` values determine the context points `R` and `S`. We can then forge threshold-valid shares and submit `unanimous_approval`.

The live service returned the CEO token:

```text
bi0sCTF{1_ju5t_h0p3_7h1s_ch4l1_w4s_3nj0y4b13_4t_7h3_l3a5t}
```

The solution was tested against the live challenge at `3.111.13.29:36563`. See [solve.md](solve.md) and `scripts/solve_board.py`.
