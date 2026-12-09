import os, sys, json
D = r"C:\Users\PROFES~1\AppData\Local\Temp\gigatool\bod"
sys.path.insert(0, D)
sys.path.insert(0, r"C:\Users\Professional\Documents\Школа21\Задачи\bios\1")

import dkg as _dkg
from dkg import DKG, share_to_json, sha256
from fastecdsa.curve import P256
G, q = P256.G, P256.q

FLAG = "bi0sCTF{r3al_l0cal_t3st_flag}"

Dm = DKG(10, 5)
X, pkc, skis = Dm.keygen()
AD = b"CEO position change request"
ctxt = Dm.encrypt(X, FLAG.encode(), AD)

# honest shares for a series of contexts, mimicking the server
rows = [dict(i=i, rows=[]) for i in range(10)]
for k in range(1, 6):
    dc = f"BoardAppeal{k}".encode()
    for i in range(10):
        dsi = Dm.decryptionsharegen(skis[i], ctxt, AD, dc)
        Wi, ei, xpp, zpp = dsi["share"]
        rows[i]["rows"].append(dict(ei=int(ei), xi_pprime=int(xpp), zi_pprime=int(zpp),
                                    Wi=[int(Wi.x), int(Wi.y)]))

import solve_board as sb
obs = {i: [dict(ei=r["ei"], xi_pprime=r["xi_pprime"], zi_pprime=r["zi_pprime"], Wi=r["Wi"]) for r in rows[i]["rows"]] for i in range(10)}

recovered = sb.recover_party_secrets(obs)
print("recovered parties:", sorted(recovered))
ok = all(recovered[i] == (int(skis[i]["pri"][0]), int(skis[i]["pri"][1])) for i in recovered)
print("secrets match skis:", ok)

# recover R,S from last context using recovered shares
dc_last = b"BoardAppeal5"
S_pt = int.from_bytes(sha256(str((AD, dc_last, ctxt)).encode()).digest()) * G
last_votes = [dict(i=i, share=dict(Wi=rows[i]["rows"][-1]["Wi"], ei=rows[i]["rows"][-1]["ei"],
                                   xi_pprime=rows[i]["rows"][-1]["xi_pprime"], zi_pprime=rows[i]["rows"][-1]["zi_pprime"])) for i in range(10)]
ctx = sb.recover_context_points(last_votes, recovered)
print("context recovered:", ctx is not None, "R ok:", ctx and ctx[0] == ctxt[0], "S ok:", ctx and S_pt == ctxt[1])

Rr, Ss = ctx
ids = sorted(recovered)[:5]
forged = [sb.make_decryption_share(i, *recovered[i], Rr, Ss) for i in ids]
dsis = [_dkg.share_from_json(f, 10) for f in forged]
print("validate:", Dm.validatedecryptionshares(X, ctxt, AD, dc_last, dsis, pkc))
print("token:", Dm.decrypt(dsis[:5], ctxt, AD).decode())
