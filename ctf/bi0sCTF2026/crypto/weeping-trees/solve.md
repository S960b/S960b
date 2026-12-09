# Weeping Trees: solving path

[Russian original](solve.ru.md) | [Challenge overview](README.md)

## 0. Plan

A TCP server generates all of its secret material from a single **64-bit nonlinear PRNG seed**. Each process runs for about 300 seconds before a `SIGALRM`. It provides 72 DPF keys, 24 public tokens, and an encrypted flag. The 72 messages are split into 24 "flagged" and 48 "hidden" voices.

```text
cmd i     i=0..71: DPF correction words + cw_last
strip i   i=0..23: T_i = MOD*q_i + r_i
vault:    enc = FLAG XOR SHAKE256(seal)
          seal = SHA256(concat(msgs[24:]))
```

The full attack chain is **collect one instance → recover the `q_i` with LLL → extract 768 known PRNG output bits → solve a SAT model for the seed → regenerate DPF roots → recover all 72 messages → unmask the flag**.

## 1. Service and parameters

In `chall.py::build()`:

```python
rng = PRNG([(seed >> i) & 1 for i in reversed(range(W))])
echoes = [rng.getint(ECHO) for _ in range(N_FLAGGED)]
slots = [randbits(D) for _ in range(total)]
msgs = [token_bytes(LAMBDA) for _ in range(total)]
for a,m in zip(slots,msgs):
    r0 = shake_256(rng.getbytes(LAMBDA)).digest(LAMBDA)
    r1 = shake_256(rng.getbytes(LAMBDA)).digest(LAMBDA)
    keys.append(dpf.gen(a,m,r0,r1)[0])
MOD = randbits(ETA) | (1 << (ETA-1)) | 1
for e in echoes:
    q = (1 << (QBITS-1)) | ((e >> (ECHO-BUCKET)) << NONCE) | randbits(NONCE)
    r = randbits(RHO)
    tokens.append(MOD*q+r)
```

The constants are `LAMBDA=16`, `D=32`, `ECHO=40`, `BUCKET=32`, `NONCE=95`, `ETA=1024`, `RHO=1016`, `QBITS=128`, `W=64`. A DPF of depth 32 represents a point function equal to the message `beta` at position `alpha` and zero elsewhere. The service publishes only one DPF share; root material is deterministic given the PRNG seed.

The PRNG is a 64-bit shift register with feedback:

```text
new_bit = s0 XOR s1 XOR s3 XOR s4
filter positions = (0,13,27,42,58)
filter truth table = 0xF8898537
```

## 2. Collect one complete session

**Keep the same TCP connection.** A new `socat` process selects a fresh seed, and mixing its tokens with keys from another connection would invalidate every equation.

`scripts/get_data.py` reads the menu, requests memory/parameters, then `vault`, `cmd 0..71`, and `strip 0..23`; it saves everything into `scripts/server_data.json`:

```json
{"keys":{"0":{"voice":0,"key":{"cws":[],"cw_last":"hex"}}},
 "tokens":{"0":{"voice":0,"token":"0x..."}},"enc":"8b...a1"}
```

The real entries contain 32 correction words each. The recorded encrypted flag was **33 bytes** (66 hexadecimal digits), consistent with the final ASCII flag length.

## 3. Recover q using a lattice

For every token,

```text
T_i = MOD*q_i + r_i
2^127 <= q_i < 2^128
0 <= r_i < 2^1016
MOD is roughly 2^1024 and initially unknown
```

Although `q_i = T_i // MOD` would be exact if we knew `MOD`, it is hidden. Eliminate it between tokens:

```text
|q0*T_i - q_i*T0|
 = |q0*r_i - q_i*r0|
 < 2^1145
```

This relation is small compared with the roughly 1151-bit products. Construct a 24-dimensional lattice with scaling factor `S`:

```text
row0 = (T0, S*T1, S*T2, ..., S*T23)
rowj = (0, ..., -S*T0 at column j, ..., 0)
```

The vector with coefficients `q0,-q1,...,-q23` has first component `q0*T0` and small remaining components `S*(q0*T_i-q_i*T0)`. LLL finds this short relation. Candidates must satisfy:

```text
q0 = row[0] // T0
q_i = round(q0*T_i/T0)
all q_i are 128-bit and intervals for MOD intersect
```

`scripts/solve_step2.py` (with variants `solve_step2b.py`, `solve_step2c.py`) tries scales `2^127,2^128,2^130,2^134,2^140`, using SymPy LLL with `delta=99/100`. The recorded successful scale was `S=2^134`.

```text
q0 = 257382371355619699444643396464608526452
qs ok: True
MOD range width bits: 0
```

The recovered `q_i` and bound on `MOD` are written to `scripts/qs_recovered.json`; the integer `MOD` is uniquely pinned down (`lo == hi`).

## 4. Extract 768 PRNG output bits

From the token construction:

```text
q = 2^127 | ((echo >> 8) << 95) | u,  u < 2^95
echo_hi = (q >> 95) & 0xFFFFFFFF
```

