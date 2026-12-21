import sys, math, time
from gmpy2 import mpz, mpq

def gram_schmidt_init(B):
    n=len(B)
    G=[[0]*n for _ in range(n)]
    for i in range(n):
        bi=B[i]
        for j in range(i+1):
            s=sum(bi[t]*B[j][t] for t in range(len(bi)))
            G[i][j]=s; G[j][i]=s
    d=[0]*(n+1); d[0]=mpz(1)
    lam=[None]*n
    for i in range(n):
        lam_i=[mpz(0)]*i
        # S_j = <b_i,b_j*>
        S=[None]*i
        for j in range(i):
            num=mpq(G[i][j])
            for l in range(j):
                # lam[j][l]*lam[i][l]/(d[l+1]*d[l])
                num -= mpq(lam[j][l]*lam_i[l], d[l+1]*d[l])
            S[j]=num
            val=num*d[j]
            if val.denominator != 1:
                print("NONINT lam",i,j,val)
                raise SystemExit
            lam_i[j]=mpz(val.numerator)
        gi=mpq(G[i][i])
        for l in range(i):
            gi -= mpq(lam_i[l]*lam_i[l], d[l+1]*d[l])
        val=d[i]*gi
        if val.denominator != 1:
            print("NONINT d",i,val)
            raise SystemExit
        d[i+1]=mpz(val.numerator)
        lam[i]=lam_i
    return d, lam

def lll_int(B, delta_num=3, delta_den=4, verbose=False, max_iter=2000000):
    n=len(B)
    B=[list(map(int,row)) for row in B]
    t0=time.time()
    d,lam=gram_schmidt_init(B)
    if verbose: print("init done",round(time.time()-t0,2),flush=True)
    k=1; it=0; swaps=0
    while k<n:
        it+=1
        if it>max_iter: print("MAXIT"); break
        # full size reduction of row k against j=k-1..0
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
                        lamk[l] -= r*lamj[l]
                    lamk[j] -= r*den
        L=lam[k][k-1]
        # d[k+1]*d[k-1]*delta_den >= delta_num*d[k]^2 - delta_den*L^2
        if delta_den*d[k+1]*d[k-1] >= delta_num*d[k]*d[k] - delta_den*L*L:
            k+=1
        else:
            D=d[k-1]; E=d[k]; F=d[k+1]
            num = D*F + L*L
            if num % E != 0:
                print("NONINT Enew", k, num, E); raise SystemExit
            Enew=num//E
            # update rows i>k
            for i in range(k+1,n):
                X=lam[i][k]; Y=lam[i][k-1]
                numX = F*Y - L*X
                if numX % E != 0:
                    print("NONINT newX",k,i,numX,E); raise SystemExit
                newX=numX//E
                numY = L*newX + Enew*X
                if numY % F != 0:
                    print("NONINT newY",k,i,numY,F); raise SystemExit
                newY=numY//F
                lam[i][k]=newX; lam[i][k-1]=newY
            # swap basis rows
            B[k],B[k-1]=B[k-1],B[k]
            old_row_k=lam[k]; old_row_km1=lam[k-1]
            lam[k]=old_row_km1+[L]
            lam[k-1]=old_row_k[:k-1]
            d[k]=Enew
            swaps+=1
            k=max(k-1,1)
    if verbose: print("LLL done it",it,"swaps",swaps,"time",round(time.time()-t0,2),flush=True)
    return B,d,lam

