"""WRAITH-Link Rev C model: one boost board, powered from the ESP's 3V3 pin. Uses ngspice, no hardware."""
import os, shutil, subprocess, tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
import numpy as np
NG = os.environ.get('NGSPICE') or shutil.which('ngspice_con') or shutil.which('ngspice')
FRAME = bytes.fromhex('48 6b 10 41 0c 1a f8 b2')

# ref: (kind, value, {pin: net}).  This table is the circuit.
def _r(v, a, b): return ('R', float(v), {'1': a, '2': b})
def _c(a, b): return ('C', 100e-9, {'1': a, '2': b})
def _sb(a, k): return ('SB', '1N5817', dict(A=a, K=k))
def _q(g, d, s): return ('Q', 'AO3400', dict(G=g, D=d, S=s))
PARTS = {
    # pump: two ESP pins pulse in turn, three diodes stack the pulses up to about 9 V
    'R1': _r(68, 'PA', 'P1'), 'C1': _c('P1', 'N1'), 'D1': _sb('V33', 'N1'),
    'R2': _r(68, 'PB', 'P2'), 'C2': _c('P2', 'N2'), 'D2': _sb('N1', 'N2'), 'D3': _sb('N2', 'VG'), 'C3': _c('VG', '0'),
    # power switch: R3 and R4 make sure the 3 V left over when the pulses stop cannot hold Q1 on
    'R3': _r(47e3, 'VG', 'GP'), 'R4': _r(100e3, 'GP', '0'), 'R6': _r(10, 'V33', 'NF'), 'Q1': _q('GP', 'NF', 'BIN'), 'U1': ('U', 9.5, {'IN': 'BIN', 'OUT': 'V9'}),
    # output. R5 drains the pump and holds Q3 on whenever the ESP pin is not driving it
    # R13 keeps the pump's 9 V from lifting that pin above 3.6 V while the ESP resets
    'R5': _r(100e3, 'VG', 'TX'), 'R13': _r(2.2e3, 'TX', 'V33'), 'R7': _r(68, 'V9', 'NP'), 'Q2': _q('GQ', 'NP', 'H'), 'D4': _sb('VG', 'VF'), 'R8': _r(22e3, 'VF', 'GQ'),
    'Q3': _q('TX', 'GQ', '0'), 'D5': ('SI', '1N4148', dict(A='H', K='B')),
    # R14 raises the divider ratio. At 6.25 V, opposed 5% tolerances leave
    # only 3.9 mV of ideal high-level margin at 3.3 V, before any other loss.
    'R9': _r(10e3, 'B', 'M'), 'R10': _r(4.7e3, 'M', 'RX'), 'R14': _r(680, 'RX', 'RL'), 'R11': _r(10e3, 'RL', '0'),
}
ALT = {}
def widths(frame):
    t = [200]
    for byte in frame:
        for bit in range(7, -1, -1): t.append(64 if (len(t) % 2 == 0) == bool(byte >> bit & 1) else 128)
    return t

@dataclass(frozen=True)
class Case:
    name: str
    load: float = 1000; cap: float = 0.5e-9          # what is on the data line
    vto: float = 1.10; k_sb: float = 1.0; r: float = 1.0; c: float = 1.0; v33: float = 3.3; ron: float = 30; vset: float = 9.5
    pump_hz: float = 50e3
    fault: tuple = ()                                # (ref, kind)
    send: bool = True                                # adapter sends FRAME at 20 ms
    car: bool = False                                # external fixture sends car_frame at start
    freeze: str = ''                                 # at 20 ms pins stop dead: PA PB TX as 0/1/z, e.g. '000'
    usb: bool = True                                 # False: adapter never powered
    unplug: bool = False                             # USB pulled at the start time
    pump: bool = True
    stop: float = 0.034; step: float = 1e-6
    start: float = 0.020
    warm: bool = False                               # begin with the capacitors already charged, as if running
    limit: float = 12; leak: float = 250e3; car_r: float = 30; car_hi: float = 7.6; car_lo: float = 0.0
    uvlo: float = 1.93; co: float = 12e-6; direct: bool = False
    uv: float = 8                                    # how sharply the boost chip cuts out near 1.93 V
    alt: str = ''                                    # name of an alternative parts table
    over: tuple = ()                                 # ((ref, value), ...) to try other part values
    # Optional extra node for the external DATA lead. 0 keeps the original
    # single node. inf removes the lead, leaving the local echo path intact.
    lead_ohms: float = 0
    car_frame: bytes = FRAME

