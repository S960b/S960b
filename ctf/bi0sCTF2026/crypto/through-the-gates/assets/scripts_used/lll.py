from fractions import Fraction

def lll_int(B, delta_num=99, delta_den=100):
    b = [list(map(int, row)) for row in B]
    n = len(b)
    d = [0]*(n+1)
    d[0] = 1
    lam = [[0]*(n+1) for _ in range(n+1)]
    def dot(u, v):
        return sum(x*y for x, y in zip(u, v))
    # GSO bookkeeping
    for i in range(1, n+1):
        for j in range(1, i+1):
            u = dot(b[i-1], b[j-1])
            for k in range(1, j):
                u = (d[k]*u - lam[i][k]*lam[j][k]) // d[k-1]
            if j < i:
                lam[i][j] = u
            else:
                d[i] = u
    k = 2
    while k <= n:
        # size reduce b_k against b_{k-1}..b_1
        for j in range(k-1, 0, -1):
            if 2*abs(lam[k][j]) > d[j]:
                q = (2*lam[k][j] + d[j]) // (2*d[j])
                b[k-1] = [x - q*y for x, y in zip(b[k-1], b[j-1])]
                lam[k][j] -= q*d[j]
                for i in range(1, j):
                    lam[k][i] -= q*lam[j][i]
        # Lovasz condition
        if delta_den*d[k]*(d[k-1]) >= 0 and (delta_num*(d[k-1]**2) <= (d[k]**2)*delta_den if d[k] else True):
            pass
        lhs = d[k]*d[k]*d[k-1]
        rhs = (delta_num*d[k-1]*d[k-1] - lam[k][k-1]*lam[k][k-1]*d[k-1])*d[k] if False else None
        # standard: if d[k]*d[k-2]... use Cohen formulation:
        # Lovasz: d[k]*d[k-2] >= (delta - lam^2/d[k-1]^2) ... use integer form
        # Cohen: B_k condition: d_k * d_{k-2} ... simpler: compare via fractions
        lamk = lam[k][k-1]
        # ||b_k*||^2 = d[k]/d[k-1]; ||b_{k-1}*||^2 = d[k-1]/d[k-2]
        cond = Fraction(d[k], d[k-1]) >= (Fraction(delta_num, delta_den) - Fraction(lamk*lamk, d[k-1]*d[k-1])) * Fraction(d[k-1], d[k-2])
        if cond:
            k += 1
        else:
            # swap b_{k-1}, b_k
            b[k-2], b[k-1] = b[k-1], b[k-2]
            # update lam and d
            lm = lam[k][k-1]
            Bv = d[k-2]
            dd = d[k] + lm*lm*d[k-2]//1
            # exact: new d[k-1]
            newdk1 = (d[k-2]*d[k] + lm*lm) 
            # follow Cohen 2.6.3 swap formulas with integers (d values scaled properly)
            # Cohen uses: d'_{k-1} = d_k*d_{k-2} + lam^2 ... careful; use direct recompute of GSO (safe)
            # recompute all GSO exactly
            d = [0]*(n+1); d[0] = 1
            lam = [[0]*(n+1) for _ in range(n+1)]
            for i in range(1, n+1):
                for j in range(1, i+1):
                    u = dot(b[i-1], b[j-1])
                    for kk in range(1, j):
                        u = (d[kk]*u - lam[i][kk]*lam[j][kk]) // d[kk-1]
                    if j < i:
                        lam[i][j] = u
                    else:
                        d[i] = u
            k = max(k-1, 2)
    return b

if __name__ == "__main__":
    # sanity check vs sympy on small lattice
    from sympy import Matrix
    B = [[1,0,0,12345],[0,1,0,54321],[0,0,1,99999],[0,0,0,100003]]
    print("sympy", [list(map(int,r)) for r in Matrix(B).lll().tolist()])
    print("mine ", lll_int(B))
