# Gift Wrapper (Web)

[Overview](README.md) | [Solution](solve.md) | [Русский](README.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Gift%20Wrapper-3) | [Tournament](../../README.md)

**BackdoorCTF 2026 | Web | 484 points earned | Solved**

The challenge combines a **Next.js HTML card studio**, a public **nginx cache**, an internal **Express Vault** for private notes, and a **Puppeteer reviewer bot**. The reviewer creates a note containing the flag in its own Vault session, then visits a URL submitted by us.

The exploit requires more than a simple XSS. A cache-key mistake, an HTML parsing differential, and an unusual cross-origin side channel must all be chained:

1. nginx caches `/studio?team=T&html=PAYLOAD` under the same key as `/studio?team=T` because `html` is missing from its cache key.
2. The Studio's sanitizer serializes an attribute with different quotes and inserts it into `<noscript>`; a concealed `</noscript><img onerror=...>` is reinterpreted as executable markup when the browser parses it.
3. The injected script submits forms to Vault using the reviewer's cookie and inserts padded notes.
4. An Express ETag grows by one hexadecimal character at the `0xFFF/0x1000` response-body length boundary. The additional byte in the browser's conditional request causes HTTP **431** when a carefully calibrated URL crosses Node's **16,384-byte request-header limit**.
5. The script observes the one-bit result through the helper window's history length, uses substring queries to reconstruct the flag around `{`, then writes the result to a same-origin `/drop` slot.

The source investigation measured the URL threshold at **15831/15832** on the challenge browser. Recovered flag text is partially masked in the supplied report as `flag{lbs...ritk}`.

## Materials and reproduction

- [solve.md](solve.md) documents the complete exploit logic, tests, timing, failed attempts, and recovered result.
- [scripts/deploy.py](scripts/deploy.py) mints signed team/drop tokens, splits and uploads JavaScript, poisons the cache, and reports the poisoned URL.
- [scripts/exploit.js](scripts/exploit.js) performs runtime calibration, substring recovery, and same-origin exfiltration.
- `assets/public.zip` is the organizer's challenge source bundle (Next.js, nginx, Vault, Puppeteer, ingress); **see the asset note for availability**.

Historical instance ports in the write-up are `6012` (Studio) and `6013` (Vault); the hostname is masked as `<host>`. No claim is made that the expired remote service can be rerun today.