def divider(up, low, r=1.0): return (('R9', 10e3 * up / r), ('R10', 4.7e3 * up / r), ('R14', 680 * low / r), ('R11', 10e3 * low / r))
def rx_edges(r, c, up=.75, dn=.25):
    """Modeled GPIO10 transitions in microseconds, with thresholds relative to the live supply."""
    m = r['t'] > c.start - 1e-4
    if not c.usb or c.unplug or np.any(r['v33'][m] <= 0):
        raise ValueError('A digital receiver needs a powered ESP.')
    return edges(r['t'][m] * 1e6, r['rx'][m] / r['v33'][m], up, dn)

def matches_frame(transitions, frame):
    """Check the pulse widths and every bit against one known, nonempty frame."""
    w = np.diff(transitions)
    if not frame or len(w) != 1 + 8 * len(frame) or not 163 < w[0] <= 239 or w[1:].min() <= 34 or w[1:].max() > 163: return False
    active = np.arange(len(w) - 1) % 2 == 1  # the first bit after the start pulse is a gap; a short pulse or a long gap is a 1
    return np.packbits((w[1:] <= 96) == active).tobytes() == frame

def hear(r, c, up=.75, dn=.25):
    """Check reception at the ESP pin independently of timing on the bus."""
    return matches_frame(rx_edges(r, c, up, dn), c.car_frame if c.car else FRAME)
PINS = ((.75, .25), (.75, .74), (.5, .49), (.26, .25))  # the chip only promises to switch somewhere between a quarter and three quarters
def seq(t0, frame, hi, lo, edge=0.05e-6):
    pts, level, t = [(0, lo)], lo, t0
    for w in widths(frame) + [0]:
        new = hi if level == lo else lo
        pts += [(t, level), (t + edge, new)]; level = new; t += w * 1e-6
    return 'PWL(' + '\n+ '.join(f'{a:.8g} {b:g}' for a, b in pts) + ')'

