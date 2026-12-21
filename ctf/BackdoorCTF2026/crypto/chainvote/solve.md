# ChainVote: solving path

[Overview](README.md) | [Solution](solve.md) | [Русский](solve.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Chainvote-18) | [Tournament](../../README.md)

## 0. The whole plan, before any details

So that the reader knows where this is going, here is the chain first. The details follow.

Given: the server code `chall.py`, a live TCP service, one printed private key for the user
`you`, the Guardian public key, a release order string and the rule that proposal 2 needs
50 stake-weighted yes votes. We need the flag.

My plan was:

1. Read `chall.py` and split the problem into two locks: the tally lock on proposal 2 and
   the Guardian signature lock on the release order.
2. Use my own known private key to vote once as `you`, obtain a block and recover one
   concrete value of the deterministic nonce hash `H(d, x_you, 3)`, where `d` is the hidden
   RSA exponent from `genRSA`.
3. Recover `d` by enumerating the special RSA primes that `genRSA` is forced to use, then
   check each candidate `d` against that one known hash value.
4. With `d`, recompute the nonces of the three initial proposal 1 blocks, recover the
   private keys of alice, bob and carol, and vote yes for proposal 2 with their names.
5. Collect 128 Guardian checkpoints and recover the Guardian private key through a lattice
   attack on the 6-bit nonce bias.
6. Forge a release signature over the fixed order string, send it and read the flag.

Steps 3 and 5 are the hard parts. The rest is mechanical scripting.

## 1. Reading the code: what is signed and what is counted

Why this step: before choosing an attack I need to know exactly which secret blocks which
check, and which values the server prints.

The curve parameters are the standard secp256k1 values:

```python
P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667E..., 0x483ADA77...)
```

There is a usual point addition `add` and scalar multiplication `mul`. The hash function is

```python
def H(*parts):
    data = "|".join(map(str, parts)).encode()
    return int.from_bytes(hashlib.sha256(data).digest(), "big") % N
```

The important detail in that function is `map(str, parts)`. It hashes the Python string
representation of every part, separated by a vertical bar. A tuple and a list with the same
numbers produce different strings, and that will matter later when reading the JSON ledger.

Every user object has a private key `sk`, a public key point `(x, y) = sk * G`, a name and a
stake. The vote choices are stored as a list `[0, 1]`, and `castVote(True)` returns the
public key point while `castVote(False)` returns the point `(0, 0)`.

A block is created in `Chain.submit`:

```python
height = len(self.blocks)
ballot = user.castVote(choice)
r = H(self.d, user.x, height)
R = mul(r, G)
e = H(R, (user.x, user.y), proposal, ballot)
s = (r + e * sk) % N
```

So the vote signature is a Schnorr-like signature with nonce `r`, where `r` is not random:
it is a hash of the hidden RSA exponent `d`, the voter x coordinate and the block height.

The tally function decides the proposal:

```python
if b["proposal"] != proposal or b["ballot"] == (0, 0):
    continue
counted.setdefault(b["voter"], True)
return sum(users[name].stake for name in counted)
```

Proposal 2 counts each distinct voter once, ignores `(0, 0)` ballots, and requires the total
stake to reach 50. The stakes are alice 20, bob 20, carol 10 and you 0. Therefore proposal 2
can pass only if alice, bob and carol all submit a yes ballot on proposal 2. The three
existing blocks are proposal 1, so they do not help directly.

Why this step: it gives the first hard requirement. I cannot pass proposal 2 as `you`,
because the stake is zero. I need the private keys of all three nonzero-stake users.

The Guardian is the second lock:

```python
self._x = secrets.randbelow(N - 1) + 1
self.pk = mul(self._x, G)
```

and its checkpoint function:

```python
k = secrets.randbelow(1 << (256 - NONCE_BIAS_BITS))
R = mul(k, G)
e = H("checkpoint", R, self.pk, head)
return {"head": head, "R": R, "s": (k + e * self._x) % N}
```

