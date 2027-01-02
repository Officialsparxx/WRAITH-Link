"""Run listen.c on a PC with MSVC or Zig, then replay ngspice traces. No hardware I/O."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, random, re, subprocess, sys, tempfile
HERE = Path(__file__).resolve().parent; REVC = HERE.parents[1]; sys.dont_write_bytecode = True; os.environ['OPENBLAS_NUM_THREADS'] = '1'
random.seed(1997)
def crc(d):
    c = 255
    for b in d:
        c ^= b
        for _ in range(8): c = (c << 1 ^ (0x1d if c & 128 else 0)) & 255
    return c ^ 255
def frame(n): d = bytes(random.randrange(256) for _ in range(n - 1)); return d + bytes([crc(d)])
def widths(d, wide=lambda k: {'start': 200, 'short': 64, 'long': 128}[k]):
    w = [wide('start')]
    for b in d:
        for i in range(7, -1, -1): w.append(wide('short') if (len(w) % 2 == 0) == bool(b >> i & 1) else wide('long'))
    return w
edge_of_spec = lambda k: random.uniform(*{'start': (165, 237), 'short': (36, 94), 'long': (98, 161)}[k])
class Line:
    def __init__(self, t=5e3): self.t, self.edges = t, []
    def send(self, w, gap=600):
        for x in w: self.edges.append(self.t); self.t += x
        if len(w) % 2: self.edges.append(self.t)
        self.t += gap
    def text(self): return '\n'.join(f'{e * 1000:.0f}' for e in self.edges + [self.t + 1.2e6])
def hx(d): return d.hex().upper()
with tempfile.TemporaryDirectory(prefix='listen-') as tmp:
    for name in 'bootloader_random esp_private/regi2c_ctrl driver/gpio driver/uart esp_adc/adc_cali esp_adc/adc_cali_scheme esp_adc/adc_oneshot hal/adc_ll esp_cpu esp_rom_sys freertos/FreeRTOS freertos/task soc/gpio_reg'.split():
        p = Path(tmp, name + '.h'); p.parent.mkdir(parents=True, exist_ok=True); p.write_text('#include "stubs.h"\n')
    defines = ['_CRT_SECURE_NO_WARNINGS', 'CONFIG_IDF_TARGET_ESP32S3=1',
               'CONFIG_APP_BUILD_TYPE_PURE_RAM_APP=1', 'CONFIG_ESP_CONSOLE_UART_DEFAULT=1']
    if os.environ.get('ZIG'):
        subprocess.run([os.environ['ZIG'], 'cc', '-std=c11', '-O2', *['-D'+s for s in defines],
                        '-I', tmp, '-I', REVC / 'pump-test' / 'tests', '-o', 't.exe', HERE / 'listen_on_pc.c'],
                       cwd=tmp, check=True)
    else:
        studio = subprocess.run([r'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe', '-latest', '-products', '*', '-property', 'installationPath'], capture_output=True, text=True, check=True).stdout.strip()
        flags = '/nologo /std:c11 /O2 /W3 /WX ' + ' '.join('/D'+s for s in defines)
        Path(tmp, 'go.cmd').write_text(f'@call "{studio}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n@cl {flags} /I"{tmp}" /I"{REVC}\\pump-test\\tests" /Fe"{tmp}\\t.exe" /Fo"{tmp}\\\\" "{HERE}\\listen_on_pc.c"\n')
        built = subprocess.run(['cmd', '/c', str(Path(tmp, 'go.cmd'))], capture_output=True, text=True, cwd=tmp)
        assert built.returncode == 0 and Path(tmp, 't.exe').exists(), built.stdout + built.stderr
    def hear(text):
        out = subprocess.run([str(Path(tmp, 't.exe'))], input=text, capture_output=True, text=True, timeout=60).stdout; assert out.rstrip().endswith('PASS'), out[-400:]
        return re.findall(r'^LISTEN MSG \d+ (\S+) (\S+)$', out, re.M), [tuple(map(int, x)) for x in re.findall(r'^LISTEN TICK (\d+) (\d+) (\d+) (\d+)$', out, re.M)]
    def same(name, line, want):
        got, ticks = hear(line.text()); assert got == want, (name, [x for x in zip(got, want) if x[0] != x[1]][:3], len(got), len(want)); print(f'{name:46s}{len(want):5d} as expected'); return ticks
    # perfect, edge of the standard, and a full line with the shortest legal gaps
    for name, wide, gap, lo in (('perfect timing', None, 600, 4), ('every pulse at the edge of the standard', edge_of_spec, 400, 4), ('a completely busy line, shortest gaps', None, 300, 4)):
        l = Line(); want = []
        for _ in range(400): d = frame(random.randint(lo, 12)); l.send(widths(d, wide) if wide else widths(d), gap); want.append((hx(d), 'good'))
        t = same(name, l, want); assert t[-1][3] == 0, 'dropped'
    # damage
    l = Line(); want = []
    for _ in range(100):
        d = frame(7); bad = bytes([d[0] ^ 4]) + d[1:]; l.send(widths(bad)); want.append((hx(bad), 'crc'))
        w = widths(d); l.send(w[:4 + 8 * 3 + 1]); got = hx(d[:3]); want.append((got, 'broken'))
        w = widths(d); w[20] = 20; l.send(w); want.append((None, 'broken'))
        l.send([random.uniform(4, 30)], random.uniform(50, 900))                 # a spike between messages
        l.send([800], 600)                                                       # a break
        d = frame(6); l.send(widths(d)); want.append((hx(d), 'good'))
    got, _ = hear(l.text()); assert [g[1] for g in got] == [w[1] for w in want] and all(w[0] in (None, g[0]) for g, w in zip(got, want)), got[:8]; print(f"{'wrong checksums, cut-offs, spikes and breaks':46s}{len(want):5d} as expected")
    l = Line(); d = frame(8); l.t = 31e6; l.send(widths(d), 29e6); e = frame(8); l.send(widths(e)); same('half a minute of silence, twice', l, [(hx(d), 'good'), (hx(e), 'good')])
    l = Line(); l.send([3.2e6], 2000); d = frame(5); l.send(widths(d)); t = same('line stuck up for three seconds', l, [(hx(d), 'good')]); assert sum(x[2] > 900 for x in t) >= 2, t
    # A pulse shorter than a valid symbol, entirely between 1 ms samples,
    # must increment both edges even if high_ms and the frame count are zero.
    msgs, ticks = hear("120000\n140000\n1100000000")
    assert not msgs and ticks == [(1, 2, 0, 0)], (msgs, ticks)
    print("20 us between samples: two edges, zero high samples, zero frames")
    # Wrong vehicle-side timing still has transitions. Do not rely on
    # an accepted SOF, valid checksum or periodic sampling to see them.
    fast = Line()
    fast.send([w / 4 for w in widths(bytes.fromhex('68 6a f1 01 00 17'))])
    msgs, ticks = hear(fast.text())
    assert not msgs and len(ticks) == 1 and ticks[0][1] == 50 and not ticks[0][3], (msgs, ticks)
    print("Quarter-width symbols: 50 edges, zero frames")
    # the simulated circuit: another module at the limits of the standard, heard through R9, R10, R14 and R11, with the pump off
    sys.path.insert(0, str(REVC / 'simulation')); import sim
    def heard(j):
        hi, lo, load, cap, r7, r, (u, d) = j; c = sim.Case(name='car', car=True, direct=True, car_hi=hi, car_lo=lo, load=load, cap=cap, pump=False, send=False, r=r, v33=3.3, fault=() if r7 else ('R7', 'open'), limit=60); x = sim.run(c)
        t, v, up, out = x['t'] * 1e6, x['rx'] / x['v33'], False, []
        for a, b in zip(t, v):
            if (b > u and not up) or (b < d and up): up = not up; out.append(a)
        return '\n'.join(f'{a * 1000:.0f}' for a in out + [t[-1] + 1.2e6])
    J = [(hi, lo, load, cap, r7, r, p) for hi, lo in ((6.3, 0), (7.6, 0), (8, 1.2)) for load, cap in ((300, 18e-9), (1380, 3.6e-9)) for r7 in (0, 1) for r in (.95, 1.05) for p in ((.70, .30), (.5, .45), (.35, .30))]
    with ThreadPoolExecutor(10) as ex: E = list(ex.map(heard, J))
    for j, e in zip(J, E): got = hear(e)[0]; assert got == [(hx(sim.FRAME), 'good')], (j, got)
    print(f"{'a car through the simulated circuit':46s}{len(J):5d} as expected")
    from receiver_cases import check_listener
    check_listener(hear)
print('No sending pin changed after input polling began.')
