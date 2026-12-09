import json, urllib.request
RPC="http://<HOST>:<PORT>"
def rpc(m,p):
    req=urllib.request.Request(RPC, data=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode(), headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read().decode())
from Crypto.Hash import keccak
def sel(sig):
    h=keccak.new(digest_bits=256); h.update(sig.encode()); return "0x"+h.digest()[:4].hex()
setup="0x<SETUP>"
player="0x<PLAYER>"
print("receipt", rpc("eth_getTransactionReceipt",["0x20b362b44d73abd2b29178619154c0f025b6e298b1b884984" if False else "0x20b362b44d73abd2b29178619154c0f025b6e298b1b8849884bc9d4a3c4a0dc3"]))
print("player bal", int(rpc("eth_getBalance",[player,"latest"])["result"],16)/1e18)
print("treasury bal", int(rpc("eth_getBalance",["0x<TREASURY>","latest"])["result"],16)/1e18)
print("isSolved", rpc("eth_call",[{"to":setup,"data":sel("isSolved()")},"latest"]))