`NONCE_BIAS_BITS` is 6, so `k` is below `2^250`: the six most significant bits of every
checkpoint nonce are zero. Only 128 checkpoints are issued. The release check is

```python
e = H("release", R, self.pk, order)
return mul(s, G) == add(R, mul(e, self.pk))
```

Why this step: the Guardian never signs the release order directly. It only signs
checkpoints with biased nonces. That bias plus the 128 sample limit is clearly the intended
way to recover the Guardian private key.

## 2. What is printed and what can I learn from my own vote

Why this step: the service prints my private key and the Guardian public key, and I want to
turn my own legal vote into useful information instead of just a zero-stake ballot.

On connect the banner gives:

- `registrar e = 65537`
- `your private key = ...`
- `guardian pk = (x, y)`
- `release order = ...`

The `users` command gives every public key and stake. The printed private key matches the
`you` entry, so I can log in as `you` without breaking anything.

I voted `yes` as `you`. The block was added at height 3. Its ledger entry contains the
ballot, `R` and `s`, and the public values are all known. The only unknown in the signature
equation

```python
s = (r + e * sk_you) % N
```

was `r`. Since I know `sk_you`, `e` and `s`, I computed

```python
r_you = (s - e * sk_you) % N
```

and this equals `H(d, x_you, 3)` by the server code. That is one exact input-output sample of
the hidden hash with secret prefix `d`.

Why this step: a single known `r` is enough to test candidate values of `d`. Without that
oracle I would have no way to verify a guess for `d` from the outside.

For the existing alice, bob and carol blocks at heights 0, 1 and 2, the same equation holds,
but I do not know their `sk` and I do not know `r`. If I learn `d`, then I can compute
`r = H(d, x, height)` for each of them and solve for the private key:

```python
sk = (s - r) * pow(e, -1, N) % N
```

Why this step: the whole tally lock reduces to finding one hidden number `d`.

## 3. Looking at genRSA: why d is not just an arbitrary huge number

Why this step: the modulus is never printed, so factoring is impossible. I need to see
whether the generation of the primes leaves a shortcut.

The code is:

```python
def genRSA():
    e = 65537
    while True:
        g1, k1 = getRandom()
        assert pow(sum(map(int, str(g1))) + k1, k1) == g1
        g2, k2 = getRandom()
        assert pow(sum(map(int, str(g2))) + k2, k2) == g2
        p, q = nextprime(g1), nextprime(g2)
        phi = (p - 1) * (q - 1)
        if p != q and gcd(e, phi) == 1:
            return p * q, e, pow(e, -1, phi)
```

The file `chall_secrets.py` is not shipped, so I cannot read `getRandom`. But the assertion
is a hard constraint on whatever it returns. Writing `x = digit_sum(g) + k`, it says

```
g = x**k
digit_sum(g) = x - k
```

So every `g` that can pass the assertion is a perfect power `x**k` whose digit sum is exactly
`x - k`. This is a sparse set of numbers, and it can be enumerated for modest `k`.

At first this looked suspicious for a different reason: the modulus `n` is not printed at
all, so even if I knew `p` and `q` I would have no direct anchor. The anchor turns out to be
the single hash value `r_you` from my own vote. For each candidate pair `(g1, g2)` I compute
`p = nextprime(g1)`, `q = nextprime(g2)`, then `phi`, then `d = inverse(65537, phi)`, and
check whether `H(d, x_you, 3)` equals the observed `r_you`. A 256-bit hash match leaves no
doubt about the candidate.

How I bounded the search for each `k`: from `x = k + digit_sum(x**k)` and
`digit_sum(x**k)` at most `9 * digits(x**k) + 9`, I used an upper bound

```
x <= k + 9 * (k * log10(x) + 1)
```

and iterated it to get a numeric limit for every `k`. For `k` up to 128 a direct scan of `x`
takes a few seconds in Python.

Why this step: it turns an impossible factorisation problem into a finite enumeration with
a cheap hash check.

## 4. Recovering d and the three voter keys

Why this step: this is the step that actually opens proposal 2.

