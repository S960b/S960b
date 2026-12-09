# Last_Voyage (hardware)

[Русская версия](README.ru.md) | [Full solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/10)

**bi0sCTF 2026 | Hardware | 100 points | Solved 5 December 2026**

## Challenge

The supplied input was `last_voyage.wav`, a recording of a digital radio transmission. The objective was to recover the information carried in the signal and obtain the CTF flag.

The file is a two-channel IQ recording at 288,000 samples/s, approximately 156.786 seconds long. Signal analysis indicated a 72 kbaud, four-samples-per-symbol transmission. The important distinction is that the WAV must be treated as complex I/Q samples, not ordinary audible speech.

## Result

The previous solve session reported successful differential OQPSK decoding, synchronization on the CCSDS marker `1ACFFC1D`, recovery of 1,378 frames, and reconstruction of an image labelled **ORION-7**.

The recovered image includes the labels `ORION-7 · IDX SEQ`, `LAST KNOWN FIX`, and `ANOMALY: ORION-7 / KEY = I+II+III`; its three labelled routes contain the sequences shown in [solve.md](solve.md). The session also reported an AES-GCM authentication check and the final flag:

```text
bi0sctf{r37urn_t0_er1d}
```

**Evidence boundary:** The original WAV and reconstructed image were located in the earlier conversation's file library, but the demodulator/decoder scripts, exact key derivation, nonce, ciphertext and AES-GCM verification transcript are not currently available. Consequently this is a documented reconstruction of the earlier solve, **not** a newly executed end-to-end reproduction. No solver code or original WAV is fabricated or committed.

See [solve.md](solve.md) for the analytical path, the recovered constellation indexes, and the precise limits of the surviving evidence.
