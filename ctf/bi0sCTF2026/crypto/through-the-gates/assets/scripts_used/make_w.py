import sys, json
sys.path.insert(0, r"<SRC>")
import kzg
from kzg import R, OMEGA_N, decode_instance
from py_ecc.optimized_bls12_381 import multiply, add, Z1, normalize

o = json.load(open("inst4.json"))
srs, C, evals, b = decode_instance(o)
sel = [int(x,16) for x in json.load(open("sel4.json"))]
ch = kzg.challenges(C, evals, sel, Z1, Z1)
zeta, mu = ch["zeta"], ch["mu"]
zomega = zeta*OMEGA_N % R
Fz, Fw = kzg.targets(C, evals, ch)[:2]
lam = mu*((zomega-zeta)%R)%R
print("lam", lam)
if lam==0:
    print("degenerate")
else:
    inv = pow(lam,-1,R)
    T = add(Fz, multiply(Fw, mu%R))
    Ww = multiply(T, (-inv)%R)
    Wz = multiply(Ww, (-mu)%R)
    print("works,stage,mirror =", kzg.verify(srs, C, evals, sel, Wz, Ww))
    nx, ny = normalize(Wz); mx, my = normalize(Ww)
    json.dump({"selector":[hex(x) for x in sel],
               "W_zeta":[hex(int(nx)),hex(int(ny))],
               "W_zomega":[hex(int(mx)),hex(int(my))]}, open("sub4.json","w"))
    print("sub4 saved")
