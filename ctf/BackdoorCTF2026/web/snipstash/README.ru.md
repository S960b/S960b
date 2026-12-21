# SnipStash - Prototype Pollution -> jQuery 3.5.1 DOMEval gadget

[Описание](README.ru.md) | [Решение](solve.ru.md) | [English](README.md) | [Задание](https://backdoor.infoseciitr.in/challenges#SnipStash-34) | [Турнир](../../README.ru.md)

**BackdoorCTF 2026 | Web | 473 полученных баллов | Решено**

- **Платформа:** CTF (web)
- **Категория:** Web
- **Сложность:** Medium
- **Флаг:** `flag{...}` (замаскирован)
- **Ссылка:** исходный инстанс уже недоступен, задача решалась онлайн

Страница показывает пользовательский HTML-сниппет (`?note=...`) и имеет форму отправки
ссылки админ-боту. Сниппет проходит санитайзер, а страница отдаётся со строгим CSP
(`script-src 'nonce-...' 'strict-dynamic'`), поэтому обычный inline-XSS не работает.
В бандле две ошибки: он собирает объект из `<input name=...>` в превью (prototype pollution
через `__proto__`), а ветка виджетов вызывает `$.ajax({url:'/widgets.json'})`. С
`Object.prototype.data = 'x=?'` jQuery 3.5.1 переходит в JSONP/script-режим, а `DOMEval`
читает унаследованный `Object.prototype.src`, из-за чего скрипт `data:text/javascript`
выполняется под `'strict-dynamic'`. Флаг лежал в `localStorage` бота.

Файлы:

- `solve.ru.md` - полный ход решения, для новичка, включая то, что не сработало
- `README.md`, `solve.md` - английские версии
- `scripts/exploit.py` - собирает URL с payload и отправляет его в `/report`
- `assets/app.bundle.js` - бандл приложения, как он отдавался инстансом
- `assets/report.js` - скрипт compose/report
- `assets/widget.chunk.js` - чанк виджетов, который грузит ветка widgets
- `assets/index.html` - шаблон страницы с примером note

Серверный исходный код в задачу не входил и в архив не включён; в `assets/` лежат
клиентские файлы в том виде, в каком их отдавал сервер.
