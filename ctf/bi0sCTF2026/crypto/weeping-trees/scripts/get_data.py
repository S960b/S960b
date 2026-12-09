import socket, json, os

HOST = "3.111.13.29"
PORT = 33541
PROMPT = b"paths> "

def main():
    s = socket.create_connection((HOST, PORT), timeout=20)
    f = s.makefile("rb")

    def read_until_prompt():
        data = b""
        while not data.endswith(PROMPT):
            ch = f.read(1)
            if not ch:
                break
            data += ch
        return data

    def read_json():
        line = f.readline()
        if not line:
            raise EOFError("server closed")
        text = line.decode("utf-8", "replace").strip()
        if text.startswith("paths> "):
            text = text[len("paths> "):]
        # consume trailing prompt (7 bytes)
        prompt = f.read(len(PROMPT))
        if prompt != PROMPT:
            raise IOError(f"expected prompt, got {prompt!r}")
        return json.loads(text)

    def send(cmd):
        s.sendall((cmd + "\n").encode())

    menu = read_until_prompt()
    print("MENU len:", len(menu))

    send("1")
    mem = read_json()
    print("MEM:", mem)
    enc = None
    send("4")
    v = read_json()
    enc = v["SEALED"]
    print("VAULT:", enc)

    keys = {}
    for i in range(72):
        send(f"cmd {i}")
        keys[i] = read_json()
        if i % 12 == 11:
            print("cmd", i, "ok")

    tokens = {}
    for i in range(24):
        send(f"strip {i}")
        tokens[i] = read_json()
        print("strip", i, "ok")

    send("0")
    s.close()

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server_data.json")
    with open(path, "w") as fp:
        json.dump({"keys": keys, "tokens": tokens, "enc": enc}, fp)
    print("SAVED", path)
    print("key0:", json.dumps(keys[0])[:200])
    print("tok0:", json.dumps(tokens[0])[:120])

main()