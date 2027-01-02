import sys, time, json, numpy as np
from concurrent.futures import ProcessPoolExecutor
from sim import *
LIGHT=dict(load=1380,cap=3.6e-9); MID=dict(load=600,cap=8e-9); SET=10.0  # the blue board at the top of the 9 to 10 V the guide allows
def faults():
    yield ()
    for ref,(kind,*_) in PARTS.items():
        for h in dict(R=['open','short'],C=['open','short'],SB=['open','short','reversed'],SI=['open','short','reversed'],U=['missing','runs away to 28 V','input short','output short'],
            Q=['missing','upside down','drain-source short','gate-source short','gate-drain short','gate lead open','drain lead open','source lead open'])[kind]: yield (ref,h)
FZ=dict(warm=True,start=.0006,stop=.1506,step=80e-6,vto=.68,uvlo=1.80,uv=20,co=24e-6,v33=3.4,k_sb=3,limit=25)  # everything stacked against letting go
LET_GO=['000','110','100','010','zzz','unplug','001']  # pins 5, 15 and 9 as they freeze; 001 is the program stopping the pulses itself
def go(job):
    f,cond=job
    try:
        if cond in LET_GO:
            c=Case('j',fault=f,freeze='' if cond=='unplug' else cond,unplug=cond=='unplug',send=False,vset=SET,**FZ,**LIGHT); r=run(c,('t','b','rx','tx','v33')); a=r['t']>=c.start; t,b=r['t'][a],r['b'][a]
            last=lambda v:(lambda o:float((t[o[-1]]-c.start)*1e3) if len(o) else 0.0)(np.flatnonzero(b>v))
            return f,cond,dict(rel=last(3.5),rest=last(1.5),end=float(b[-1]),bmax=float(r['b'].max()),rx=float(r['rx'].max()),over9=float((r['tx']-r['v33'])[a].max()))
        if cond in('car, idle','car, no USB'):
            c = Case('c', fault=f, car=True, send=False, pump=False, usb=cond=='car, idle',
                     start=.001, stop=.0115, step=4e-6, **MID)
            r = run(c, ('t','b','rx','v33'))
            m = (r['t'] > c.start+60e-6) & (r['t'] < c.start+180e-6)
            q = r['t'] > c.stop-3e-4
            # Bus timing can pass even with no signal at GPIO10. Never
            # assign a digital reception result to an unpowered ESP.
            result = dict(bus_ok=bool(timing(r, c)['ok']), high=float(np.median(r['b'][m])),
                          low=float(np.abs(r['b'][q]).max()), bmax=float(r['b'].max()),
                          rx=float(r['rx'].max()), receiver=None)
            if c.usb:
                result['receiver'] = []
                for up, down in PINS:
                    transitions = rx_edges(r, c, up, down)
                    result['receiver'].append(dict(up=up, down=down, edges=len(transitions),
                                                    matched=matches_frame(transitions, c.car_frame)))
            return f, cond, result
        if cond=='running, quiet':  # the ESP is fine and keeps pulsing, and is not sending anything
            c=Case('q',fault=f,warm=True,send=False,vset=SET,start=.003,stop=.030,step=20e-6,**MID); r=run(c,('t','b','rx','v33')); q=r['t']>c.stop-1e-3; return f,cond,dict(held=float(np.median(r['b'][q])),pin=float(np.median(r['rx'][q]/r['v33'][q])))
        c=Case('s',fault=f,warm=True,vset=SET,start=.003,stop=.0135,step=4e-6,**MID); r=run(c,('t','b','rx','v33')); t=timing(r,c); m=(r['t']>c.start+60e-6)&(r['t']<c.start+180e-6)
        return f,cond,dict(ok=bool(t['ok']),seen=hear(r,c),high=float(np.median(r['b'][m])),bmax=float(r['b'].max()),rx=float(r['rx'].max()))
    except Exception as e: return f,cond,dict(error=str(e)[-160:])
CONDS=LET_GO+['car, idle','car, no USB','running, quiet','sending']
if __name__=='__main__':
    t0=time.time(); k,n,w=map(int,sys.argv[1:4]); F=list(faults()); jobs=[(f,c) for c in CONDS for f in F][k::n]
    with ProcessPoolExecutor(w) as ex: res=list(ex.map(go,jobs,chunksize=2))
    json.dump([[list(f),c,d] for f,c,d in res],open(f'fm_{k}.json','w')); print(f"[break-every-part {k+1}/{n}] {len(res)} runs in {time.time()-t0:.0f} s, failed to simulate: {sum('error' in d for *_,d in res)}", [d['error'] for *_,d in res if 'error' in d][:2] or '')
