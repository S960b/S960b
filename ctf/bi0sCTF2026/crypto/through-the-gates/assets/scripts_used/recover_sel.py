import sys, time, itertools, json
sys.path.insert(0, r"<SRC>")
import kzg
from kzg import R, N, SEL_LEN, decode_instance, multi_scale1, normalize
from fractions import Fraction
from lll import lll_int

o = json.load(open("inst4.json"))
srs, C, evals, b = decode_instance(o)
g1 = srs.g1_pows
print("decoded")

def rref(A):
    A=[[Fraction(x) for x in row] for row in A]
    m=len(A); n=len(A[0]); piv=[]; r=0
    for c in range(n):
        p=None
        for i in range(r,m):
            if A[i][c]!=0: p=i; break
        if p is None: continue
        A[r],A[p]=A[p],A[r]
        pv=A[r][c]
        A[r]=[x/pv for x in A[r]]
        for i in range(m):
            if i!=r and A[i][c]!=0:
                f=A[i][c]
                A[i]=[A[i][j]-f*A[r][j] for j in range(n)]
        piv.append(c); r+=1
        if r==m: break
    return A,piv

B=[]
for i in range(32):
    r=[0]*33; r[i]=1; r[32]=b[i]; B.append(r)
r=[0]*33; r[32]=R; B.append(r)
t0=time.time()
red = lll_int(B)
print("lll", round(time.time()-t0,1), "s")

rows=[]
for row in red:
    c=row[:32]
    if not any(c): continue
    if sum(ci*bi for ci,bi in zip(c,b))%R!=0: continue
    rows.append((max(abs(v) for v in c), c))
rows.sort(key=lambda z:z[0])
# ???????????
sel_rows=[]
for norm,c in rows:
    if len(rref(sel_rows+[c])[1]) > len(sel_rows):
        sel_rows.append(c)
    if len(sel_rows)==16: break
print("rank of rels:", len(rref(sel_rows)[1]))

def zero_one(Cm):
    m=len(Cm); n=len(Cm[0])
    A,piv=rref(Cm)
    free=[j for j in range(n) if j not in piv]
    print("free dim", len(free))
    out=[]
    for bits in itertools.product((0,1), repeat=len(free)):
        v=[Fraction(0)]*n
        for j,val in zip(free,bits): v[j]=Fraction(val)
        ok=True
        for i,p in enumerate(piv):
            val=-sum(A[i][j]*v[j] for j in free)
            if val not in (0,1): ok=False; break
            v[p]=val
        if ok: out.append([int(x) for x in v])
    return out

vs = [v for v in zero_one(sel_rows) if any(v)]
print("nonzero 0/1 candidates:", len(vs), "weights", sorted(sum(v) for v in vs))

def solve_mod(A,bv):
    m=len(A); n=len(A[0])
    M=[[A[i][j]%R for j in range(n)]+[bv[i]%R] for i in range(m)]
    piv=[]; r=0
    for c in range(n):
        p=None
        for i in range(r,m):
            if M[i][c]%R: p=i; break
        if p is None: continue
        M[r],M[p]=M[p],M[r]
        inv=pow(M[r][c],-1,R)
        M[r]=[(x*inv)%R for x in M[r]]
        for i in range(m):
            if i!=r and M[i][c]%R:
                f=M[i][c]
                M[i]=[(M[i][j]-f*M[r][j])%R for j in range(n+1)]
        piv.append(c); r+=1
        if r==m: break
    if r<n: return None
    sol=[0]*n
    for i,c in enumerate(piv): sol[c]=M[i][n]
    if all(sum(A[i][j]*sol[j] for j in range(n))%R==bv[i]%R for i in range(m)):
        return sol
    return None

qL = normalize(C["qL"])
found=None
cnt=0
for sub in itertools.combinations(range(len(vs)), 16):
    Xp=[[vs[j][i] for j in sub] for i in range(32)]
    s=solve_mod(Xp,b)
    if s is None: continue
    cnt+=1
    cand=sorted(s)
    if any(x==0 for x in cand): continue
    cm=multi_scale1([(g1[i],c) for i,c in enumerate(cand)])
    if normalize(cm)==qL:
        found=cand; print("MATCH on combo", sub); break
print("tried", cnt)
if found:
    json.dump([hex(x) for x in found], open("sel4.json","w"))
    print("sel4 saved, first", hex(found[0]))
else:
    print("no match")
