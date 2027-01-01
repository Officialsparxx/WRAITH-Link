import csv, time, numpy as np
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from sim import *
def go(j):
    n,c=j; r=run(c); e=(r['t']<c.start-1e-5); m=(r['t']>c.start+60e-6)&(r['t']<c.start+180e-6)
    return n,float(np.abs(r['b'][e]).max()),float(r['v33'][r['t']>3e-5].min()),float(r['t'][np.argmax(r['v9']>.95*c.vset)]*1e3),float(np.median(r['b'][m])),bool(timing(r,c).get('tx')),float(-r['ireg'][(r['t']>.012)&(r['t']<c.start)].mean()*1e3-c.v33/45*1e3),float(-r['ireg'][(r['t']>c.start)&(r['t']<c.start+.009)].mean()*1e3-c.v33/45*1e3)
if __name__=='__main__':
    t0=time.time(); K=dict(start=.016,stop=.0265,step=4e-6)
    J=[('typical car load',Case('a',load=600,cap=8e-9,**K)),('heaviest load, weak parts',Case('b',load=257,cap=20.2e-9,vto=1.55,k_sb=.3,v33=3.2,co=24e-6,**K)),('lightest load, strong parts',Case('c',load=1380,cap=3.6e-9,vto=.70,k_sb=3,v33=3.4,co=24e-6,**K)),('no 10 ohm start-up resistor',Case('d',over=(('R6',.02),),load=600,cap=8e-9,**K))]
    with ProcessPoolExecutor(4) as ex:
        for n,stray,v,t9,h,ok,idle,send in ex.map(go,J): print(f"{n:28} stray voltage on line before sending {stray:.3f} V | 3V3 dips to {v:.2f} V | board up after {t9:.1f} ms | line {h:.2f} V, timing ok {ok} | extra current idle {idle:.0f} mA, sending {send:.0f} mA")
    c=Counter({'R':'resistor','C':'104 capacitor','SB':'1N5817','SI':'1N4148','Q':'AO3400','U':'blue board'}[k] for k,_,_ in PARTS.values()); print(len(PARTS),'parts:',dict(c)); print('resistor values:',dict(Counter(f'{v:g}' for k,v,_ in PARTS.values() if k=='R')))
    # wiring list for the picture: the simulated table, plus the ESP, the J1 link, the desk load and the plug
    name={'V33':'3V3','PA':'PIN5','PB':'PIN15','N1':'A','N2':'B','VG':'PUMP','GP':'F','GQ':'K','TX':'SEND','B':'LINE','RX':'LISTEN','BIN':'VIN','V9':'OUT','RL':'LOW'}; rows=[('Part','Value','Pin','Node')]
    for ref,(k,v,p) in PARTS.items():
        for pin,net in p.items():
            net=name.get(net,net); net='T' if (ref,pin)==('D5','K') else net; pin={'IN':'VIN+','OUT':'VOUT+'}.get(pin,pin); rows.append((ref,f'{v:g}' if k in 'RC' else 'HW-045' if k=='U' else v,pin,net))
    rows+=[('U1','HW-045','VIN-','0'),('U1','HW-045','VOUT-','0'),('J1','link','1','T'),('J1','link','2','LINE'),('R12','1000','1','LINE'),('R12','1000','2','0')]+[('U2','ESP32-S3',p,n) for p,n in (('3V3a','3V3'),('3V3b','3V3'),('5','PIN5'),('15','PIN15'),('9','SEND'),('10','LISTEN'),('GND','0'))]
    csv.writer(open('wiring.csv','w',newline='')).writerows(rows); print(len(rows)-1,'connections written'); print('%.0f s'%(time.time()-t0))
