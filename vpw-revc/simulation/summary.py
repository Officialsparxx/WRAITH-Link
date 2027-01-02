import glob, json
R=[(tuple(f),c,d) for p in sorted(glob.glob('fm_*.json')) for f,c,d in json.load(open(p))]; name=lambda f:' '.join(f) if f else 'nothing wrong'
D={(f,c):d for f,c,d in R}; F=list(dict.fromkeys(f for f,_,_ in R)); FZ=['000','110','100','010']; G=[f for f in F if f]; assert len(D)==len(R)
print(len(G),'single faults on',len({f[0] for f in G}),'parts,',len(R),'runs')
for label,cs in (('ESP frozen while sending',FZ),('ESP resets',['zzz']),('USB pulled out',['unplug']),('program stops the pulses',['001'])):
    w=sorted(((max(D[(f,c)]['rel'] for c in cs),max(D[(f,c)]['rest'] for c in cs),max(D[(f,c)]['end'] for c in cs),f) for f in F),key=lambda x:-x[0]); ok=[x for x in w if not x[3]][0]; lo=max(w,key=lambda x:x[1])
    print(f"{label:26} under 3.5 V: healthy {ok[0]:.1f} ms, slowest {w[0][0]:.1f} ms ({name(w[0][3])}), next {[(name(f),round(r,1)) for r,_,_,f in w[1:4]]} | under 1.5 V: healthy {ok[1]:.1f} ms, slowest {lo[1]:.1f} ms ({name(lo[3])}) | never frees: {[name(f) for r,r2,e,f in w if r2>149] or 'none'} | highest leftover {max(x[2] for x in w):.2f} V")
print('pin 9 above 3V3 when the ESP resets: healthy %+.2f V, worst fault %+.2f V (%s)'%(D[((),'zzz')]['over9'],*max((D[(f,'zzz')]['over9'],name(f)) for f in F)))
for c in ('car, idle','car, no USB'):
    print(f"other modules, adapter {c[5:]:7} bus timing failures: {[name(f) for f in F if not D[(f,c)]['bus_ok']] or 'none'} | weakened below 6 V: {[(name(f),round(D[(f,c)]['high'],2)) for f in F if D[(f,c)]['high']<6]} | healthy {D[((),c)]['high']:.2f} V")
# Readable traffic does not rule out electrical damage. Compare GPIO10 with
# VDD + 0.3 V only in the powered receive case, where VDD is nominally 3.3 V.
idle = 'car, idle'
receivers = {f: D[(f, idle)]['receiver'] for f in F}
print('Powered GPIO10, zero transitions at every modeled threshold:',
      [name(f) for f, traces in receivers.items() if not any(t['edges'] for t in traces)] or 'none')
print('Powered GPIO10, frame mismatch (matches/threshold pairs):',
      [(name(f), sum(t['matched'] for t in traces), len(traces))
       for f, traces in receivers.items() if not all(t['matched'] for t in traces)] or 'none')
print('Unpowered GPIO10 has no digital reception result.')
print(f"Passive GPIO10, nominal case {D[((), idle)]['rx']:.3f} V peak")
print("Passive GPIO10 peaks above 3.6 V (modeled):",
      [(name(f), round(D[(f, idle)]['rx'], 3)) for f in G if D[(f, idle)]['rx'] > 3.6] or 'none')
q='running, quiet'; held=[f for f in F if D[(f,q)]['held']>1.5]
print('line held while the ESP keeps running, so the program must notice:',[(name(f),round(D[(f,q)]['held'],1)) for f in held],'| pin 10 would not see it:',[name(f) for f in held if D[(f,q)]['pin']<.75] or 'none')
s='sending'; bad=[f for f in G if not D[(f,s)]['ok']]
print('sending with a fault:',len(G)-len(bad),'still work,',len(bad),'fail; failed but ESP would not notice:',[name(f) for f in bad if D[(f,s)]['seen']] or 'none')
print('good timing but ESP does not recognize the frame:',[name(f) for f in G if D[(f,s)]['ok'] and not D[(f,s)]['seen']])
hv=sorted(((max(D[(f,c)]['bmax'] for c in FZ+['zzz','unplug','001',s]),name(f)) for f in F),reverse=True); print('highest voltage we put on the line:',[(round(v,2),n) for v,n in hv[:5]])
print('highest on pin 10:',sorted(((round(max(D[(f,c)]['rx'] for c in FZ+['zzz','unplug','001',s]),2),name(f)) for f in F),reverse=True)[:4])
print('reversed parts, sending ok?',{name(f):D[(f,s)]['ok'] for f in G if f[1] in('reversed','upside down')})