Each of the 24 recovered `q_i` leaks the high **32 of 40 bits** of an echo. `scripts/step2_echo.py` writes `scripts/echo_hi.json`. There are `24*32=768` known output bits across the first 960 output clocks, with the low eight bits of each echo unobserved.

Example of the saved prefix:

```json
{"echo_hi":[2202277198,3472244674,4234146504,3943970671]}
```

## 5. Solve the nonlinear PRNG with SAT

The shift-register feedback is linear, but the five-tap output filter is nonlinear. Applying the Möbius transform to its truth table gives an algebraic normal form of **17 monomials of degree at most 3**, including a constant. Treating every degree-three monomial of the 64 unknown seed bits as independent would introduce about **41,664 variables**, far exceeding the 768 measurements.

Instead, `scripts/step3_seed2.py` translates the Boolean circuit to CNF using Tseitin variables for AND/XOR gates and applies a custom incremental DPLL search with unit propagation. The known positions (`step % 40 < 32`) are fixed to the extracted bits.

The solver reconstructs:

```text
seed = 0x65CBC1A32B047B43
verify: True
```

`scripts/verify_seed.py` regenerates the first echoes and verifies **all 24**:

```text
my echo_hi (first 4):   [2202277198,3472244674,4234146504,3943970671]
seed echo_hi (first 4): [2202277198,3472244674,4234146504,3943970671]
MATCH ALL 24: True
```

## 6. Reconstruct DPF alpha and beta

With the seed known, advance the PRNG past the echoed outputs and reproduce the two 16-byte roots for each of the 72 voices:

```python
rng = PRNG(seed)
for i in range(72):
    r0 = shake_256(rng.getbytes(16)).digest(16)
    r1 = shake_256(rng.getbytes(16)).digest(16)
```

The published DPF key contains correction words `(s_cw,t_l,t_r)` for every one of 32 levels and a final `cw_last`.

For each voice, `scripts/recover_weeping.py`:

1. Starts with states `s=[root0,root1]` and control bits `t=[0,1]`.
2. Expands both states via `G` (SHAKE256 into two 16-byte child states and corresponding control bits).
3. Derives the next path bit `keep = t_l_cw XOR tL0 XOR tL1 XOR 1` and checks consistency against `t_r_cw XOR tR0 XOR tR1`.
4. Verifies that `s_cw` is the XOR of the states in the *unselected* branch.
5. Applies the corresponding correction words to the chosen branch and advances to the next level.
6. After 32 levels, recovers `beta = cw_last XOR s[0] XOR s[1]`.

The saved capture produced:

```text
cws structural failures: 0
```

All 72 recovered `alpha,beta` pairs are recorded in `scripts/recovered.json`.

## 7. Decrypt the flag

Only the 48 hidden messages (`msgs[24:]`) contribute to the seal:

```python
seal = sha256(b"".join(msgs[24:])).digest()
mask = shake_256(seal).digest(len(enc))
flag = bytes(a^b for a,b in zip(enc,mask))
```

Output from the original local reproduction:

```text
FLAG: b'bi0sCTF{h4s_i7_b33n_s0_l0ng_ymir}'
decoded: bi0sCTF{h4s_i7_b33n_s0_l0ng_ymir}
```

## 8. Running the included scripts

Run from the `scripts/` directory, which contains the saved JSON intermediates:

```bash
# Live capture only; change HOST/PORT to the active challenge instance
python get_data.py

# Offline steps from the previously saved server_data.json
python solve_step2.py       # q_i via LLL; try solve_step2b.py/solve_step2c.py if needed
python step2_echo.py       # 32 high echo bits per token
python step3_seed2.py      # ANF, Tseitin CNF, custom DPLL
python verify_seed.py      # expected: MATCH ALL 24: True
python recover_weeping.py  # recovers messages and prints FLAG
```

Steps after capture are deterministic using `server_data.json`, with seed `0x65CBC1A32B047B43` verified against all 24 echoes.

## 9. Failed approaches

- Full ANF linearization uses about 41,664 unknown monomials against just 768 known bits.
- Enumerating the upper eight bits of `MOD` alone leaves wide ambiguous candidate ranges.
- Continued-fraction approximations of `T_i/T_j` are spoiled by noise `r/MOD` of up to about `2^-7`.
- Brute force over 64 seed bits or over each 32-bit DPF position is avoidable: SAT recovers the PRNG seed, and DPF structure determines the path.

## 10. Summary and lessons

Public `MOD*q+r` tokens inadvertently leak high PRNG output bits through the structure of `q`. LLL recovers `q` despite its noise, SAT recovers the generator seed from the nonlinear filtered output, and deterministically related DPF roots mean the published correction words then disclose both the positions and payloads.

Three takeaways: structured public approximations can reveal hidden integers via lattices; known nonlinear shift-register output can often be formulated as SAT; and DPF security does not survive recovery of the seed that generates the otherwise secret roots.
