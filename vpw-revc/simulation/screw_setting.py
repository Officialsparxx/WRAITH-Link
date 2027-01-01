"""Blue board screw set too high, everything wired, pump running, not sending. Is Q2 inside its limits: 30 V across it, 12 V gate to source?
With link J1 apart nothing holds Q2's source near ground, so its own leakage can lift it to VOUT+. Leaving D5 out is the same circuit.
The model leaks 0.6 uA at 28 V. The AO3400 datasheet allows 1 uA at 30 V, and most parts leak far less."""
from concurrent.futures import ThreadPoolExecutor
import sim
jobs = [sim.Case(name=f'{j}, screw at {v} V', vset=v, fault=('D5', 'open') if j == 'J1 apart' else (), send=False, start=.02, stop=.12, step=2e-5, pump_hz=20e3, limit=50) for j, v in (('J1 apart', 9.5), ('J1 apart', 10), ('J1 apart', 14), ('J1 apart', 27.9), ('J1 joined', 27.9))]
with ThreadPoolExecutor(5) as ex:
    for c, r in zip(jobs, ex.map(sim.run, jobs)):
        out, src, gate = (float(r[k].max()) if k == 'v9' else float(r[k][-1]) for k in ('v9', 'h', 'gq')); gs = gate - src
        print(f'{c.name:28s} VOUT+ up to {out:5.2f} V   Q2 gate to source {gs:6.2f} V   {"over the 12 V limit" if abs(gs) > 12 else "ok"}')
