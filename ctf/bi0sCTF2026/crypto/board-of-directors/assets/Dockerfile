#sudo docker build -t board_of_directors .
#sudo docker run -d -p 6000:6000 --rm board_of_directors
FROM python:slim

RUN apt update
RUN apt install socat -y
RUN export TERM="xterm-256color"

RUN useradd -m -u 1000 -U -s /bin/bash ctf

### diretory setting
COPY --chown=ctf:ctf ./chall.py /home/ctf/chall.py
COPY --chown=ctf:ctf ./dkg.py /home/ctf/dkg.py
COPY --chown=ctf:ctf ./position.py /home/ctf/position.py


USER ctf

RUN pip install --upgrade pip
RUN pip install pycryptodome fastecdsa


EXPOSE 6000

WORKDIR /home/ctf

CMD ["/usr/bin/socat", "tcp-listen:6000,reuseaddr,fork", "exec:\"python3 -u /home/ctf/chall.py\""]