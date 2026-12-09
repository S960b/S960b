import socket, time
s=socket.create_connection(("<HOST>",<PORT>), timeout=60)
s.settimeout(15)
def rd():
    b=b""
    try:
        while True:
            c=s.recv(4096)
            if not c: break
            b+=c
    except Exception: pass
    return b.decode(errors="replace")
rd()
s.sendall(b"2\n")
time.sleep(6)
print(rd())
s.close()
