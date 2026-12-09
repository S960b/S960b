#sudo docker build -t frostyy .
#sudo docker run -d -p 6000:6000 --rm frostyy
FROM python:slim

RUN apt update
RUN apt install socat -y
RUN export TERM="xterm-256color"

RUN useradd -m -u 1000 -U -s /bin/bash ctf

### diretory setting
COPY --chown=ctf:ctf ./challenge.py /home/ctf/challenge.py
COPY --chown=ctf:ctf ./frost2.py /home/ctf/frost2.py

USER ctf

EXPOSE 6000

WORKDIR /home/ctf

CMD ["/usr/bin/socat", "tcp-listen:6000,reuseaddr,fork", "exec:\"python3 -u /home/ctf/challenge.py\""]
