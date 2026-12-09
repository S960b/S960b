echo ---RENDERED---
ls -la /var/lib/reportforge/rendered 2>&1; cat /var/lib/reportforge/rendered/1.html 2>&1
echo ---SOCK---
python3 - <<'PY'
import socket
probes=[b"hello\n", b"GET /tmp/x\n", b"1002:/tmp/x:AAAA\n", b"ping\n"]
for p in probes:
    try:
        s=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(3); s.connect('/run/reportd.sock'); s.sendall(p)
        try: print(repr(p), '=>', repr(s.recv(4096)))
        except Exception as e: print(repr(p), 'recv err', e)
        s.close()
    except Exception as e: print(repr(p), 'conn err', e)
PY
