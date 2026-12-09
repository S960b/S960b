import sys, struct
prog=open("chronos_ext/prog.bin","rb").read()
ess=open("chronos_ext/ess.bin","rb").read()
seed=bytes.fromhex("6ea94e4b")
m=bytes.fromhex("89015210f016b8c97067def18d89af3c")
M32=0xffffffff
st=struct.unpack("<I",seed)[0]
st=int.from_bytes(seed,"little")
st=((st>>24)&0xff)|((st>>8)&0xff00)|((st<<8)&0xff0000)|((st<<24)&0xff000000)
st ^= 0xa5a5a5a5
if st==0: st=0x6d2b79f5
S=list(range(256))
def xs(x):
    x^=(x<<13)&M32; x^=x>>17; x^=(x<<5)&M32; return x&M32
for i in range(255,0,-1):
    st=xs(st); j=st%256
    S[i],S[j]=S[j],S[i]
mem=bytearray(0xc0)
mem[0:16]=m; mem[16:20]=seed; mem[0x40:0x40+len(ess)]=ess
reg=[0]*32
pc=0
n=len(prog)//4
steps=0
out=[]
while pc < n:
    steps+=1
    if steps>0x30d40: break
    b0,b1,b2,b3=prog[pc*4:pc*4+4]
    op=S[b0]
    a=b1&7; b=b2&7; imm=(b3<<8)|b2
    pc+=1
    if op==0: pass
    elif op==1: reg[a]=imm
    elif op==2: reg[a]=reg[b]
    elif op==3: reg[a]=(reg[a]+reg[b])&M32
    elif op==4: reg[a]=(reg[b]-reg[a])&M32
    elif op==5: reg[a]^=reg[b]
    elif op==6: c=b3; reg[a]=((reg[a]<<c)|(reg[a]>>(32-c)))&M32
    elif op==7: reg[a]=(reg[a]*reg[b])&M32
    elif op==8: reg[a]&=reg[b]
    elif op==9: reg[a]=(reg[b]>>b3)&M32
    elif op==10: reg[a]=mem[reg[b]&0xbf]
    elif op==11: mem[reg[a]&0xbf]=reg[b]&0xff
    elif op==12:
        if reg[a]!=0:
            off=imm if imm<0x8000 else imm-0x10000
            pc+=off
    elif op==13:
        off=imm if imm<0x8000 else imm-0x10000
        pc+=off
    elif op==14: break
    elif op==15: c=reg[b3&7]&31; reg[a]=((reg[b]<<c)|(reg[b]>>(32-c)))&M32
    else:
        reg[7]^=0xdeadbeef; reg[0]=(reg[0]+0x9e3779b9)&M32
print("steps",steps,"pc",pc)
print("mem40:",mem[0x40:0x60].hex())
print("mem:",mem.hex())
print("regs:",[hex(x) for x in reg[:8]])
