import sys
sys.path.insert(0, r"C:\Users\Professional\Documents\MultiTool\HomeChats\Chat-94\ctf\chronos_ext\app")
import chronos_engine as ce

s = ce._INIT
runes = []
ST = ce._ST
import itertools
# brute force stage by stage
states = {ce._INIT: []}
for stage,(k,r,sh,t) in enumerate(ST):
    nxt = {}
    for st, path in states.items():
        for b in range(256):
            s2 = ce._step(st, b, stage, k, r)
            if ((s2 >> sh) & 0xFFFF) == t:
                nxt.setdefault(s2, path+[b])
    states = nxt
    print("stage", stage, "candidates", len(states))
    if not states: break
for st,path in states.items():
    print(bytes(path).hex(), hex(st))
    g = ce.Grimoire()
    ok = all(g.feed(b) for b in path)
    print("verify", ok, g.seal())
