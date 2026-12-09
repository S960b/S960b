import re, base64, sys
d = open('/tmp/Br3.html', encoding='utf-8', errors='replace').read()
m = re.search(r'pre-wrap;">([A-Za-z0-9+/=\s]+)</div>', d)
if not m:
    print('no b64'); sys.exit(1)
b64 = re.sub(r'\s+', '', m.group(1))
raw = base64.b64decode(b64 + '=' * (-len(b64) % 4))
out = '/mnt/c/Users/Professional/Documents/MultiTool/HomeChats/Chat-94/ctf/reportforge/reportd.bin'
open(out, 'wb').write(raw)
print('saved', len(raw), raw[:4])
