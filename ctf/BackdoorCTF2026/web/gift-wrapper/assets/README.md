# Gift Wrapper: source archive and extracted evidence

The original organizer handout is `assets/public.zip` from the supplied `gift-wrapper.zip`.
It contains the complete `wrapped/` Docker stack: Next.js web app, nginx cache,
Express Vault, Puppeteer reviewer, ingress, compose files and lockfiles.

**Archive integrity details (original user attachment):**

```text
Filename:       public.zip
Uncompressed:   source tree with 39 files (plus directory entries)
Archive size:   45,751 bytes
SHA-256:        d54b15893322648674e8da95a900a76aa4785c97eda52fcd8a00dec1cebcdbbb
```

The binary archive itself could not be uploaded through the available GitHub connector in this
publication. **It is not present at this repository path.** For independent reproduction,
the original challenge handout remains necessary.

Selected original source files needed to understand the vulnerabilities were extracted and
committed **verbatim** under `assets/wrapped/`:

- `services/cache/nginx.conf` — nginx cache key, bypass conditions and proxy routes.
- `services/web/app/studio/page.js` — HTML preview insertion into `<noscript>`.
- `services/web/lib/guard.js` — regex blocklist.
- `services/web/lib/markup.js` — unescaped attribute reserialization.
- `services/bot/shape.js` — accepted reviewer URL syntax.

These selected files were checked against the original inner ZIP using Git blob SHA-1.
Other source files are not included here; the written solution identifies their paths
and describes the relevant behavior.