In the live run I enumerated all solutions up to `k = 128`: 149 candidate `g` values in
3.9 seconds. Computing `nextprime(g)` for all of them took another 5.4 seconds. Testing all
ordered pairs took under a second, and the hash check matched for the pair

```
(k=99,  x=980)   and   (k=105, x=1652)
```

So the two RSA primes for this connection were `nextprime(980**99)` and
`nextprime(1652**105)`, and `d` was known. The pairs differ from connection to connection
because `getRandom` is random; a rerun of the final solver matched `(k=99, x=980)` and
`(k=123, x=500)`. The search bound and timing stay the same. Total time from connect to
finding `d`: about 9.5 seconds.

Now the three initial blocks could be opened. For each block:

1. Read the voter public key `(x, y)` from `users`.
2. Recompute `r = H(d, x, height)`.
3. Recompute `e = H(R, (x, y), proposal, ballot)`.
4. Solve `sk = (s - r) * inverse(e, N) mod N`.
5. Check `sk * G` equals the public key.

There is one subtle Python detail in step 3. The server hashed a tuple such as `(a, b)`, so
its string representation contains parentheses and a space after the comma. The `ledger`
command serializes the block to JSON, and after `json.loads` the same field is a list
`[a, b]`, whose string representation contains brackets. If I hash the list straight from
JSON, `e` is different and every recovered key is wrong. I convert the ballot and `R` back
to tuples before hashing. The same applies to the `(0, 0)` ballot of carol's proposal 1
block.

All three recovered keys passed the public key check. Then I used the `vote` command as
alice, bob and carol with `yes` for proposal 2. The tally function counted
`alice + bob + carol + you`, with 20 + 20 + 10 + 0 = 50, which meets the threshold.

Why this step: proposal 2 is now marked as passed. One of the two locks is open.

## 5. Guardian checkpoints and the biased nonce lattice

Why this step: passing the proposal is not enough. The release command still needs a valid
Guardian signature over the fixed order string, and the Guardian never signs that string on
request.

I collected all 128 allowed checkpoints with the chain unchanged, so every checkpoint signed
the same `head`. For each signature I computed the challenge

```python
e_i = H("checkpoint", tuple(R_i), gpk, head)
```

and had

```
s_i = (k_i + e_i * x) mod N,     0 <= k_i < 2^250
```

where `x` is the Guardian private key. The nonces are not full 256-bit: their top 6 bits are
zero. That is a hidden number problem with 128 samples, each leaking 6 bits, for a 256-bit
secret. The information is heavily overdetermined.

To make the lattice numbers balanced I centered the nonce range. Let `k'_i = k_i - 2^249`.
Then `-2^249 <= k'_i <= 2^249`, and the equation becomes

```
e_i * x + k'_i = s_i - 2^249  (mod N)
```

I built a 130-dimensional lattice with one row per checkpoint plus the embedding column:

- diagonal `C * N` in the first 128 coordinates, with `C = 64`;
- a row for `x` with entries `-C * e_i` in the first 128 coordinates and `1` in the `x`
  coordinate;
- a target row with entries `C * ((s_i - 2^249) mod N)` and an embedding value `M = 2^258`
  in the last coordinate.

The vector produced by the true `x` and the correct modular corrections has first 128
coordinates `C * k'_i`, the `x` coordinate equal to `x`, and the last coordinate `M`. Its
size is below the Gaussian heuristic, so LLL can find it. With `fpylll`, LLL at
`delta = 0.999` took about 5.3 seconds.

The recovery is not simply the shortest row. There is a trivial lattice vector
`(0, ..., 0, N)` of length about `2^256`, which is shorter than the useful vector and often
appears first. The useful row is identified by its last coordinate being exactly `M` or
`-M`. From that row the `x` coordinate is `x` for `+M` and `-x` for `-M`; reducing modulo
`N` and checking that `mul(x, G)` equals `gpk` confirms the result.

I also hit a sign bug in the first draft of the matrix: with the wrong sign on the target
row the recovered value was `N - x`, which looked plausible until the public key check
failed. The check against `gpk` is what caught it.

