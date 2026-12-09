FROM ubuntu:24.04

RUN apt-get update && \
    apt-get install -y --no-install-recommends socat && \
    rm -rf /var/lib/apt/lists/*

RUN groupadd -r ctf && useradd -r -g ctf ctf

WORKDIR /home/ctf

COPY entrypoint.sh .
COPY chall .

RUN chown root:ctf chall && \
    chmod 550 chall && \
    chmod 755 entrypoint.sh

EXPOSE 4444

ENTRYPOINT ["./entrypoint.sh"]