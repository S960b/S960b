# Last_Voyage — solution

[Русская версия](solve.ru.md) | [Task overview](README.md)

## 1. Treat the WAV as a radio capture

The input, `last_voyage.wav`, contains two channels of sampled data. In this context the channels represent the in-phase (**I**) and quadrature (**Q**) components of a complex baseband signal, rather than a stereo audio recording. The analysis recorded:

| Property | Observation |
| --- | --- |
| Sampling rate | 288,000 Hz |
| Channels | 2 (I/Q) |
| Duration | approximately 156.786 s |
| Modulation family | QPSK/OQPSK |
| Symbol rate | 72,000 symbols/s |
| Samples per symbol | 4 |

An ordinary audio transcription or spectrum of audible frequencies would not recover the transmitted bits. The signal has to pass through symbol synchronization, phase/bit recovery and channel decoding.

## 2. Explore the modulation and coding

The earlier investigation initially treated the signal as QPSK. Direct QPSK, differential decoding and Viterbi experiments failed to yield a consistent frame stream. A Meteor-LRPT-like transmission at 72 kbaud was considered as a useful *analogy*, not as a verified identification of the transmitter.

The attempts included convolutional decoder polynomial pairs `0x6D/0x4F` and `0x79/0x5B`, alternative I/Q ordering, sign inversions, bit shifts and searches for the standard CCSDS attached sync marker.

The successful route recorded in the solve session used **OQPSK with differential coding**. OQPSK offsets the transitions of the two quadrature branches. Correctly handling that offset, differential state and symbol alignment is essential; merely interpreting each pair of I/Q samples as independently coded QPSK bits did not work.

The original working decoder and its exact timing/phase parameters have not survived in the accessible files. We therefore cannot supply an independently reproducible command line for this stage.

## 3. Find CCSDS frames

The recovered bitstream was synchronized by searching for the CCSDS marker:

```text
1A CF FC 1D
```

The previous solution reported **1,378 recovered frames**. This distinguished the useful decoded stream from the many false symbol mappings tested earlier. The complete raw frame dump is not available in the surviving materials.

## 4. Recover the ORION-7 image

The earlier session produced `lv_imgTrue.png`, a reconstructed 1,568 × 928 image. Unlike an interpretation of noisy samples, the image was available for direct inspection. It depicts three labelled paths of numbered stars and contains these texts:

```text
ORION-7 · IDX SEQ
LAST KNOWN FIX
ANOMALY: ORION-7
KEY = I+II+III
```

The visible numeric indexes, read along each connected line, are:

```text
SEQ I:   1  12  24  14  19  20  6  10  1
SEQ II:  3  21  24
SEQ III: 19  13  10
```

These three lines and the explicit `KEY = I+II+III` hint establish that the image is not just decorative: it carries ordered data for the next stage. The label `IDX SEQ` points to indexes/sequences, but the exact key-derivation algorithm is not present in the accessible record. Do not equate the raw numbers with an AES key without a demonstrated derivation.

## 5. Final cryptographic step and flag

The final message of the earlier solving session reported **AES-GCM authentication success** and the flag:

```text
bi0sctf{r37urn_t0_er1d}
```

AES-GCM is authenticated encryption: checking the authentication tag matters because it verifies the key and plaintext against the ciphertext. However, the available record does **not** contain the specific key, nonce, AAD, ciphertext, or verification code used in that step. This write-up faithfully records the result but cannot independently substantiate or replay the final decryption.

## 6. Reproducibility and lessons

**Available from the earlier work:** the original `last_voyage.wav` (about 180.6 MB, stored outside GitHub) and recovered `lv_imgTrue.png`; metadata for the IQ capture; an earlier report of 1,378 CCSDS frames; the numeric sequences visibly encoded in the image; and the reported final flag.

**Missing:** working demodulator and frame-decoding source, decoded CCSDS frame payloads, the intermediate key derivation and the AES-GCM verification transcript. They have not been fabricated or silently replaced by sample scripts.

The critical workflow is **IQ samples → OQPSK/differential decoding → CCSDS synchronization → image reconstruction → numbered constellation sequences → authenticated decryption**. The principal lesson is to verify the modulation and synchronization before attempting to interpret the payload, and to retain intermediate artifacts if an end-to-end solve is to be reproducible.
