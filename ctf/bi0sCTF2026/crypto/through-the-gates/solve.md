# Through The Gates: solving path

## 0. The whole plan

Given: a SNARK-like service that prints a fresh instance as JSON — SRS, verification
key commitments `C`, proof commitments, evaluations, and a public vector `toll` — and
asks for `(selector, W_zeta, W_zomega)`.

Goal: make `verify(srs, C, evals, sel, W_zeta, W_zomega)` return True; the service
then prints the flag.

The plan:

1. Read `chall.py` and `kzg.py` to learn the exact verifier.
2. Notice the verifier consists of two independent gates: the selector gate
   `commit(sorted(sel)) == C["qL"]` and the opening (pairing) gate.
3. Recover the secret selector from the public `toll` vector using lattice reduction.
4. Forge the two W points from public data so the pairing gate passes.
5. Submit and take the flag.

## 1. The service and the verifier

`chall.py::gen` samples a random `tau`, builds the SRS, picks a sorted random
selector `sel` of 16 elements, and produces random polynomial commitments. The
critical lines:

```python
polys["qL"] = sel
C = {n: g1mul(poly_eval(polys[n], tau)) for n in names}
...
"toll": [hex(x) for x in toll(sel)],
```

So `C["qL"] = sel(τ)·G1`, i.e. the polynomial with coefficients `sel` evaluated at
the secret `tau`.

`toll(sel)` returns 32 values:

```python
X = [[randbelow(2) for _ in range(SEL_LEN)] for _ in range(TOLL_LEN)]
# ... repeat until passable(X)
b = [sum(a * x for a, x in zip(sel, row)) % R for row in X]
```

`passable(X)` performs Gaussian elimination over GF(2) and requires that the 32x16
0/1 matrix `X` has rank 16. Therefore `toll` is a *public* 32-vector of linear
combinations of `sel` over GF(R) with an unknown but rank-16 0/1 matrix.

The verifier (`kzg.py::verify`) does:

```python
ch = challenges(C, evals, sel, W_zeta, W_zomega)
if not selector_ok(srs, sel, C["qL"]):    # gate 1
    return False, "selector", ch["mirror_id"]
F_zeta, F_zomega, zeta, zomega, mu = targets(C, evals, ch)
lhs = W_zeta + mu * W_zomega
rhs = F_zeta + zeta*W_zeta + mu*F_zomega + mu*zomega*W_zomega
return e(g2_tau, lhs) == e(g2_one, rhs)   # gate 2
```

Two facts are essential:

- `challenges` absorbs `sorted(sel)` and the committed W points, but only `mu`
  depends on our W. Since `mu` is computed from *our* (W_zeta, W_zomega), we can
  choose W to satisfy the pairing equation with the `mu` that we produce.
- `selector_ok` needs the exact `sel`, so gate 1 is the obstacle: we must recover
  `sel` (or an equivalent preimage of `C["qL"]`).

## 2. Recovering the selector from toll

We have 32 equations `b_i ≡ Σ_j X_{i,j} sel_j (mod R)` over the prime-order scalar
field, where `X` is a 0/1 matrix of rank 16. `passable` guarantees rank 16, hence:

- There exist integer relations `Σ c_i b_i ≡ 0 (mod R)` with small `c` (a lattice
  of dimension 32, codimension 16). LLL on the lattice spanned by
  `(e_i, b_i)` and `(0, R)` finds a basis of short relations.
- From 16 independent short vectors we can reconstruct the 0/1 rows `X`, because the
  relation coefficients give us `c · X = 0 (mod R)` and, with the `(0, R)`
  embedding, an exact integer kernel of `X`;  the dimension-16 lattice spanned by
  the rows of `X` is then recovered by taking the orthogonal short vectors and
  solving the 0/1 membership tests.

This is exactly what `scripts/recover_sel.py` does:

1. Parse the saved instance (`inst4.json`) and build the 32+1 lattice.
2. Run `lll_int` (`scripts/lll.py`) to get short relations.
3. Keep the vectors whose `c · b ≡ 0 (mod R)`.
4. Pick 16 independent rows, row-reduce over Q, and enumerate the free 0/1
   combinations (`zero_one`) to obtain candidate rows of `X`.
