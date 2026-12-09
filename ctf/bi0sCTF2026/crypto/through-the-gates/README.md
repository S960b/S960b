# Through The Gates (crypto / zk)

The service implements a small zk-SNARK-like verifier. On connect it prints a fresh
instance as JSON (SRS, verification keys, proof commitments, evals, and a public
"toll" vector), then asks for a submission:

```
  {"selector": ["0x..", ...],
   "W_zeta": ["0x..","0x.."], "W_zomega": ["0x..","0x.."]}
```

Goal: send a selector `sel` with `commit(sorted(sel)) == C["qL"]` and two opening
points `W_zeta`, `W_zomega` that pass the pairing check. On success the service prints
the flag.

What is given:

- `assets/src/chall.py` - the challenge service (generates the instance, parses the
  submission, runs the verifier, prints the flag)
- `assets/src/kzg.py` - the SRS, transcript, challenges, linearization, targets and
  the `verify` function
- `assets/Dockerfile` - service container
- `scripts/solve_live.py` - full solver (connect, parse instance, recover the
  selector from `toll`, forge W points, submit)
- `scripts/recover_sel.py` - step-by-step selector recovery from `toll` + `qL`
- `scripts/make_w.py` - the W-point forgery given a recovered selector
- `scripts/lll.py` - integer LLL implementation used for the recovery
- `scripts/inst4.json`, `scripts/sel4.json`, `scripts/sub4.json` - a saved working
  instance, the recovered selector, and the accepted submission
- `scripts/assets_src/` - copies of `chall.py` and `kzg.py` used by the scripts

Flag format: `bi0sCTF{...}` (masked in this repository). Instance hosts are masked
as `<host>`, ports as `<port>`.

The full solving path is in `solve.md`.