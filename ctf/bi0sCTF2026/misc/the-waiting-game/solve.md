# The Waiting Game: solving path

[Russian original](solve.ru.md) | [Challenge overview](README.md)

## 0. Plan

The challenge is a Flask HTTP service that runs user-controlled regular expressions on a secret **18-character hexadecimal token**. It does not disclose whether the regex matched; instead, it reports CPU execution time `elapsed_ms` and the remaining number of requests `requests_remaining`.

The goal is to infer each of the 18 characters from `0123456789abcdef`, submit the exact token to `/submit`, and retrieve the flag.

The intended exploitation workflow in the original solve notes:

1. Find a regex whose evaluation time depends sharply on a predicate about one secret character.
2. Calibrate fast and slow requests to establish a threshold.
3. Binary-search the alphabet at each of the 18 positions, four subset tests per character.
4. Preserve the same Flask session and submit the recovered token.

## 1. Service endpoints

The challenge description is:

> The service knows something you don't. It won't tell you what, and it won't say whether you're close. But it's honest about how it spends its effort.

Endpoints observed:

```text
GET  /              => page/status
POST /check         JSON {"pattern":"<regex>"}
                    => {"elapsed_ms":12.34,"requests_remaining":250}
POST /submit        JSON {"guess":"<18 hex>"}
                    => {"correct":true,"flag":"bi0s{...}"} or a rejection
```

Each `/check` request consumes one of the session's approximately 300 permitted checks. The `session` cookie is essential: a new session can have a different secret, so measurements from different sessions must never be merged. Slow responses can take seconds, requiring sensible HTTP timeouts, retries and multiple samples.

## 2. Timing as an oracle

Let `S` be the secret, `P` a zero-based character position, and `C` a candidate subset. The original analysis uses:

```python
pat = "^(?=.{%d}[%s])(?:[0-9a-f]+)+$" % (P,C)
```

The lookahead `(?=.{P}[C])` succeeds exactly when `S[P]` belongs to `C`. The nested quantified expression `(?:[0-9a-f]+)+` is a classic regex backtracking amplifier. The source investigation reports a measurable timing difference between candidate classes that contain the target character and those that do not.

**Important verification nuance:** Catastrophic backtracking normally arises on a *failing* suffix. For a plain 18-character all-hex string, the anchored expression above can match without failure. The original run nevertheless recorded distinguishable timing values. The observed behavior may depend on service-specific input construction or regex evaluation details not captured in the archived explanation. The precise timing oracle should be validated against a running instance before treating the general pattern alone as a proof of catastrophic backtracking.

The recorded calibration patterns were:

```python
FAST_PATTERN = r"^(?=z)(?:[0-9a-f]+)+$"
SLOW_PATTERN = r"(?:[0-9a-f]+)+$"
threshold = fast + 0.5*(slow-fast)
```

The original notes describe typical median CPU times as tens of milliseconds for the slow class versus units of milliseconds for the fast one. The solver compares measured medians to the calibrated threshold rather than trusting one request.

## 3. Recover each character

For every position `P`:

1. Initialize `candidates=list("0123456789abcdef")`.
2. Split the remaining candidate list into equal left/right halves.
3. Send a `/check` regex with `C=left` three times, compute the median `elapsed_ms`.
4. If the median exceeds the threshold, retain `left`; otherwise keep `right`.
5. Repeat four times to isolate one of the 16 hex digits.

This is `18*log2(16)=72` subset decisions. Calibration consumes another 6–12 checks, and periodic recalibration handles CPU drift. Three measurements per decision, however, mean the complete request count is larger than 72; at 216 plus roughly 6–12 calibration requests, it can still fit under a 300-check budget if retries are limited.

If `/submit` responds with `correct:true`, its JSON body includes the flag.

## 4. Original scripts

The archive contains:

- `scripts/solve_v2.py`: the more robust client with one `requests.Session`, cookie and request-counter checks, median-based calibration and subset testing, and no submit when measurements disagree.
- `scripts/solve_basic.py`: a simpler threshold-based approach (using `max + 1.0 ms` rather than medians).
- `scripts/solve_fast.py`, `pos_probe.py`, `timing_probe.py`, and `timing_scan.py`: timing experiments, probes and response-format checks.

The original command is:

```bash
python scripts/solve_v2.py http://HOST:PORT
```

`solve_v2.py` checks that `requests_remaining` decreases, that the session cookie is stable, and that each subset decision agrees across all three samples. It recalibrates after every three recovered positions. If the service changes instance or secret during probing, the client aborts instead of submitting an untrusted guess.

## 5. Results and evidence status

The recorded approach reconstructs an 18-character hex token using timing-guided search. The challenge scoreboard marked the task as **Solved** (the source write-up mentions 152 solving teams, including SOC²). However, the saved secret and flag are explicitly labeled **candidates** in the original archive: the instance shut down after the event, so the exact value could not be independently retrieved again.

This qualification is important. Do not equate the archived candidate value with a newly authenticated response from the live `/submit` endpoint.

## 6. Attempts that failed

- Blind brute force over `16^18` secrets is infeasible.
- A yes/no oracle is unavailable because `/check` returns timing, not match results.
- Recreating an HTTP session for every measurement invalidates the search if different sessions choose different secrets. A stable cookie and monotonic request counter are required.
- Single-sample timings fluctuate; median and recalibration reduce noise, and the solver should refuse uncertain submissions.

## 7. Summary and lessons

A service that directly reports its regex execution time can provide a side channel. The archived solution constructs a position-dependent regex predicate and uses response timing as a binary classification oracle, eventually recovering the 18-character token and submitting it. The strongest engineering lesson is to **keep one session, calibrate, repeat measurements, and stop on inconsistent timing**. The precise regex timing effect should be reproduced before using the pattern outside this CTF environment.
