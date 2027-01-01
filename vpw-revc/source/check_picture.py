"""Rebuild the circuit from the finished picture alone and compare it with the simulated wiring list.
Shares no code with the generator. Usage: check_picture.py picture-guide.html wiring.csv [--self-test]"""
import csv, math, re, sys, xml.etree.ElementTree as ET
ROWS = 'GND 5Vin 14 13 12 11 10 9 46 3 8 18 17 16 15 7 6 5 4 RST 3V3b 3V3a'.split()
SYM = {'10': 'r10', '68': 'r68', '680': 'r680', '1000': 'r1k', '2200': 'r2k2', '4700': 'r4k7', '10000': 'r10k', '22000': 'r22k', '47000': 'r47k', '100000': 'r100k', '1N5817': 'd5817', '1N4148': 'd4148', '1e-07': 'c104', 'AO3400': 'fet'}
pts = lambda d: [tuple(map(float, p.split())) for p in d[1:].split('L')]
def examine(html, table):
    root = ET.fromstring(re.search(r'<svg id="scene".*?</svg>', html, re.S).group(0)); up = {}
    def find(a):
        up.setdefault(a, a)
        while up[a] != a: a = up[a]
        return a
    wires, leads, art, dots = [], {}, {}, []
    for g in root.iter('g'):
        c, p = g.get('class'), g.get('data-p')
        if c == 'w': wires.append(pts(g.find('path').get('d')))
        if c == 'l' and p and p[0] in 'RDC': leads.setdefault(p, []).extend(pts(x.get('d')) for x in g.findall('path')[::4])
        if c == 'p': art.setdefault(p, []).extend(u for u in g.iter('use'))
        if c == 'j': dots.append(tuple(float(g.findall('circle')[1].get(k)) for k in ('cx', 'cy')))
    for w in wires:
        for a, b in zip(w, w[1:]): up[find(a)] = find(b)
    def xf(u):
        t = u.get('transform'); m = lambda p, d: float((re.search(p, t) or [0, d])[1]); x, y = map(float, re.search(r'translate\(([-\d.]+) ([-\d.]+)\)', t).groups()); return x, y, m(r'rotate\(([-\d.]+)\)', 0), m(r'scale\(([-\d.]+)\)', 1)
    pin = {}
    for p, ls in leads.items():
        ends = [ls[0][0], ls[0][-1]] if len(ls) == 1 else [ls[0][-1], ls[1][-1]]
        if p[0] == 'D':  # the band is painted at local +x: which wire end does it really face?
            x, y, a, k = xf(art[p][0]); band = (x + 24 * k * math.cos(math.radians(a)), y + 24 * k * math.sin(math.radians(a))); ends.sort(key=lambda e: math.dist(e, band)); pin[p, 'K'], pin[p, 'A'] = ends
        else: pin[p, '1'], pin[p, '2'] = ends
    for q in ('Q1', 'Q2', 'Q3'):
        x, y, a, k = xf(art[q][0]); assert a == 0 and k == 1, q + ' is not upright'; pin[q, 'G'], pin[q, 'S'], pin[q, 'D'] = (x - 36, y + 60), (x + 36, y + 60), (x, y - 60)
    g = next(x for x in root.iter('g') if x.get('data-p') == 'U1' and x.get('class') == 'p').find('g').get('transform'); x, y, a = [float(v) for v in re.findall(r'-?[\d.]+', g)]; assert a == 180
    for n, dx, dy in (('VOUT+', 30, 43), ('VOUT-', 30, 119), ('VIN+', 310, 43), ('VIN-', 310, 119)): pin['U1', n] = (x - dx, y - dy)
    for n in ('GND', '10', '9', '15', '5', '3V3a', '3V3b'): pin['U2', n] = (126.0 + 40 * (21 - ROWS.index(n)), 346.0)
    pin['J1', '1'], pin['J1', '2'] = (1392.0, 1120.0), (1442.0, 1120.0); up[find(pin['U2', '3V3a'])] = find(pin['U2', '3V3b'])
    bad, nets = [], {}
    for ref, val, p, net in table:
        if (ref, p) not in pin: bad.append(f'{ref}.{p} not found'); continue
        nets.setdefault(net, set()).add(find(pin[ref, p]))
        if val in SYM and ref in art and art[ref][0].get('href') != '#' + SYM[val]: bad.append(f'{ref} drawn as {art[ref][0].get("href")}, list says {val}')
    bad += [f'{n} is in {len(s)} separate pieces' for n, s in nets.items() if len(s) != 1]
    if len({next(iter(s)) for s in nets.values()}) != len(nets): bad.append('two different nets touch')
    touch = {}
    for w in wires:
        for e in set(w): touch[e] = touch.get(e, 0) + 1
    for k, e in pin.items(): touch[e] = touch.get(e, 0) + 1
    loose = [pin[k] for k in pin if k[0] in ('U2', 'J1')]
    bad += [f'no solder dot at {e}' for e, c in touch.items() if c > 1 and e not in dots and e not in loose]
    return bad, f'{len(pin)} lead ends, {len(wires)} wires, {len(nets)} nets, {len(dots)} solder dots'
def planted(html):
    for m in re.finditer(r'<g class="j" data-n="[^"]+" data-s="[^"]*" data-i="[^"]*">.*?</g>', html, re.S): yield 'dot removed', html[:m.start()] + html[m.end():]
    for d in ('D1', 'D2', 'D3', 'D4', 'D5'):
        m = re.search(r'(<g class="p" data-p="%s".*?<use href="#d\d+" transform="translate\([^)]*\))( rotate\((-?\d+)\))?' % d, html, re.S); yield d + ' turned around', html[:m.start()] + m[1] + ' rotate(%g)' % (float(m[3] or 0) + 180) + html[m.end():]
    for a, b in (('#r47k"', '#r100k"'), ('#r22k"', '#r10k"'), ('#r4k7"', '#r47k"'), ('#r680"', '#r68"'), ('#r2k2"', '#r22k"')): i = html.index('<svg id="scene"'); j = html.index(f'href="{a}', i); yield 'wrong resistor', html[:j] + f'href="{b}' + html[j + len(f'href="{a}'):]
if __name__ == '__main__':
    html = open(sys.argv[1], encoding='utf-8').read(); table = list(csv.reader(open(sys.argv[2])))[1:]; bad, info = examine(html, table); print(info); print('disagreements with the simulated circuit:', bad or 'none')
    if '--self-test' in sys.argv: R = [(n, bool(examine(h, table)[0])) for n, h in planted(html)]; print(f'planted mistakes caught: {sum(r for _, r in R)} of {len(R)}', [n for n, r in R if not r] or '')
    sys.exit(bool(bad) or ('--self-test' in sys.argv and any(not caught for _, caught in R)))
