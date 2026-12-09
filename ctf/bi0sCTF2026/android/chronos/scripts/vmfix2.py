L1=["ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
"ffffffffffffffffffffffffffffffffff04ffff03ffff0fffffffffffffffff",
"ffffffffffffffffffff08ffffffff02ffffffffffffffffffffffffffffffff",
"ffffffffffffffffffffffffffffffffffff0cffffffffff090effffffffffff",
"ffffffffffffffffff0bffffffffffffffffffffffffffffffffffffffff0aff",
"ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"]
L2=["ffffffffffffffffffff08ffffffff02ffffffffffffffffffffffffffffffff",
"ffffffffffffffffffffffffffffffffffff0cffffffffff090effffffffffff",
"ffffffffffffffffff0bffffffffffffffffffffffffffffffffffffffff0aff",
"ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
"00ffffffff05ffffffffffffffffffffffffffffffffffffffffffff0dff07ff",
"ffffffffffff06ffffffffffffffffffffffffffffffffffff01ffffffffffff"]
T=bytearray(b"\xff"*256)
for i,b in enumerate(bytes.fromhex("".join(L1))): T[i]=b
for i,b in enumerate(bytes.fromhex("".join(L2))): T[64+i]=b

prog=open("chronos_ext/prog.bin","rb").read()
ess=open("chronos_ext/ess.bin","rb").read()
seed=bytes.fromhex("e2d864e7")
m=bytes.fromhex("89015210f016b8c97067def18d89af3c")
M32=0xffffffff

def rol(x,s):
    s&=31
    return ((x<<s)|(x>>((32-s)%32)))&M32

mem=bytearray(0x100)
mem[0:16]=m; mem[16:20]=seed; mem[0x40:0x40+len(ess)]=ess
reg=[0]*32
pc=0; n=len(prog)//4; steps=0
while pc<n and steps<2000000:
    steps+=1
    b0,b1,b2,b3=prog[pc*4:pc*4+4]
    op=T[b0]; a=b1&7; b=b2&7; c=b3; imm=(c<<8)|b2
    ci=c&7
    pc+=1
    if op==0: pass
    elif op==1: reg[a]=imm
    elif op==2: reg[a]=reg[b]
    elif op==3: reg[a]=(reg[ci]+reg[b])&M32
    elif op==4: reg[a]=(reg[b]-reg[ci])&M32
    elif op==5: reg[a]=(reg[ci]^reg[b])&M32
    elif op==6: reg[a]=rol(reg[b],c)
    elif op==7: reg[a]=(reg[ci]*reg[b])&M32
    elif op==8: reg[a]=(reg[ci]&reg[b])&M32
    elif op==9: reg[a]=reg[b]>>(c&31)
    elif op==10: reg[a]=mem[reg[b]&0xff]
    elif op==11: mem[reg[a]&0xff]=reg[b]&0xff
    elif op==12:
        if reg[a]!=0:
            off=imm if imm<0x8000 else imm-0x10000
            pc+=off
    elif op==13:
        off=imm if imm<0x8000 else imm-0x10000
        pc+=off
    elif op==14: break
    elif op==15: reg[a]=rol(reg[b],reg[ci])
    else:
        reg[7]^=0xdeadbeef
        reg[0]=(reg[0]+0x9e3779b9)&M32

print("steps",steps,"pc",pc)
print("mem40", bytes(mem[0x40:0x60]))
print("mem40hex", bytes(mem[0x40:0x60]).hex())
print("memall", mem.hex())
print("regs",[hex(x) for x in reg[:12]])
