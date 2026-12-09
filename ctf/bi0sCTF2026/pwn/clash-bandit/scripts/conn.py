import socket
s = socket.create_connection(("<HOST>", <PORT>), timeout=60)
s.settimeout(70)
buf=b""
try:
    while True:
        c=s.recv(4096)
        if not c: break
        buf+=c
        if b">" in buf or b"?" in buf[-40:]: break
except Exception as e:
    print("err", type(e).__name__)
print(buf.decode(errors="replace"))
s.close()
