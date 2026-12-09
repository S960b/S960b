#!/bin/sh

echo "${FLAG:-flag_not_set}" > /home/ctf/flag.txt

chown root:ctf /home/ctf/flag.txt
chmod 440 /home/ctf/flag.txt

exec su ctf -s /bin/sh -c \
'socat TCP-LISTEN:4444,reuseaddr,fork EXEC:/home/ctf/chall,stderr'