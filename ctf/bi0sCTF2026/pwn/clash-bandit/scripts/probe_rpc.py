import json, urllib.request
RPC="http://<HOST>:<PORT>"
def rpc(method, params):
    req=urllib.request.Request(RPC, data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(), headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())
print("chainId", rpc("eth_chainId", []))
setup="0x<SETUP>"
player="0x<PLAYER>"
print("code len", len(rpc("eth_getCode",[setup,"latest"])["result"]))
print("player bal", int(rpc("eth_getBalance",[player,"latest"])["result"],16))
print("gasPrice", rpc("eth_gasPrice",[]))
print("nonce", rpc("eth_getTransactionCount",[player,"latest"]))
from Crypto.Hash import keccak
def k(b):
    h=keccak.new(digest_bits=256); h.update(b); return h.digest()
print("sel treasury()", k(b"treasury()")[:4].hex())
print("sel execute(bytes32,bytes)", k(b"execute(bytes32,bytes)")[:4].hex())
r=rpc("eth_call",[{"to":setup,"data":"0x"+k(b"treasury()")[:4].hex()},"latest"])
print("treasury raw", r)
print("execModule?", rpc("eth_call",[{"to":setup,"data":"0x"+k(b"executionModule()")[:4].hex()},"latest"]))
print("solved?", rpc("eth_call",[{"to":setup,"data":"0x"+k(b"isSolved()")[:4].hex()},"latest"]))
