S=/var/spool/reportforge
printf 'report_id: 1\noutput_name: x; /bin/echo OK > %s/proof; /usr/bin/touch /tmp/proof; #\n' "$S" > "$S/w.job"
cat "$S/w.job"
for i in 1 2 3 4 5 6 7; do sleep 10; echo "== t=$((i*10))s"; ls -la "$S"; done
echo ==PROOF
cat "$S/proof" 2>&1; ls -la /tmp/proof 2>&1
echo ==ID
id
