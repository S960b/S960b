#sudo docker build -t weeping_trees .
#sudo docker run -d -p 5000:5000 --rm weeping_trees

FROM python:3.12-alpine

RUN apk add --no-cache socat

RUN adduser -D ctf -u 1000
ENV PYTHONIOENCODING=utf-8:replace

### directory setting
COPY --chown=ctf:ctf ./chall.py /home/ctf/chall.py
COPY --chown=ctf:ctf ./dpf.py /home/ctf/dpf.py
COPY --chown=ctf:ctf ./prng.py /home/ctf/prng.py

USER ctf

EXPOSE 5000

WORKDIR /home/ctf

CMD ["/usr/bin/socat", "-T310", "tcp-listen:5000,reuseaddr,fork", "exec:\"python3 -u /home/ctf/chall.py\""]
