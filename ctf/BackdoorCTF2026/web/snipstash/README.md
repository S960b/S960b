# SnipStash - Prototype Pollution -> jQuery 3.5.1 DOMEval gadget

[Overview](README.md) | [Solution](solve.md) | [Русский](README.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#SnipStash-34) | [Tournament](../../README.md)

**BackdoorCTF 2026 | Web | 473 points earned | Solved**

- **Platform:** CTF (web)
- **Category:** Web
- **Difficulty:** Medium
- **Flag:** `flag{...}` (masked)
- **Link:** original instance is no longer reachable, the task was solved online

A page that renders a user-supplied HTML snippet (`?note=...`) and a report form that sends a
URL to an admin bot. The snippet is sanitized, and the page is served with a strict CSP
(`script-src 'nonce-...' 'strict-dynamic'`), so inline XSS does not work. The bundle has
two flaws: it builds an object from `<input name=...>` in the preview (prototype pollution
through `__proto__`), and its widgets branch calls `$.ajax({url:'/widgets.json'})`. With
`Object.prototype.data = 'x=?'` jQuery 3.5.1 enters JSONP/script mode, and `DOMEval` reads
the inherited `Object.prototype.src`, so a `data:text/javascript` script runs under
`'strict-dynamic'`. The flag was in the bot's `localStorage`.

Files:

- `solve.md` - full solving path, beginner level, including what did not work
- `README.ru.md`, `solve.ru.md` - Russian copies
- `scripts/exploit.py` - builds the payload URL and reports it to `/report`
- `assets/app.bundle.js` - the application bundle served by the instance
- `assets/report.js` - the compose/report script
- `assets/widget.chunk.js` - the widget chunk loaded by the widgets branch
- `assets/index.html` - the page template with a sample note

Server-side source code was not part of the task and is not included; `assets/` holds the
client files as served.
