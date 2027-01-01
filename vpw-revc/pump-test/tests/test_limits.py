"""Compare the joint limits in limits_mv.h with the simulated circuit: 5 percent resistors, the chip's 30 to 80 k pulls, 3.2 to 3.4 V, good and bad joints."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, re, sys
HERE = Path(__file__).resolve().parent; sys.dont_write_bytecode = True; sys.path.insert(0, str(HERE.parents[1] / 'simulation'))
import sim
L = {k: int(v) for k, v in re.findall(r'#define (\w+) (\d+)', (HERE.parent / 'firmware/main/limits_mv.h').read_text())}
low = [n for n in sim.PARTS['R14'][2].values() if n in sim.PARTS['R11'][2].values()][0]
for name, touch in (('clear', 0), ('touching', 1)): sim.ALT[name] = {k: (a, b, {q: 'TX' if touch and n == low else n for q, n in p.items()}) for k, (a, b, p) in sim.PARTS.items() if k != 'R12'}
plain = sim.deck
def deck(c): # the pull resistor inside the chip, on the pin being measured
    what, pull, held = c.name.split('|')[1:4]; part = {'line': '', 'follow': f'Rpull TX 0 {pull}\nRpull2 RX 0 {pull}\n', 'ground': f'Rpull RX V33 {pull}\n', 'drop': f'Rpull RX 0 {pull}\n', 'r13': f'Rpull TX 0 {pull}\n'}[what] + (f'Rtouch B {held} 1\n' if held else '')
    return plain(c).replace('.options', part + '.options', 1)
sim.deck = deck
J = []
for state, alt, fault, held in (('good', 'clear', (), ''), ('line on VIN+', 'clear', (), 'BIN'), ('line on VOUT+', 'clear', ('R13', 'open'), 'V9'), ('touching', 'touching', (), ''), ('no R13', 'clear', ('R13', 'open'), ''), ('touching, no R13', 'touching', ('R13', 'open'), ''), ('R11 open', 'clear', ('R11', 'open'), ''), ('R14 open', 'clear', ('R14', 'open'), '')):
    for what in ('line', 'follow', 'r13', 'ground', 'drop'):
        for pull in ((45e3,) if what == 'line' else (30e3, 80e3)):
            for r, v in ((.95, 3.4), (1.05, 3.2)):
                J.append((state, what, sim.Case(name=f'x|{what}|{pull:g}|{held}', alt=alt, fault=fault, r=r, v33=v, load=1e7, cap=60e-12, pump=False, send=False, freeze='zzz' if what in ('r13', 'follow') else '', start=1e-4, stop=.03, step=2e-5)))
with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) - 2)) as ex: R = list(ex.map(sim.run, [j[2] for j in J]))
seen = {}
for (state, what, _), r in zip(J, R): seen.setdefault((what, state), []).append(float(r['tx' if what == 'r13' else 'rx'][-1]) * 1000)
for (what, state), v in seen.items():
    if what == 'follow': rest = sorted(seen['drop', state]); v[:] = [rest[0] - max(v), rest[-1] - min(v)]  # smallest and largest possible move
for state in {s for _, s in seen}: # the chip calls about 1.65 V the middle. Only an open listening side may look like an unplugged blue wire
    drop = seen.pop(('drop', state)); loose = min(seen['ground', state]) > 1650 > max(drop)
    assert loose == (state in ('R11 open', 'R14 open')) and not max(drop) > 1650 > min(drop), state
ok = {'follow': lambda v: v <= L['FOLLOW_MAX'], 'line': lambda v: v <= L['REST_MAX'], 'r13': lambda v: v >= L['R13_MIN'], 'ground': lambda v: L['GROUND_MIN'] <= v <= L['GROUND_MAX']}
for (what, state), v in sorted(seen.items()): print(f"{what:7s}{state:18s}{min(v):6.0f} to {max(v):6.0f} mV   {'pass' if all(map(ok[what], v)) else 'fail' if not any(map(ok[what], v)) else 'MIXED'}")
for what in ok: assert all(map(ok[what], seen[what, 'good'])), what
for what, state in (('follow', 'touching'), ('follow', 'touching, no R13'), ('line', 'line on VIN+'), ('line', 'line on VOUT+'), ('r13', 'no R13'), ('r13', 'touching, no R13'), ('ground', 'R11 open'), ('ground', 'R14 open')): assert not any(map(ok[what], seen[what, state])), (what, state)
print('Limits separate every good joint from every bad one.')
