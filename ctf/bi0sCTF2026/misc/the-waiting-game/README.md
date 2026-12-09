# The Waiting Game (Misc / Timing Side Channel)

[Russian version](README.ru.md) | [Detailed solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/42)

**bi0sCTF 2026 | Miscellaneous | 100 points**

The service is a Flask HTTP app with two endpoints:

- `POST /check` accepts `{"pattern": "<regex>"}`, applies the regular expression to a secret 18-character lowercase hexadecimal token and reports `elapsed_ms` (CPU time) plus `requests_remaining`.
- `POST /submit` accepts `{"guess": "<18 hex chars>"}` and returns the flag if the guess matches.

The attack uses a CPU-time side channel amplified by regex backtracking. The candidate pattern

```regex
^(?=.{P}[C])(?:[0-9a-f]+)+$
```

tests whether the character at position `P` belongs to subset `C`. The implementation's reported timing is used as the binary oracle. A calibrated threshold and binary search over the 16 hex digits recover each of the 18 positions in roughly `18 × 4 = 72` subset decisions, plus calibration and repeated measurements.

The script `scripts/solve_v2.py` maintains one session cookie, measures medians, re-calibrates after every three characters, and submits the recovered token.

**Evidence qualification:** The challenge was marked Solved on the platform, but the secret/token and flag included in the repository are *candidates*, not independently reconfirmed after the service shut down. The source write-up explicitly makes this distinction. See [solve.md](solve.md).