Why this step: the Guardian private key is now known, so any message can be signed in its
name.

## 6. Forging the release signature and reading the flag

Why this step: this closes the second lock and produces the flag.

The release order is a fixed hex string printed in the banner. I chose a random `k`, set

```python
R = mul(k, G)
e = H("release", R, gpk, order)
s = (k + e * gx) % N
```

and sent `R.x`, `R.y`, `s` to the `release` command. The server first verified the signature
with its own `guardian.verify(order, R, s)`, then checked that the proposal 2 tally was at
least 50, and printed the flag.

Result from the live run: `flag{wh0...v0t3}`. I show the first three and last four
characters of the body on purpose so that the flag is visibly recovered without publishing
the full string.

## 7. Measurements

Why this step: to show that the run is fast and repeatable, not a lucky long search.

From the live run saved in `evidence/run_summary.txt`:

- Enumerating `g = x**k` for `k` up to 128: 149 solutions in 3.9 seconds.
- `nextprime` on all 149 candidates: 5.4 seconds.
- Pair search and hash check: under a second; `d` found at 9.5 seconds after connect.
- Recovering three voter keys: immediate.
- Collecting 128 checkpoints: 23.0 seconds, dominated by network round trips.
- LLL reduction of the 130-dimensional lattice: 5.3 seconds.

The whole connection stays open for about 40 seconds.

## 8. What did not work

- Trying to get alice, bob or carol by discrete logarithm on secp256k1. The curve order is
  prime and 256 bits, so there is no shortcut.
- Factoring the RSA modulus or computing `d` from `e` alone. The modulus is never printed,
  and `d` is hundreds or thousands of bits long depending on the generated pair. Even a
  direct brute force over integers is impossible.
- Using the JSON list for `ballot` or `R` when recomputing the hash. It silently produces
  the wrong challenge `e` and wrong keys; the tuple conversion is mandatory.
- A first lattice attempt with very large `N**2` diagonal entries and BKZ. It was much slower
  and did not give the short vector until the coordinates were rescaled with `C = 64` and the
  nonces were centered around `2^249`.
- Taking the shortest row of the embedded lattice blindly. The trivial `(0, ..., 0, N)`
  vector is shorter than the useful one; the row must be selected by its embedding
  coordinate.
- Forging the release signature without the Guardian key. The verification equation is a
  standard Fiat-Shamir style check with the challenge depending on `R`, so there is no
  free choice of `R` and `s` that satisfies it without knowing `x`.

## 9. In one paragraph

The service leaves two locks. Proposal 2 needs the three nonzero-stake users to vote yes, but
their signatures use a deterministic nonce built from the hidden RSA exponent `d`. My own
vote gives one checkable hash value `H(d, x_you, 3)`. Because `genRSA` only accepts perfect
powers `g = x**k` with digit sum `x - k`, I enumerate those numbers up to `k = 128`, derive
candidate `d` values from pairs of primes and find the unique one matching the hash. With `d`
I recover alice, bob and carol private keys from their proposal 1 blocks and pass proposal 2.
The Guardian signs checkpoints with 6-bit biased nonces, so 128 samples and a scaled HNP
lattice with LLL recover the Guardian private key; a forged signature over the release order
returns the flag `flag{wh0...v0t3}`.

## 10. Lessons

- A deterministic nonce derived from a hash of a secret is only as safe as that secret. When
  the KDF input comes from a weak generator with a structural property, the secret can be
  enumerated and checked with one known signature.
- One known private key turns an otherwise opaque hash inside the protocol into a verifier
  for guesses of the hash secret.
- Watch Python formatting when reconstructing hashes: tuple and list representations differ
  even when the numbers are the same.
- In HNP lattices, centering the small unknown and scaling the coordinates changes a large
  slow reduction into a few seconds of LLL. Do not exploit the shortest row blindly when the
  embedding adds a trivial short vector; select the row by the embedding coordinate.
- Always confirm a recovered key by multiplying it by the generator and comparing to the
  published public key.
