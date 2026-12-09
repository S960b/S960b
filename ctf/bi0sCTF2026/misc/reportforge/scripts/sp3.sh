#!/bin/sh
OUT=/var/spool/reportforge/bin.out
{
echo "== ID"; id
echo "== PROC2"; ls -la /proc/2/ 2>&1 | head -6
echo "== EXE"; ls -la /proc/2/exe 2>&1; readlink /proc/2/exe 2>&1
echo "== CMDLINE"; tr '\0' ' ' < /proc/2/cmdline 2>&1; echo
echo "== STATUS"; grep -E 'Uid|Gid|Cap|NoNewPrivs' /proc/2/status 2>&1
echo "== SBIN"; ls -la /usr/local/sbin 2>&1
echo "== COPY"; cp /proc/2/exe /var/spool/reportforge/reportd.bin 2>&1; ls -la /var/spool/reportforge/reportd.bin 2>&1
echo "== FILE"; file /var/spool/reportforge/reportd.bin 2>&1
echo "== STRINGS"; strings -a /var/spool/reportforge/reportd.bin 2>/dev/null | head -60
echo "== STRINGS2"; strings -a /var/spool/reportforge/reportd.bin 2>/dev/null | grep -iE 'auth|token|secret|key|root|flag|path|allow|denied|secret' | head -40
echo "== RENDERED"; ls -la /var/lib/reportforge/rendered 2>&1 | head
echo "== LIB"; ls -la /var/lib/reportforge 2>&1
} > $OUT 2>&1
chmod 666 $OUT