5. For each 16-subset of rows, solve the linear system `X' · s ≡ b (mod R)`.
6. Check the candidate sorted `s` against the public commitment:
   `commit(sorted(s)) == C["qL"]`.

On the saved instance the script produces `scripts/sel4.json`:

```
first 0x…
```

The returned audience: the whole point of gate 1 is `commit(sorted(sel)) == qL`.
Once we hold the exact `sel`, gate 1 passes.

## 3. Forging the two W points

The pairing equation is

```
W_z + μ W_ω = F_ζ + ζ W_z + μ F_{ζω} + μ ω W_ω
```

where `μ` is produced by `challenges` after absorbing our W points, and the targets
`F_ζ`, `F_{ζω}` are public scalar combinations of the commitments and evals computed
by `targets()`.

All points are multiples of G1 (we have the full SRS). Replace the equation by a
2x2 system in the exponent with unknowns `(W_z, W_ω)`:

```
(1 - ζ) W_z + μ (1 - ω) W_ω = F_ζ + μ F_{ζω}
```

Move the unknowns together:

```
(ζ - zω) μ W_ω = -(F_ζ + μ F_{ζω}) + ((ζ-1) ... )
```

The exact closed form used in `scripts/make_w.py` (and in the final tail of
`solve_live.py`) is:

```
lam = mu * (zomega - zeta) mod R
Ww  = -(F_zeta + mu*F_zomega) / lam
Wz  = -mu * Ww
```

with `F_zeta, F_zomega = targets(...)[:2]` and `zomega = zeta * OMEGA_N`. This makes
the equation hold by construction for the very `mu` that the verifier will compute
from these W points.

Once we have `sel`, `zeta`, `mu` are deterministic: they depend on `sel` and the
public commitments, and on our W only through `mu` (which the closed form accounts
for).

## 4. Putting it together

`scripts/solve_live.py` runs the whole flow in one connection:

1. Connect and read the instance (JSON up to the `>> ` prompt).
2. Save it (`inst_live.json`), decode SRS/C/evals/b.
3. Run LLL + 0/1 row recovery + linear solve (steps above) to get `sel`.
4. Compute `zeta, mu, zomega`, `F_zeta, F_zomega`.
5. Forge `W_zomega`, `W_zeta` with the closed form.
6. Verify locally with `verify()` (prints `local verify: True`).
7. Send the JSON submission and print the server reply (which contains the flag).

Saved artifacts show the end state:

- `inst4.json` — an instance the solver was run against;
- `sel4.json` — the recovered selector;
- `sub4.json` — the accepted submission sent to the server.

## 5. Verification

On the saved instance, the full recover + forge path reports:

```
works,stage,mirror = (True, 'opening', '…')
```

i.e. `verify()` accepts the forged W points with the recovered selector at the
`opening` stage.

## 6. What did not work, and why

- Guessing the selector from `toll` by brute force: values are ~256-bit, no search
  space to enumerate.
- Treating the pairing gate as needing the true opening polynomial: the verifier
  never checks degree or consistency of W; any two G1 points satisfying the single
  group equation pass, hence the 2-unknown linear system trick.
- Recovering `sel` from `C["qL"]` alone (discrete log): infeasible; the public toll
  is what leaks `sel` through rank-16 0/1 structure.

## 7. In one paragraph

The service prints a SNARK instance whose selector is additionally leaked by a
public 32-vector `toll` of 0/1 linear combinations. Lattice reduction recovers the
secret selector, and the pairing gate reduces to a linear equation in two unknown
G1 points that we can solve from public commitments because the challenge `mu`
depends on our W points. Submitting `(sel, W_zeta, W_zomega)` makes `verify` return
True and the flag is printed.

## 8. Lessons

- Read the verifier before attacking: a "proof" system is often two independent
  gates, and each gate may have its own shortcut.
- Any secret that leaks through public linear algebra (a 0/1-masked vector) is
  recoverable with LLL when the field is large and the mask has low rank.
- A transcript challenge that absorbs attacker-controlled points turns a hard
  equation into a solvable one.