def deck(c):
    f = dict([c.fault]) if c.fault else {}; over = dict(c.over); w = c.warm
    L = ['WRAITH-Link Rev C', '.model NCH NMOS(level=1 VTO=%g KP=22 RD=0.015 RS=0.010 LAMBDA=0.001)' % c.vto,
         '.model BD D(Is=20p n=1.1 Rs=0.06 Cjo=1p)', '.model SB D(Is=%g n=1.1 Rs=0.09 Cjo=200p Vj=0.4 M=0.4 BV=20 Ibv=1m)' % (1.5e-6 * c.k_sb),
         '.model SI D(Is=2.52n N=1.752 Rs=0.568 Cjo=4p Vj=0.75 M=0.4 Tt=4n BV=100 Ibv=5u)', '.model ESD D(Is=10f n=1.05 Rs=8 Cjo=2p)',
         '.model PIN SW(Ron=%g Roff=1e9 Vt=0.5 Vh=0.1)' % c.ron, '.model FAST SW(Ron=0.15 Roff=1e8 Vt=0.5 Vh=0.05)',
         '.subckt NFET G D S', 'RG G Gi 3', 'M1 D Gi S S NCH W=1u L=1u', 'Cgs Gi S 580p', 'Cgd Gi D 50p', 'Cds D S 25p', 'Dbody S D BD', 'Rl D S 50meg', '.ends']
    # ESP board: 3.3 V regulator, its load, and four pins with their internal protection diodes
    L += ['Vreg REG 0 %g' % c.v33, f'Von USB 0 PWL(0 {int(c.usb)} {c.start:g} {int(c.usb)} {c.start + 1e-6:g} {int(c.usb and not c.unplug)})', 'Sreg REG V33 USB 0 FAST', 'Rboard V33 0 %g' % (45 if c.usb else 2000), 'Cboard V33 0 30u IC=%g' % (c.v33 if c.usb else 0)]
    if c.fault == ('ESP', 'pin off'): pass
    if c.unplug: c = replace(c, freeze='zzz')
    hi, T, frz = c.v33, 1 / c.pump_hz, c.start
    t_on = (1e-6 if w else 1e-3) if (c.usb and c.pump) else 1
    n_end = frz if c.freeze else c.stop
    for pin, phase in (('PA', 0), ('PB', 1)):
        lv = c.freeze['AB'.index(pin[1])] if c.freeze else '0'
        # pulses until the freeze, then a constant level or a disconnected pin
        if c.freeze and w:  # list the pulses one by one so nothing keeps ticking after the freeze
            t0, pts = t_on + phase * T / 2, ['0 0']
            while t0 + T / 2 + 2e-7 < n_end: pts += [f'{t0:.9g} 0', f'{t0 + 1e-7:.9g} 1', f'{t0 + T/2:.9g} 1', f'{t0 + T/2 + 1e-7:.9g} 0']; t0 += T
            wave = 'PWL(' + '\n+ '.join(pts) + ')'
        else: wave = f'PULSE(0 1 {t_on + phase * T / 2:.8g} 100n 100n {T/2 - 100e-9:.8g} {T:.8g})'
        L += [f'V{pin}p {pin}p 0 {wave}',
              f'V{pin}r {pin}r 0 PWL(0 1 {n_end:.8g} 1 {n_end + 1e-7:.8g} 0)', f'V{pin}l {pin}l 0 {hi if lv == "1" else 0}',
              f'B{pin} {pin}s 0 V = V({pin}r)>0.5 ? {hi}*V({pin}p) : V({pin}l)',
              f'V{pin}c {pin}c 0 PWL(0 {int(c.usb)} {n_end:.8g} {int(c.usb)} {n_end + 1e-7:.8g} {int(c.usb and lv != "z")})']
    tx = seq(c.start, FRAME, 0, hi) if c.send and not c.freeze else (f'PWL(0 {hi} {frz:.8g} {hi} {frz + 1e-7:.8g} {hi if c.freeze[2] == "1" else 0})' if c.freeze else f'{hi}')
    L += [f'VTXs TXs 0 {tx}', f'VTXc TXc 0 PWL(0 {int(c.usb)} {frz:.8g} {int(c.usb)} {frz + 1e-7:.8g} {int(c.usb and not (c.freeze and c.freeze[2] == "z"))})']
    for pin in ('PA', 'PB', 'TX'): L += [f'S{pin} {pin}s {pin} {pin}c 0 PIN', f'De{pin}u {pin} V33 ESD', f'De{pin}d 0 {pin} ESD', f'Cp{pin} {pin} 0 10p', f'Rp{pin} {pin} 0 100meg']
    L += ['DeRXu RX V33 ESD', 'DeRXd 0 RX ESD', 'CpRX RX 0 15p']
    # B is the board's D5/R9 junction. The external source and network load
    # live on the other side of the lead. Both ends still share a reference.
    if not c.lead_ohms >= 0:
        raise ValueError('Invalid DATA lead resistance.')
    bus = 'dlc' if c.lead_ohms else 'B'
    if c.lead_ohms and np.isfinite(c.lead_ohms):
        L.append(f'Rlead B dlc {c.lead_ohms:g}')
    L += [f'Rline {bus} 0 {c.load:g}', f'Cline {bus} 0 {c.cap:g}']
    if c.car and c.direct: L += [f'Vcar K0 0 {seq(c.start, c.car_frame, c.car_hi, c.car_lo, 6e-6)}', f'Rcar K0 {bus} 5']
    elif c.car: L += [f'Vcar K0 0 {seq(c.start, c.car_frame, c.car_hi, c.car_lo, 6e-6)}', f'Rcar K0 K1 {c.car_r:g}', f'Dcar K1 {bus} SI'] + ([f'Voff LO 0 {c.car_lo:g}', f'Roff LO {bus} 15'] if c.car_lo else [])
    for ref, (kind, val, pins) in ALT.get(c.alt, PARTS).items():
        how = f.get(ref); n = list(pins.values()); val = over.get(ref, val)
        if kind == 'R':
            v = val * c.r; v = 1e12 if how == 'open' else 0.02 if how == 'short' else v; L.append(f'{ref} {n[0]} {n[1]} {v:g}')
        elif kind == 'C':
            ic = f' IC={dict(C1=-3.1, C2=-5.9, C3=8.7)[ref]}' if w else ''
            if how != 'open': L.append(f'{ref} {n[0]} {n[1]} {val * c.c:g}{ic}' if how != 'short' else f'R{ref} {n[0]} {n[1]} 0.02')
        elif kind in ('SB', 'SI'):
            if how == 'short': L.append(f'R{ref} {n[0]} {n[1]} 0.02')
            elif how == 'reversed': L.append(f'{ref} {n[1]} {n[0]} {kind}')
            elif how != 'open': L.append(f'{ref} {n[0]} {n[1]} {kind}')
            if kind == 'SB' and how not in ('open', 'short'): L.append(f'Rk{ref} {n[0]} {n[1]} {c.leak:g}')  # real 1N5817s leak, about 40 uA at 10 V
        elif kind == 'Q':
            g, d, s = pins['G'], pins['D'], pins['S']
            if how == 'missing': continue
            if how == 'upside down': g, s = s, g
            if how in ('gate lead open', 'drain lead open', 'source lead open'):
                x = how.split()[0]; g, d, s = [ref + 'o' if x == k else v for k, v in (('gate', g), ('drain', d), ('source', s))]; L.append(f'Ro{ref} {ref}o 0 1e10')
            L.append(f'X{ref} {g} {d} {s} NFET')
            for a, b, nm in (('D', 'S', 'drain-source short'), ('G', 'S', 'gate-source short'), ('G', 'D', 'gate-drain short')):
                if how == nm: L.append(f'Rf{ref} {pins[a]} {pins[b]} 0.02')
        elif kind == 'U':
            i, o = pins['IN'], pins['OUT']
            if how == 'missing': continue
            vs = 27.9 if how == 'runs away to 28 V' else c.vset
            L += [f'Cin {i} 0 15u IC={3.2 if w else 0}', f'Co {o} 0 {c.co:g} IC={vs if w else 0}', f'Rfb {o} 0 {34e3}', f'Lp {i} LX 22u', 'Rl2 LX LY 0.1', f'Dss LY {o} SB', f'Dss2 LY {o} SB',
                  # averaged boost: on above 1.98 V in, limited input current, 80 percent efficient
                  f'Ben EN 0 V = 0.5*(1+tanh({c.uv:g}*(V({i})-{c.uvlo:g})))', 'Rss EN SS 1k', f'Css SS 0 1u IC={int(w)}',
                  f'Bliv LIV 0 V = V(SS)*0.5*(1+tanh(8*(V({i})-{c.uvlo - .33:g})))', f'Bout 0 {o} I = V(LIV)*min(uramp(0.4*({vs}-V({o}))), 0.35*max(V({i}),0)/(max(V({o}),0)+0.5))',
                  f'Binn {i} 0 I = V(LIV)*min(uramp(0.4*({vs}-V({o}))), 0.35*max(V({i}),0)/(max(V({o}),0)+0.5))*(max(V({o}),0)+0.3)/(0.8*max(V({i}),1))']
            if how == 'input short': L.append(f'Rfu {i} 0 0.05')
            if how == 'output short': L.append(f'Rfu {o} 0 0.05')
    L += ['.options reltol=0.002 abstol=1n vntol=10u method=gear itl4=80', f'.tran {c.step:g} {c.stop:g} 0 {c.step:g} uic',
          '.control', 'set wr_singlescale', 'set wr_vecnames', 'run', 'wrdata trace.dat v(b) v(rx) v(vg) v(v9) v(bin) v(v33) v(h) v(gq) v(tx) v(np) i(vreg)', 'quit', '.endc', '.end']
    return '\n'.join(L) + '\n'
