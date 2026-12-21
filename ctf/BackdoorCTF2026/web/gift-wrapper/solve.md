# Gift Wrapper: solving path

[Overview](README.md) | [Solution](solve.md) | [Русский](solve.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Gift%20Wrapper-3) | [Tournament](../../README.md)

## 0. What we need to accomplish

This task starts as an HTML card-preview application, **Wrapped Studio**, behind an nginx cache. A reviewer bot visits submitted URLs. On each visit it creates a fresh browser context, opens its private **Vault** notes service, adds a note containing the flag, then loads our reported Studio URL. The goal is to extract that note even though the Vault belongs to another origin.

The full chain is:

1. Map the source and find the cache-key omission.
2. Poison the `/studio?team=T` cache entry with a preview containing a hidden JavaScript loader.
3. Bypass the preview's guard and DOMPurify via HTML reserialization inside `<noscript>`.
4. Run JavaScript in the bot's Studio page, while its browser context still has the Vault session cookie.
5. Add controlled notes to that Vault session with cross-origin form submissions.
6. Turn the Vault's substring search into a one-bit oracle, using its weak ETag and Node's request-header limit.
7. Calibrate the threshold, identify present characters and extend a known substring to the right and left.
8. Send progress and the recovered flag to same-origin `/drop` endpoints.

## 1. Source layout and ports

The original `assets/public.zip` handout contains a complete Docker-based stack:

| Service | Purpose |
| --- | --- |
| `services/web` | Next.js 14.2.4 Studio; `dompurify` 3.3.1, `jsdom` 29.1.1 |
| `services/cache` | nginx caching responses from `web:3000` |
| `services/vault` | Express 5.2.1 / `express-session` private notes |
| `services/bot` | `puppeteer-core` reviewer |
| `services/ingress` | Layer-four forwarding into cache and Vault |

The event assigned `<host>:6012` to Studio and `<host>:6013` to Vault. Internally, the relevant names are `cache:8080` and `vault:3000`.

The bot starts Chrome from `/opt/cft/chrome/linux-152.0.7977.82/chrome-linux64/chrome` with `--js-flags=--noexpose_wasm,--jitless` and `--force-prefers-reduced-motion`. Its visit sequence:

1. Create a **new browser context**.
2. Open `http://vault:3000/`, enter the flag into `#create input[name=note]`, submit, wait a second, close that tab.
3. Open our Studio URL, wait `VISIT_SLEEP_MS = 110000` ms, and close.

The fresh browser context isolates visits, but the flag's Vault session cookie remains available to other pages in that same visit.

## 2. First bug: nginx ignores the html query

In `services/cache/nginx.conf`:

```nginx
proxy_cache_key "$host|$uri|$scope|$rscflag";
proxy_cache_valid 200 3600s;
proxy_ignore_headers Cache-Control Expires Vary;
```

Here `$scope` is derived from the validated `team` query parameter and `$rscflag` separates React Server Component requests. **The `html` parameter is not present.** The `$uri` variable contains only the path, `/studio`.

The Studio's `app/studio/page.js` reads `searchParams.html`, truncates it to 4096 characters, sanitizes it and renders its preview:

```jsx
const raw = String(searchParams?.html ?? '').slice(0, 4096);
const preview = reject(raw) ? '' : render(clean(raw));
// Preview inserted into <noscript> using dangerouslySetInnerHTML
```

Therefore, an initial request to `/studio?team=T&html=PAYLOAD` can cache an attacker-chosen preview for subsequent requests to **`/studio?team=T`**. The scope token `T` is a signed 32-character base64url value minted by Studio. It is also accepted as a `/drop?t=T` key.

The report endpoint will make the reviewer visit precisely the latter, clean-looking URL.

## 3. Second bug: sanitizer/parser mismatch inside noscript

The guard rejects a small set of explicit strings:

```text
/<script\b/i
/javascript:/i
/\bdata:text\/html/i
/<\s*iframe\b/i
```

DOMPurify then parses the HTML with `RETURN_DOM_FRAGMENT: true`, and the custom `render()` serializer iterates attributes using double quotes:

