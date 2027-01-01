"""
Minimal QR decoder for tests (byte mode, error-correction level L, one Reed-Solomon block, versions 1-5).

Written independently of ``scripts/make_upi_qr.py`` so the embedded UPI matrix is proven to carry its URI: it reads both copies
of the format information, removes the mask, rebuilds the codewords and verifies the Reed-Solomon check before returning the text.
"""
def gf_tables():
    exp=[0]*512; log=[0]*256; x=1
    for i in range(255):
        exp[i]=x; log[x]=i; x<<=1
        if x&0x100: x^=0x11d
    for i in range(255,512): exp[i]=exp[i-255]
    return exp,log
EXP,LOG=gf_tables()
def gmul(a,b): return 0 if a==0 or b==0 else EXP[LOG[a]+LOG[b]]
def rs_gen(n):
    g=[1]
    for i in range(n):
        ng=[0]*(len(g)+1)
        for j,c in enumerate(g):
            ng[j]^=c; ng[j+1]^=gmul(c,EXP[i])
        g=ng
    return g
def rs_ec(data,n):
    g=rs_gen(n); rem=list(data)+[0]*n
    for i in range(len(data)):
        c=rem[i]
        if c:
            for j in range(1,len(g)): rem[i+j]^=gmul(g[j],c)
    return rem[len(data):]
# (total codewords, ec per block, blocks) for EC level L
TABLE_L={1:(26,7,1),2:(44,10,1),3:(70,15,1),4:(100,20,1),5:(134,26,1)}
ALIGN={2:[6,18],3:[6,22],4:[6,26],5:[6,30]}
def func_mask(n,version):
    m=[[False]*n for _ in range(n)]
    def rect(r0,c0,h,w):
        for r in range(r0,r0+h):
            for c in range(c0,c0+w):
                if 0<=r<n and 0<=c<n: m[r][c]=True
    rect(0,0,9,9); rect(0,n-8,9,8); rect(n-8,0,8,9)
    for i in range(n): m[6][i]=True; m[i][6]=True
    if version>=2:
        pos=ALIGN[version]
        for r in pos:
            for c in pos:
                if (r<=8 and c<=8) or (r<=8 and c>=n-9) or (r>=n-9 and c<=8): continue
                rect(r-2,c-2,5,5)
    return m
MASKS=[lambda r,c:(r+c)%2==0,lambda r,c:r%2==0,lambda r,c:c%3==0,lambda r,c:(r+c)%3==0,
 lambda r,c:(r//2+c//3)%2==0,lambda r,c:(r*c)%2+(r*c)%3==0,lambda r,c:((r*c)%2+(r*c)%3)%2==0,lambda r,c:((r+c)%2+(r*c)%3)%2==0]
def bch_format(bits):
    g=0x537; v=bits<<10
    for i in range(14,9,-1):
        if v&(1<<i): v^=g<<(i-10)
    return ((bits<<10)|v)^0x5412
def decode(grid):
    n=len(grid); version=(n-17)//4
    # read format info (copy 1)
    def bit(r,c): return 1 if grid[r][c] else 0
    f1=[(i,8) for i in range(6)]+[(7,8),(8,8),(8,7)]+[(8,14-i) for i in range(9,15)]
    v1=0
    for i,(r,c) in enumerate(f1): v1|=bit(r,c)<<i
    f2=[(8,n-1-i) for i in range(8)]+[(n-15+i,8) for i in range(8,15)]
    v2=0
    for i,(r,c) in enumerate(f2): v2|=bit(r,c)<<i
    found=None
    for ec in range(4):
        for mk in range(8):
            code=bch_format((ec<<3)|mk)
            if code in (v1,v2): found=(ec,mk)
    assert found, f"format info invalid {v1:015b} {v2:015b}"
    ec,mk=found
    assert ec==1, f"EC level bits {ec} (1 = L)"
    fm=func_mask(n,version)
    bits=[]; up=True; c=n-1
    while c>0:
        if c==6: c-=1
        rows=range(n-1,-1,-1) if up else range(n)
        for r in rows:
            for cc in (c,c-1):
                if not fm[r][cc]:
                    b=bit(r,cc)^(1 if MASKS[mk](r,cc) else 0); bits.append(b)
        up=not up; c-=2
    total,ecn,blocks=TABLE_L[version]
    cw=[int("".join(map(str,bits[i*8:i*8+8])),2) for i in range(total)]
    data=cw[:total-ecn]; check=cw[total-ecn:]
    assert rs_ec(data,ecn)==check, "Reed-Solomon check failed"
    s="".join(f"{b:08b}" for b in data)
    mode=s[:4]; assert mode=="0100", f"mode {mode}"
    cnt_bits=8 if version<10 else 16
    ln=int(s[4:4+cnt_bits],2); p=4+cnt_bits
    payload=bytes(int(s[p+8*i:p+8*i+8],2) for i in range(ln))
    return version,mk,payload.decode()