COL = 't b rx vg v9 bin v33 h gq tx np ireg'.split()
def run(c, want=COL):
    if not NG:
        raise FileNotFoundError('Install ngspice on PATH or set NGSPICE to its absolute executable path.')
    with tempfile.TemporaryDirectory(prefix='revc-') as d:
        vec = ' '.join('i(vreg)' if w == 'ireg' else f'v({w})' for w in want if w != 't'); txt = deck(c); full = 'v(b) v(rx) v(vg) v(v9) v(bin) v(v33) v(h) v(gq) v(tx) v(np) i(vreg)'; assert full in txt
        Path(d, 'run.cir').write_text(txt.replace('wrdata trace.dat ' + full, 'wrdata trace.dat ' + vec).replace('.options', f'.save {vec}\n.options', 1), encoding='ascii')
        env = os.environ.copy()
        scripts = Path(NG).parent.parent / 'share/ngspice/scripts'
        if scripts.is_dir():
            env.setdefault('SPICE_SCRIPTS', str(scripts))
        p = subprocess.run([NG, '-n', '-b', 'run.cir'], cwd=d, env=env, capture_output=True, text=True, timeout=c.limit); f = Path(d, 'trace.dat')
        if p.returncode or not f.exists(): raise RuntimeError(c.name + ': ' + (p.stdout + p.stderr)[-1500:])
        a = np.loadtxt(f, skiprows=1, unpack=True)
    r = dict(zip(want, a))
    if r['t'][-1] < c.stop * .999: raise RuntimeError(f'{c.name}: stopped at {r["t"][-1]}: ' + (p.stdout + p.stderr)[-700:])
    return r
