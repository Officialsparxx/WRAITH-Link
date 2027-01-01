"""Worst-case part values, with the two halves of the listening divider allowed to drift apart.
A case passes only if the whole frame can be read back from the voltage on ESP pin 10."""
import itertools, time
from concurrent.futures import ProcessPoolExecutor
from sim import *
W=dict(warm=True,start=.003,stop=.0135,step=4e-6); V=('t','b','rx','v33','gq','h')
DIV=dict(even=(1,1),low=(1.05,.95),high=(.95,1.05))
def go(j):
    k,c=j; r=run(c,V); m=(r['t']>c.start+60e-6)&(r['t']<c.start+180e-6); q=r['t']>c.start-1e-3
    return dict(k=k,line=float(np.median(r['b'][m])),peak=float(r['b'].max()),time=bool(timing(r,c).get('ok' if k.startswith('listen') else 'tx')),hear=sum(hear(r,c,*p) for p in PINS),
        gate=float(np.abs(r['gq']-r['h']).max()),margin=float(np.median((r['rx']-.75*r['v33'])[m])),over=float((r['rx']-r['v33'])[q].max()))
if __name__=='__main__':
    t0=time.time(); P=[dict(vto=1.55,k_sb=.3,v33=3.2),dict(vto=1.55,k_sb=.3,v33=3.4),dict(),dict(vto=.70,k_sb=3,v33=3.2),dict(vto=.70,k_sb=3,v33=3.4)]; Z=[(257,20.2e-9),(600,8e-9),(1380,3.6e-9)]
    J=[('corner',Case('x',load=l,cap=k,vset=v,r=r,c=c,over=divider(*d,r),**p,**W)) for p,(l,k),v,(r,c),d in itertools.product(P,Z,[9.,10.],[(.95,1.2),(1.05,.7)],DIV.values())]
    J+=[('screw',Case('v',load=l,cap=k,vset=v,**W)) for (l,k) in Z for v in (9.,10.,12.,16.,22.,27.9)]
    J+=[('listen '+n,Case('c',car=True,send=False,pump=False,usb=True,direct=True,car_hi=h*(1+5/l),car_lo=o,load=l,cap=k,over=divider(*d),start=.001,stop=.0115,step=4e-6)) for n,d in DIV.items() for (l,k) in Z for h in (6.25,8.0) for o in (0.,1.5)]
    J+=[('R12 left on',Case('f',load=1/(1/l+1/1000),cap=k,**W)) for (l,k) in Z]
    with ProcessPoolExecutor(7) as ex: R=list(ex.map(go,J,chunksize=3))
    for k,n in (('corner','sending, worst-case parts'),('screw','sending, voltage screw anywhere from 9 to 28 V'),('listen','listening at the edges of the standard, 3.3 V supply'),('R12 left on','sending with R12 forgotten in the car')):
        x=[r for r in R if r['k'].startswith(k)]; print(f"[range] {n}: {len(x)} runs, line {min(r['line'] for r in x):.2f} to {max(r['line'] for r in x):.2f} V, timing ok {sum(r['time'] for r in x)}/{len(x)}, frame read back at pin 10 {sum(r['hear'] for r in x)}/{len(PINS)*len(x)}, smallest margin above a sure high {min(r['margin'] for r in x)*1000:.0f} mV, pin 10 at most {max(r['over'] for r in x):+.2f} V from 3V3, Vgs max {max(r['gate'] for r in x):.1f}")
    print(f'        {time.time()-t0:.0f} s')
