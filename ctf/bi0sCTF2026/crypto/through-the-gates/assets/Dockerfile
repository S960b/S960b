#sudo docker build -t through_the_gates .
#sudo docker run -d -p 5000:5000 --rm through_the_gates

FROM python:alpine

RUN apk update
RUN apk add socat
RUN export TERM="xterm-256color"

RUN adduser -D ctf -u 1000 -g 1000

### diretory setting
COPY --chown=ctf:ctf ./kzg.py /home/ctf/kzg.py
COPY --chown=ctf:ctf ./chall.py /home/ctf/chall.py

USER ctf

RUN pip install --upgrade pip
RUN pip install py_ecc==8.0.0


EXPOSE 5000

WORKDIR /home/ctf

CMD ["/usr/bin/socat", "tcp-listen:5000,reuseaddr,fork", "exec:\"python3 -u /home/ctf/chall.py\""]
