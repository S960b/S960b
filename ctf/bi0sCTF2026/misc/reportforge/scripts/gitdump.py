import urllib.request, zlib, os, sys

BASE="http://3.111.13.29:35857/.git"
OUT=sys.argv[1]
def get(p):
    return urllib.request.urlopen(BASE+p, timeout=10).read()

def obj(sha):
    data=get("/objects/%s/%s"%(sha[:2],sha[2:]))
    return zlib.decompress(data)

def parse(data, sha, prefix=""):
    kind, _, rest = data.partition(b" ")
    size, _, body = rest.partition(b"\x00")
    kind=kind.decode()
    if kind=="tree":
        i=0; entries=[]
        while i < len(body):
            j=body.index(b"\x00", i)
            mode, name = body[i:j].split(b" ",1)
            sha2=body[j+1:j+21].hex()
            entries.append((mode.decode(), name.decode(), sha2))
            i=j+21
        for mode,name,s in entries:
            print(prefix+("d " if mode.startswith("40") or mode=="40000" else "- ")+name+" "+s)
            sub=obj(s)
            parse(sub, s, prefix+"  ")
    elif kind=="blob":
        path=os.path.join(OUT, prefix.strip().replace("  ","/"))
        # not used
    else:
        print(body.decode(errors="replace"))

parse(obj(sys.argv[2]), sys.argv[2])
