import sys, time, math
from gmpy2 import mpz, mpq
from lll_int import gram_schmidt_init

def swap_adjacent(B,d,lam,k):
    # swap rows k and k-1 (k>=1)
    L=lam[k][k-1]
    D=d[k-1]; E=d[k]; F=d[k+1]
    num=D*F + L*L
    if num % E != 0:
        raise ArithmeticError(("Enew",k,num,E))
    Enew=num//E
    n=len(B)
    # update rows i>k
    for i in range(k+1,n):
        Xi=lam[i][k]; Yi=lam[i][k-1]
        numX=F*Yi - L*Xi
        if numX % E != 0:
            raise ArithmeticError(("newX",k,i,numX,E))
        newX=numX//E
        numY=L*newX + Enew*Xi
        if numY % F != 0:
            raise ArithmeticError(("newY",k,i,numY,F))
        newY=numY//F
        lam[i][k]=newX; lam[i][k-1]=newY
    B[k],B[k-1]=B[k-1],B[k]
    old_k=lam[k]; old_km1=lam[k-1]
    lam[k]=old_km1+[L]
    lam[k-1]=old_k[:k-1]
    d[k]=Enew

def row_add_earlier_to_later(B,d,lam,target,source,c):
    if c==0: return
    row=lam[target]; srow=lam[source]
    for l in range(source):
        row[l] = row[l] + c*srow[l]
    row[source] = row[source] + c*d[source+1]
    bt=B[target]; bs=B[source]
    B[target]=[a + c*b for a,b in zip(bt,bs)]

def add_row_to_earlier(B,d,lam,target,source,c):
    if c==0: return
    # source > target
    for idx in range(source, target+1, -1):
        swap_adjacent(B,d,lam,idx)
    swap_adjacent(B,d,lam,target+1)
    row_add_earlier_to_later(B,d,lam,target+1,target,c)
    swap_adjacent(B,d,lam,target+1)
    for idx in range(target+2, source+1):
        swap_adjacent(B,d,lam,idx)

def lll_reduce_from(B,d,lam,k_start=1,delta_num=3,delta_den=4,verbose=False,max_iter=5000000):
    n=len(B)
    k=max(int(k_start),1)
    it=0; swaps=0; t0=time.time()
    while k<n:
        it+=1
        if it>max_iter:
            print("MAXIT lll"); break
        for j in range(k-1,-1,-1):
            v=lam[k][j]; den=d[j+1]
            if 2*abs(v) > den:
                r=(2*v + den)//(2*den)
                if r!=0:
                    r=int(r)
                    bk=B[k]; bj=B[j]
                    B[k]=[a-r*b for a,b in zip(bk,bj)]
                    lamk=lam[k]; lamj=lam[j]
                    for l in range(j):
                        lamk[l] = lamk[l] - r*lamj[l]
                    lamk[j] = lamk[j] - r*den
        L=lam[k][k-1]
        if delta_den*d[k+1]*d[k-1] >= delta_num*d[k]*d[k] - delta_den*L*L:
            k+=1
        else:
            swap_adjacent(B,d,lam,k)
            swaps+=1
            k=max(k-1,1)
    if verbose: print("lll_from start",k_start,"it",it,"swaps",swaps,"time",round(time.time()-t0,2),flush=True)
    return it,swaps