```javascript
const attrs = Array.from(n.attributes || [])
  .map(a => `${a.name}="${a.value}"`).join(' ');
```

Use the payload:

```html
<div title='</noscript><img src=x onerror="LOADER">'></div>
```

Step by step:

1. The input passes the regex block list.
2. DOMPurify sees a single `div`; the apparent `img` and `onerror` are only text **inside a single-quoted `title` attribute**.
3. `render()` emits the value inside **double quotes** without escaping the internal quotes:

   `<div title="</noscript><img src=x onerror="LOADER">">`

4. Next.js inserts that HTML into `<noscript>`. In the scripting-enabled browser, `</noscript>` terminates the element; `<img src=x onerror="LOADER">` is parsed as real markup and the handler runs.

The important issue is not that DOMPurify initially allowed an event handler. It did **not**: a different serialization and parsing context promoted attribute text into executable HTML.

## 4. The bot accepts only a restricted URL

The bot's `services/bot/shape.js` requires exactly:

```text
http://cache:8080/studio?team=<signed-token>
```

No extra query parameters and no different path or host are permitted. Submit through:

```http
POST /api/report
Content-Type: application/json

{"url":"http://cache:8080/studio?team=<TEAM>"}
```

The poisoned cache entry lets this shape check succeed while still delivering the injected preview. During the solve, the queue was saturated; archived observations reported `ahead=120`, `active=8`, `etaSeconds=1824`. Queue delay matters because the separate `/drop` payload slots expire after 600 seconds, so they may need refreshing while waiting for the bot.

## 5. Share the reviewer's Vault session

The challenge advertises `http://vault.wrapped.local:3001/`, but the bot actually writes its flag note at **`http://vault:3000/`**. Cookies are scoped to hostnames. A note sent to the advertised hostname enters a different session and cannot be used to search the bot's flag.

The injected script runs on the `cache:8080` origin. It cannot use `fetch` to read the cross-origin Vault response. Instead, it opens helper windows and submits an HTML `<form method=POST action="http://vault:3000/new">` with input name `note`. The browser's Vault session cookie accompanies that navigation.

The original exploit tries the advertised link first and detects an invalid calibration (`BADLOW`). It then falls back to `http://vault:3000`, which was the successful host.

## 6. The third trick: build a one-bit search oracle

The Vault filters stored notes using substring membership:

```javascript
getNotes(req.session.id).filter(note => note.includes(query))
```

Its EJS template renders each matching note inside `<li><%= note %></li>`. The output cannot be read from Studio because Vault is cross-origin, but **the output length affects Express's weak ETag**, which has the format:

```text
W/"<hexadecimal-body-length>-<hash>"
```

The browser's second navigation to the same URL sends `If-None-Match`. Node was configured with `maxHeaderSize=16384`; a sufficiently long request URL can cause **HTTP 431** on the conditional request.

The script pads each attacker-supplied note to precisely **2334 HTML-escaped characters**. Its `escLen()` reflects the EJS escaping: quotes and ampersands grow to entities, angle brackets grow accordingly.

With **one matching note**, the response body reaches **4095 = 0xFFF** bytes. With **two matching notes**, it exceeds **4096 = 0x1000**, adding one hexadecimal digit to the body-length portion of the ETag. This increases the next request's `If-None-Match` by one byte.

Choose a URL length right at the header-cap boundary. The one-byte difference converts the hidden condition into two outcomes:

| Query matches | Conditional request | Observable result |
| --- | --- | --- |
| One note | Header remains within limit; 304 | Normal helper history |
| Two or more notes | Header exceeds limit; HTTP 431 | Different helper history |

The exploit navigates a helper window twice to the same padded query URL, then back to `about:blank`, and compares `history.length`. The condition `(l2-l1)===2` is its one-bit result. Accessing the cross-origin `window.location` throws; the script uses that exception to detect when the navigation has taken place without reading the Vault page itself.

## 7. Calibrate instead of guessing the URL length

`findBoundary(q)` performs:

1. Test a short URL at `L=1000`, expecting a normal result (`false`).
2. Start at `L=15950`, increase by 50 until the probe flips to `true` (up to 16250).
3. Binary-search the last false and first true lengths.

