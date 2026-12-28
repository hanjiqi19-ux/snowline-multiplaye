"""Snowline 43: the same centre, margins, ramps, course lengths and slalom gates as the player's copy."""
from math import sin,cos
from functools import lru_cache
LENGTH={2:460,3:610,4:760,5:900,6:1080,7:1150,8:792,9:936}
PAR={2:46,3:54,4:64,5:76,6:84,7:60,8:49,9:64}
LIPS={2:(),3:(),4:(166,371,586),5:(424,),6:(294,734),7:(360,770),8:(450,),9:(206,)}
def smooth(a,b,x):
    t=max(0,min(1,(x-a)/(b-a)))
    return t*t*(3-2*t)
def section(x,a,b,fade=10):
    return smooth(a-fade,a,x)*(1-smooth(b,b+fade,x))
def base_line(k,s):
    if k==2:return 11*sin(s/46)-4*sin(s/23)
    if k==3:return 11*sin(s/32)-5*sin(s/18)
    if k==4:return 10*sin(s/77)-3*sin(s/40)
    if k==5:return 10*sin(s/29)+4*sin(s/14.7)
    if k==6:return 9*sin(s/40)-3.5*sin(s/22)+3*sin(s/13)
    return 18*sin(s/138)-11*sin(s/57)+6*sin(s/310)
def center(k,s):
    if k==8:return 7.1*sin((s-548)/35)*smooth(543,598,s)*(1-smooth(739,840,s))
    if k==9:return 6.3*sin((s-684)/34)*smooth(680,736,s)*(1-smooth(906,1018,s))
    c=base_line(k,s)
    if k!=7:
        for j in LIPS[k]:
            c+=(base_line(k,j)-c)*section(s-j,-26,43,47)
    return c
def width(k,s):
    if k==8:return 8.7-3.2*section(s,118,352,22)+4.5*section(s,494,566,15)
    if k==9:return 11.5+32*section(s,207,549,1)+8.8*section(s,553,715,14)
    if k==7:return 18+3*sin(s/190)-(2 if 530<s<760 else 0)+(4 if 820<s<980 else 0)
    a={2:15,3:12,4:17,5:10,6:6.7}[k]
    if k==6:a+=1.6*sin(s/24)-1.5*section(s,88,192,24)-.86*section(s,498,580,19)+4*smooth(961,1045,s)
    elif k==5:a+=2.3*cos(s/37)-1.8*section(s,320,372)
    else:a+=1.65*sin(s/37)
    for j in LIPS[k]:
        a+=((10.5 if k==6 else 17)-a)*section(s,j-23,j+38,38)
    return a
@lru_cache(maxsize=8)
def gates(k):
    if k==7:return [(d,center(k,d)+(1 if i%2 else -1)*6,3.3) for i,d in enumerate(range(55,1020,42)) if all(abs(d-j)>=42 for j in LIPS[k])]
    if k in (4,8,9):return []
    step,gap,amplitude={2:(50,3.25,4),3:(46,3.15,4.9),5:(42,2.85,4.5),6:(48,2.48,3.7)}[k]
    rows=[]
    for d in range(48 if k==6 else 51,LENGTH[k]-33,step):
        if any(abs(j-d)<53 for j in LIPS[k]):continue
        sign=1 if len(rows)%2 else -1
        rows.append((d,center(k,d)+sign*min(amplitude,width(k,d)-gap-.62),gap))
    return rows
def bottles(k,seed):
    def pick(n):
        nonlocal seed
        seed=(1664525*seed+1013904223)&0xffffffff
        return (seed*n)>>32
    # First two integer draws per flask match makeRoute43, in the same order.
    anchors={2:(178,),3:(121,441),4:(130,324,550),5:(155,365,761),
             6:(167,359,657),7:(163,492,679,937),8:(124,598),9:(114,728)}
    rows=[]
    for mid in anchors[k]:
        s=mid+pick(9)-4
        dx=(pick(9)-4)*.25
        if 16<s<LENGTH[k]-16 and abs(dx)+1.61<=width(k,s):
            rows.append((s,dx))
    return rows
