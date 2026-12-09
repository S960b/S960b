A=bytes.fromhex("e8f525ca5e3ba4b3da761d7fa858827b42a64de01a73885b0ce17986462ad417")
opmap={A[10+k]:k for k in range(16)}
print(opmap)
prog=open("chronos_ext/prog.bin","rb").read()
ess=open("chronos_ext/ess.bin","rb").read()
seed=bytes.fromhex("e2d864e7"); m=bytes.fromhex("89015210f016b8c97067def18d89af3c")
M32=0xffffffff
mem=bytearray(0xc0); mem[0:16]=m; mem[16:20]=seed; mem[0x40:0x40+32]=ess
reg=[0]*32; pc=0; n=len(prog)//4; steps=0
while pc<n and steps<0x30d40:
    steps+=1
    b0,b1,b2,b3=prog[pc*4:pc*4+4]
    op=opmap.get(b0,99)
    a=b1&7; b=b2&7; imm=(b3<<8)|b2
    pc+=1
    if op==0: pass
    elif op==1: reg[a]=imm
    elif op==2: reg[a]=reg[b]
    elif op==3: reg[a]=(reg[a]+reg[b])&M32
    elif op==4: reg[a]=(reg[b]-reg[a])&M32
    elif op==5: reg[a]^=reg[b]
    elif op==6:
        c=b3&31; reg[a]=((reg[a]<<c)|(reg[a]>>((32-c)%32)))&M32
    elif op==7: reg[a]=(reg[a]*reg[b])&M32
    elif op==8: reg[a]&=reg[b]
    elif op==9: reg[a]=(reg[b]>>(b3&31))&M32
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
    elif op==15:
        c=reg[b3&7]&31; reg[a]=((reg[b]<<c)|(reg[b]>>((32-c)%32)))&M32
    else:
        reg[7]^=0xdeadbeef; reg[0]=(reg[0]+0x9e3779b9)&M32
print("steps",steps,"pc",pc)
print("mem40",mem[0x40:0x60].hex(),repr(bytes(mem[0x40:0x60])))
print("regs",[hex(x) for x in reg[:8]])
