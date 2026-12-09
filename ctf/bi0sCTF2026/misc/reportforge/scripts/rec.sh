#!/bin/sh
OUT=/var/spool/reportforge/r.out
{
echo "== ID"; id
echo "== KERNEL"; uname -a
echo "== PASSWD"; cat /etc/passwd
echo "== SBIN"; ls -la /usr/local/sbin /usr/sbin/reportd 2>&1
echo "== OPT"; ls -la /opt/reportforge /opt/reportforge/bin 2>&1
echo "== VARLIB"; ls -la /var/lib/reportforge /var/lib/reportforge/rendered 2>&1
echo "== HPOME"; ls -la /home 2>&1
echo "== CRONTAB"; cat /etc/crontab 2>&1; ls -la /etc/cron.d 2>&1; cat /etc/cron.d/* 2>&1
echo "== SUID"; find / -perm -4000 -type f 2>/dev/null | head -20
echo "== RUN"; ls -la /run 2>&1 | head -20
echo "== CONF"; for f in /etc/reportd.conf /etc/reportd/* /opt/reportforge/reportd.conf /etc/default/reportd; do [ -e "$f" ] && echo "-- $f" && cat "$f" 2>&1; done
echo "== TRY READ BIN"; head -c 16 /usr/local/sbin/reportd 2>&1 | od -An -tx1 2>&1; cp /usr/local/sbin/reportd /var/spool/reportforge/rd.bin 2>&1; ls -la /var/spool/reportforge/rd.bin 2>&1
echo "== PROC2 EXE"; ls -la /proc/2/exe 2>&1; cp /proc/2/exe /var/spool/reportforge/rd2.bin 2>&1; ls -la /var/spool/reportforge/rd2.bin 2>&1
echo "== SOCK VARIANTS"
python3 - <<'PY'
import socket
tests=[b"\n", b"help\n", b"AUTH root\n", b"auth\n", b"STATUS\n", b"READ /etc/hostname\n",
       b"read /etc/hostname\n", b"GET /etc/hostname\n", b"PING\n", b"VERSION\n", b"uid\n"]
for t in tests:
    try:
        s=socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect('/run/reportd.sock')
        s.sendall(t)
        try: r=s.recv(4096)
        except Exception as e: r=('recv:'+str(e)).encode()
        print(repr(t),'=>',repr(r))
        s.close()
    except Exception as e:
        print(repr(t),'CONN',e)
PY
} > $OUT 2>&1
chmod 666 $OUT