def edges(t, v, up=3.9, dn=3.7):
    out, hi = [], False
    for i in range(1, len(v)):
        if not hi and v[i] >= up > v[i-1] or (not hi and v[i] >= up and v[i-1] < up): out.append(t[i-1] + (t[i]-t[i-1]) * (up-v[i-1]) / (v[i]-v[i-1])); hi = True
        elif hi and v[i] <= dn and v[i-1] > dn: out.append(t[i-1] + (t[i]-t[i-1]) * (dn-v[i-1]) / (v[i]-v[i-1])); hi = False
    return np.array(out)
def timing(r, c, sig='b', **k):
    m = r['t'] > c.start - 1e-4
    e = edges(r['t'][m] * 1e6, r[sig][m], **k)
    frame = c.car_frame if c.car else FRAME
    if not frame:
        return dict(ok=False, why='empty frame')
    want = np.array(widths(frame))
    got = np.diff(e)
    if len(got) != len(want): return dict(ok=False, why=f'{len(got)} symbols, wanted {len(want)}')
    s, l = got[1:][want[1:] == 64], got[1:][want[1:] == 128]
    # An external pattern may contain only one kind of data symbol.
    ok = 163 < got[0] <= 239 and np.all((34 < s) & (s <= 96)) and np.all((96 < l) & (l <= 163))
    tx = 182 <= got[0] <= 218 and np.all((49 <= s) & (s <= 79)) and np.all((112 <= l) & (l <= 145))
    return dict(ok=bool(ok), sof=got[0], short=(s.min(), s.max()) if s.size else None,
                long=(l.min(), l.max()) if l.size else None, tx=bool(tx))