**Recorded live threshold:** `15831/15832`. The script selects `L=15831`.

Controls are crucial: with one `@@@` note, `chk false`; after inserting a second note containing `@@@`, `CTRL true`. This checks that the bit changes with the number of matches, rather than only due to browser timing or navigation noise.

The local challenge-version Chrome 152 produced the measured `15831/15832` threshold, while Chrome 159 produced different measurements. This is why the payload calibrates inside the bot instead of hard-coding the boundary.

## 8. Recover the alphabet and choose an anchor

The injected script inserts a note containing characters from:

```text
abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_{}-
```

with separators, ensuring each single-character probe has at least one attacker-controlled match. For every candidate character `c`, a second match indicates `c` is also present in the flag note.

The recorded presence scan was:

```text
PRESENT abfgiklrstyz2{}
```

The digit `2` is from the earlier calibration note `@@@2`, **not** necessarily from the flag. The script rechecks candidates and prioritizes common characters using `ORDER`.

It chooses `{` as the anchor if present; otherwise it falls back to the least likely candidate.

## 9. Extend the flag in both directions

Suppose the currently known substring is `q`. For each candidate character `c`:

- `stepR(q)` inserts a note containing `q+c` and asks whether the flag also contains `q+c`.
- `stepL(q)` tests `c+q`.

Candidate strings are packed into 2334-escaped-character notes to reduce requests. The oracle's second match reveals the correct extension; `pick()` confirms the first hit with a separate probe. Continue until no candidate matches.

Recorded excerpt:

```text
ANCHOR {
R 0  l -> {l
R 1  b -> {lb
...
R 10 k -> {lbszskyritk
R 11 } -> {lbszskyritk}
R 12 END
L 0  g -> g{lbszskyritk}
L 1  a -> ag{lbszskyritk}
L 2  l -> lag{lbszskyritk}
L 3  f -> flag{lbs...ritk}
L 4  END
RESULT flag{lbs...ritk}
```

The supplied materials intentionally show only a partly masked result, **`flag{lbs...ritk}`**, not a fully reproducible plaintext flag.

## 10. Deploy and collect the result

The supplied `scripts/deploy.py`:

1. Mints a team token, two script storage tokens, and separate log/exfiltration tokens via `GET /studio`.
2. Splits `scripts/exploit.js` into two chunks of at most 4096 bytes; uploads them to `POST /drop?t=...`, then reads them back for verification.
3. Creates the small HTML `onerror` loader. That loader fetches both chunks from same-origin `/drop` and runs `eval(part1+part2)`.
4. Requests `/studio?team=T&html=ENCODED_PAYLOAD` with host `cache:8080` to poison the nginx cache.
5. Verifies that `/studio?team=T` contains the loader, and submits the allowed URL to `POST /api/report`.
6. Prints the token and URL identifiers. The JavaScript writes rolling diagnostics to the `LOG` drop slot and recovered text to `EXF`.

Use the historical instance environment variables (replace `<host>` and the port as appropriate):

```bash
GIFT_HOST=<host> GIFT_PORT=6012 python3 scripts/deploy.py
```

The live bot used `VISIT_SLEEP_MS=110000`, so the injected script needed to be efficient. It parallelizes probes across eight helper windows (`W=8`).

## 11. Failed hypotheses and lessons

- Directly reading Vault from our machine could not access the reviewer's session.
- The advertised Vault hostname had a different cookie scope; the first calibration failed `BADLOW`.
- Plain `<script>`, `javascript:`, `data:text/html` and `iframe` payloads were rejected or cleaned; the parser differential was needed.
- Guessing or enumerating signed tokens was not viable.
- Direct cross-origin DOM access was blocked by the same-origin policy; the ETag/header-limit trick leaked one bit without reading the response body.
- Hard-coded header thresholds broke across Chrome versions; dynamic binary search plus controls was essential.

**Takeaway:** An ignored cache-key parameter can turn a harmless preview into persistent attacker-controlled HTML; sanitization is undermined when the output is reserialized into a different parser context; and an ETag's length, combined with a request-size limit, can create a high-bandwidth cross-origin oracle. The source write-up records a successful extraction, but masks the flag's middle characters in the published evidence.
