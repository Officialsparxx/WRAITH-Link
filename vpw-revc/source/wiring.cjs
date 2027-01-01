// Rev C wiring picture. Coordinates are the connections: two things join only where they share a point.
// check() compares the drawing with wiring.csv, which is exported from the simulated circuit in ../sim.py.
'use strict';
const fs = require('node:fs'), assert = require('node:assert/strict');
const A = require('./art.cjs');
const { rect, circ, path, text, mid, at, use, tin, lead } = A;
const W = 2140, H = 1236;
const NETS = { // tag, wire color, plain description, resting voltage
  '3V3': ['3V3', '#e1452f', '3.3 volts from the ESP'], 0: ['Ground', '#26323c', 'One thick wire that every ground lead returns to'],
  PIN5: ['Pin 5', '#1f6fd0', 'First pump pin'], P1: ['R1 to C1', '#5b6b75', 'Where R1 meets C1'], A: ['A', '#5b6b75', 'First step of the pump'],
  PIN15: ['Pin 15', '#1f6fd0', 'Second pump pin'], P2: ['R2 to C2', '#5b6b75', 'Where R2 meets C2'], B: ['B', '#5b6b75', 'Second step of the pump'],
  PUMP: ['PUMP', '#b0338c', 'About 9 volts, but only while pins 5 and 15 keep pulsing', 'about 2.9 V, which is 0.4 V less than 3V3'], F: ['F', '#8a5527', 'Opens the power switch, Q1'], NF: ['R6 to Q1', '#e1452f', 'Feeds the power switch'],
  VIN: ['VIN+', '#dba400', 'Switched 3.3 volts for the blue board'], OUT: ['VOUT+', '#b4243b', 'The blue board’s output, set to about 9.5 V'], NP: ['R7 to Q2', '#b4243b', 'Feeds the output transistor'],
  VF: ['D4 to R8', '#b0338c', 'On its way from the pump to joint K'], K: ['K', '#7d46b8', 'Turns the output on. Q3 holds it at zero between pulses'], SEND: ['SEND', '#0b8465', 'ESP pin 9. Low sends a pulse, high lets go'],
  H: ['Q2 to D5', '#ea6a12', 'The output before its one-way diode'], T: ['D5 to J1', '#ea6a12', 'The finished signal, up to the link'], LINE: ['LINE', '#ea6a12', 'The data line. On the car this is OBD pin 2'], M: ['R9 to R10', '#5b6b75', 'Between the two listening resistors'], LOW: ['R14 to R11', '#5b6b75', 'Between R14 and R11'], LISTEN: ['LISTEN', '#4f8a10', 'ESP pin 10. Hears everything on the line'],
};
const parts = new Map(), wires = [], boards = [], leads = [], bodies = [], labels = [], tags = [], skip = new Set(), key = p => p.join(',');
function part(id, value, kind, pins, step, info) { parts.set(id, { id, value, kind, pins, step, ...info }); }
const steps = id => parts.get(id).step + (parts.get(id).also || '');
const wrap = (id, s, cls = 'p') => `<g class="${cls}" data-p="${id}" data-s="${steps(id)}">${s}</g>`;
const label = (id, x, y, lines, a = 'end') => lines.forEach((t, i) => labels.push(`<g class="t" data-s="${steps(id)}" data-p="${id}">${text(x, y + i * 27, t, i ? 25 : 28, { w: i ? 500 : 700, a: a === 'start' ? '' : a })}</g>`));
const word = (id, x, y, t, a = 'middle', size = 21) => labels.push(`<g class="t" data-s="${steps(id)}" data-p="${id}">${text(x, y, t, size, { f: '#4a6070', a: a === 'start' ? '' : a })}</g>`);
const fresh = (id, x, y) => labels.push(`<g class="t" data-s="${steps(id)}" data-p="${id}">${rect(x - 27, y - 20, 54, 27, '#ffd21f', 7)}${mid(x, y, 'new', 22, { w: 700, f: '#1b1400' })}</g>`); // marks what changed since the first version
const hit = (x, y, w, h) => `<rect class="halo" x="${x}" y="${y}" width="${w}" height="${h}" rx="12"/>`;
const RV = { '10 Ω': ['r10', 'brown, black, black'], '68 Ω': ['r68', 'blue, gray, black'], '680 Ω': ['r680', 'blue, gray, brown'], '1 kΩ': ['r1k', 'brown, black, red'], '2.2 kΩ': ['r2k2', 'red, red, red'], '4.7 kΩ': ['r4k7', 'yellow, violet, red'], '10 kΩ': ['r10k', 'brown, black, orange'], '22 kΩ': ['r22k', 'red, red, orange'], '47 kΩ': ['r47k', 'yellow, violet, orange'], '100 kΩ': ['r100k', 'brown, black, yellow'] };
function axial(id, value, a, b, step, info, k = 1) { // a = pin 1 or plain end, b = pin 2 or banded end
  const d = id[0] === 'D', sym = d ? (value === '1N5817' ? 'd5817' : 'd4148') : RV[value][0];
  part(id, value, sym, d ? { A: a, K: b } : { 1: a, 2: b }, step, { name: d ? value + ' diode' : value + ' resistor', bands: d ? undefined : RV[value][1], way: 'Either way round.', ...info });
  assert(a[0] === b[0] || a[1] === b[1]); const c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], deg = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, flat = a[1] === b[1], hw = 46 * k, hh = 22 * k;
  leads.push(wrap(id, lead([a, b]), 'l')); bodies.push(wrap(id, hit(c[0] - (flat ? hw : hh), c[1] - (flat ? hh : hw), 2 * (flat ? hw : hh), 2 * (flat ? hh : hw)) + use(sym, c[0], c[1], deg, k)));
}
function fet(id, x, y, step, info) { part(id, 'AO3400', 'fet', { G: [x - 36, y + 60], S: [x + 36, y + 60], D: [x, y - 60] }, step, { name: 'AO3400 transistor', ...info }); bodies.push(wrap(id, hit(x - 72, y - 66, 144, 132) + use('fet', x, y))); }
function cap(id, a, b, step, info) { // body to the right of two joints, one above the other
  const x = a[0] + 32, y = (a[1] + b[1]) / 2, leg = (s, p) => lead([[x - 10, y + s * 20], [x - 26, y + s * 20], [p[0], y + s * 20], p]);
  part(id, '104', 'c104', { 1: a, 2: b }, step, { name: '104 capacitor', way: 'Either way round.', ...info }); leads.push(wrap(id, leg(-1, a) + leg(1, b), 'l')); bodies.push(wrap(id, hit(x - 40, y - 46, 92, 92) + use('c104', x, y, 90, .95)));
}
const wire = (net, step, pts, w = 11) => { for (let i = 1; i < pts.length; i++) assert((pts[i][0] === pts[i - 1][0]) !== (pts[i][1] === pts[i - 1][1]), 'wire must run straight ' + net + pts); assert(NETS[net], net); wires.push({ net: String(net), step, pts, w }); };
const plate = (net, x, y, name = NETS[net][0]) => { const w = name.length * 12.4 + 20; return `<rect x="${x - w / 2}" y="${y - 17}" width="${w}" height="34" rx="9" fill="${NETS[net][1]}" stroke="#fff" stroke-width="3"/>${mid(x, y + 8.5, name, 25, { w: 700, f: net === 'VIN' ? '#1b1400' : '#fff' })}`; };
const tag = (net, step, x, y, name) => tags.push(`<g class="b" data-n="${net}" data-s="${step}">${plate(net, x, y, name)}</g>`);

// ------------------------------------------------------------ rows
const P = A.FLAT.y, X = r => A.flatX(r), CH = 750, GR = 950, R2 = 1120, F = 860, SR = 640, LR = 455, PU = 398;
part('U2', 'ESP32-S3', 'esp', { '3V3a': [X(21), P], '3V3b': [X(20), P], 5: [X(17), P], 15: [X(14), P], 9: [X(7), P], 10: [X(6), P], GND: [X(0), P] }, 8, { name: 'ESP32-S3 board', way: 'Turn it so the USB sockets point right. The pin names along the bottom edge then read upright.', job: 'Runs everything from USB. It sends, listens, and keeps the transmitter powered by pulsing pins 5 and 15.' });
boards.push(wrap('U2', hit(50, 52, 986, 332) + use('espflat', 0, 0)));
for (const [pin, net] of [['3V3a', '3V3'], ['3V3b', '3V3'], ['5', 'PIN5'], ['15', 'PIN15'], ['9', 'SEND'], ['10', 'LISTEN'], ['GND', '0']]) { const [x, y] = parts.get('U2').pins[pin]; skip.add(key([x, y])); bodies.push(wrap('U2', rect(x - 15, y - 15, 30, 30, A.g('g-black'), 5, '#040a12', 1.5) + circ(x, y, 7, NETS[net][1], '#fff', 2), 'l')); }

// ------------------------------------------------------------ step 2, pump
wire('PIN5', '8', [[286, P], [286, 420]]); wire('PIN15', '8', [[406, P], [406, 420]]);
axial('R1', '68 Ω', [286, 420], [286, 540], 2, { job: 'Protects ESP pin 5.' }); axial('R2', '68 Ω', [406, 420], [406, 540], 2, { job: 'Protects ESP pin 15.' });
label('R1', 262, 472, ['R1', '68 Ω']); label('R2', 382, 472, ['R2', '68 Ω']);
cap('C1', [286, 540], [286, CH], 2, { job: 'Passes the pulses from pin 5 up to joint A.' }); cap('C2', [406, 540], [406, CH], 2, { job: 'Passes the pulses from pin 15 up to joint B.' });
label('C1', 334, 604, ['C1'], 'middle'); label('C2', 454, 604, ['C2'], 'middle');
for (const [id, x, a, b] of [['D1', 166, '3V3', 'A'], ['D2', 286, 'A', 'B'], ['D3', 406, 'B', 'PUMP']]) { axial(id, '1N5817', [x, CH], [x + 120, CH], 2, { way: `Silver band right, toward ${b}. Plain end left, at ${a}.`, job: 'Lets the pump push voltage up and never back down.' }); label(id, x + 60, CH - 26, [id], 'middle'); }
wire('3V3', '8', [[166, P], [166, PU]]); wire('3V3', '3 8', [[166, PU], [166, CH]]); wire('3V3', '3', [[166, PU], [556, PU]]);
cap('C3', [640, CH], [640, GR], 2, { job: 'Stores the pumped voltage between pulses.' }); label('C3', 724, F, ['C3'], 'start');
wire('PUMP', '2', [[526, CH], [640, CH]]);
// ------------------------------------------------------------ step 3, release switch
wire('PUMP', '3', [[640, CH], [686, CH]]);
axial('R5', '100 kΩ', [686, CH], [686, SR], 3, { job: 'Drains the pump and holds Q3 on whenever the ESP is not driving pin 9.' }, .85); label('R5', 662, 690, ['R5', '100 kΩ']);
axial('R13', '2.2 kΩ', [686, PU], [556, PU], 3, { job: 'Keeps the pump’s 9 V from pushing ESP pin 9 too high while the ESP resets.' }); label('R13', 612, PU + 50, ['R13', '2.2 kΩ'], 'middle'); fresh('R13', 557, PU + 48);
fet('Q3', 800, SR - 60, 3, { way: 'A09T upright, single leg on top. Lower right leg goes to ground.', job: 'Holds joint K at zero, which keeps the transmitter off. It only lets go while pin 9 is low.' });
label('Q3', 780, 508, ['Q3']); word('Q3', 764, SR + 33, 'gate'); word('Q3', 850, SR + 30, 'source', 'start'); word('Q3', 814, 506, 'drain', 'start');
wire('SEND', '3', [[686, SR], [764, SR]]); wire('SEND', '8', [[686, P], [686, PU]]); wire('SEND', '3 8', [[686, PU], [686, SR]]);
wire('0', '3', [[836, SR], [836, GR]]);
axial('D4', '1N5817', [686, CH], [796, CH], 3, { way: 'Silver band right, toward R8. Plain end left, at PUMP.', job: 'Stops a failed output transistor from feeding the pump and keeping itself on.' }, .92); label('D4', 741, CH + 46, ['D4'], 'middle');
wire('VF', '3', [[796, CH], [876, CH]]);
axial('R8', '22 kΩ', [876, CH], [1010, CH], 3, { job: 'Lifts joint K when Q3 lets go. Also softens the pulse edges.' }); label('R8', 943, CH + 48, ['R8', '22 kΩ'], 'middle');
wire('K', '3', [[800, 520], [1010, 520], [1010, CH]]);
// ------------------------------------------------------------ step 4, power switch and blue board
axial('R3', '47 kΩ', [526, CH], [526, F], 4, { job: 'With R4, makes sure leftover voltage cannot hold Q1 on.' }, .85); axial('R4', '100 kΩ', [526, F], [526, GR], 4, { job: 'With R3, makes sure leftover voltage cannot hold Q1 on.' }, .74);
label('R3', 502, 800, ['R3', '47 kΩ']); label('R4', 502, 914, ['R4  100 kΩ']);
wire('F', '4', [[526, F], [50, F], [50, R2], [90, R2]]);
wire('3V3', '8', [[126, P], [126, 590]]); axial('R6', '10 Ω', [126, 590], [126, 710], 4, { job: 'Softens the gulp of current when the blue board starts.' }); label('R6', 102, 642, ['R6', '10 Ω']);
wire('NF', '4', [[126, 710], [126, R2 - 120]]);
fet('Q1', 126, R2 - 60, 4, { way: 'A09T upright, single leg on top. Lower right leg goes to VIN+ on the blue board.', job: 'The power switch. The blue board gets no power unless the pump is running.' });
label('Q1', 104, 1024 - 4, ['Q1']); word('Q1', 146, 1024 - 6, 'drain', 'start'); word('Q1', 90, R2 + 33, 'gate'); word('Q1', 166, R2 + 33, 'source');
const ux = 250, uy = R2 - 117;
part('U1', 'HW-045', 'boost', { 'VIN+': [ux + 30, R2], 'VIN-': [ux + 30, uy + 41], 'VOUT+': [ux + 310, R2], 'VOUT-': [ux + 310, uy + 41] }, 4, { name: 'Blue HW-045 board', way: 'Turned so its print is upside down. Match the pad names, not the picture.', job: 'Boosts 3.3 V to about 9.5 V for the output.' });
boards.push(wrap('U1', hit(ux - 6, uy - 6, 352, 172) + at(ux + 340, uy + 160, A.boost(), 180) + rect(ux + 160, uy + 48, 100, 66, '#fff', 4, '#b9c6cc', 1) + mid(ux + 210, uy + 74, 'U1', 25, { w: 700 }) + mid(ux + 210, uy + 103, '9.5 V', 27, { w: 700, f: '#b4243b' })));
for (const [t, x, y] of [['VIN−', ux + 30, uy - 14], ['VOUT−', ux + 306, uy - 14], ['VIN+', ux + 30, uy + 190], ['VOUT+', ux + 306, uy + 190]]) word('U1', x, y, t, 'middle', 23);
wire('VIN', '4', [[162, R2], [ux + 30, R2]]);
wire('0', '4', [[ux + 30, uy + 41], [215, uy + 41], [215, GR]]); wire('0', '4', [[ux + 310, uy + 41], [716, uy + 41], [716, GR]]);
// ------------------------------------------------------------ step 5, output
wire('OUT', '5', [[ux + 310, R2], [650, R2]]); axial('R7', '68 Ω', [650, R2], [780, R2], 5, { job: 'Limits the current if the line is ever shorted.' }); label('R7', 715, R2 + 48, ['R7  68 Ω'], 'middle');
wire('NP', '5', [[780, R2], [856, R2], [856, R2 - 120], [1110, R2 - 120]]);
fet('Q2', 1110, R2 - 60, 5, { way: 'A09T upright, single leg on top. Lower right leg goes to D5.', job: 'The output. It follows joint K, so the line can only rise to about 7 V.' });
label('Q2', 1132, 1016, ['Q2'], 'start'); word('Q2', 1174, 1014, 'drain', 'start'); word('Q2', 1074, R2 + 33, 'gate'); word('Q2', 1146, R2 + 33, 'source');
wire('K', '5', [[1010, CH], [1010, R2], [1074, R2]]);
wire('H', '5', [[1146, R2], [1200, R2]]);
axial('D5', '1N4148', [1200, R2], [1320, R2], 5, { way: 'Black band right, toward the link J1. Plain end left, at Q2.', job: 'Reduces reverse current into the transmitter. It does not isolate wiring faults.' }, 1.1); label('D5', 1260, R2 - 34, ['D5'], 'middle');
part('J1', 'link', 'jumper', { 1: [1392, R2], 2: [1442, R2] }, 7, { name: 'Link J1', way: 'Open this link to disconnect the transmitter. A direct solder joint here is a permanent connection.', job: 'Connects the transmitter to the line.' }); skip.add(key([1392, R2])); skip.add(key([1442, R2]));
wire('T', '5', [[1320, R2], [1392, R2]]);
bodies.push(`<g class="p" data-p="J1" data-s="5 7">${hit(1340, R2 - 24, 62, 48)}${rect(1370, R2 - 4, 26, 8, A.g('g-gold'), 1, '#6d4c12', 1)}${rect(1344, R2 - 13, 28, 26, A.g('g-black'), 4, '#070f19', 1)}</g>`, `<g class="p" data-p="J1" data-s="6 7">${hit(1428, R2 - 24, 50, 48)}${rect(1436, R2 - 13, 34, 26, A.g('g-black'), 4, '#070f19', 1)}${rect(1437, R2 - 5, 9, 10, '#d2a24c', 1)}</g>`);
label('J1', 1416, R2 - 62, ['J1', 'link'], 'middle');
// ------------------------------------------------------------ step 6, listener
wire('LINE', '6', [[1442, R2], [1520, R2], [1520, GR], [1520, LR]]);
axial('R9', '10 kΩ', [1520, LR], [1380, LR], 6, { job: 'With R10 and R11, shrinks the line’s 7 V to a safe level for the ESP.' }); axial('R10', '4.7 kΩ', [1380, LR], [1240, LR], 6, { job: 'With R9 and R11, shrinks the line’s 7 V to a safe level for the ESP.' });
label('R9', 1450, LR + 48, ['R9', '10 kΩ'], 'middle'); label('R10', 1312, LR + 48, ['R10', '4.7 kΩ'], 'middle');
axial('R14', '680 Ω', [1240, LR], [1240, 580], 6, { job: 'Lifts the signal a little, so a weak one from the car still reads as on.' }, .85); label('R14', 1210, LR + 50, ['R14', '680 Ω']); fresh('R14', 1138, LR + 49);
axial('R11', '10 kΩ', [1240, 580], [1080, 580], 6, { job: 'With R9 and R10, shrinks the line’s 7 V to a safe level for the ESP.' }); label('R11', 1160, 628, ['R11  10 kΩ'], 'middle');
wire('LISTEN', '8', [[726, P], [726, LR], [1240, LR]]);
axial('R12', '1 kΩ', [1520, GR], [1410, GR], 6, { job: 'Stands in for the car’s wiring on the desk. It comes off before the car.' }, .85); label('R12', 1458, GR - 84, ['R12', '1 kΩ', 'desk only'], 'middle');
// ------------------------------------------------------------ step 7, ground
wire('0', '2', [[215, GR], [526, GR], [640, GR], [716, GR], [836, GR], [1080, GR], [1410, GR]], 14);
wire('0', '6', [[1080, 580], [1080, GR]]); wire('0', '8', [[X(0), P], [X(0), 402], [1080, 402], [1080, 580]]);

tag('PUMP', '2 3', 583, CH, 'PUMP'); tag('F', '4', 330, F); tag('SEND', '3 8', 686, 545); tag('K', '3 5', 905, 520); tag('K', '5', 1010, 1066); tag('LISTEN', '6 8', 960, LR); tag('LINE', '6', 1520, 700); tag('0', '2 3 4 6', 400, GR); tag('0', '2 3 6', 1246, GR); tag('A', '2', 286, CH + 40); tag('B', '2', 406, CH + 40);
tag('3V3', '8', 166, 428); tag('0', '6 8', 1080, 740);

// ------------------------------------------------------------ joints and checks
const joints = new Map();
function join(p, net, item, step) { const k = key(p), j = joints.get(k) || { p, net, items: [], wires: 0, steps: new Set() }; assert.equal(j.net, net, `${item} would short ${j.net} to ${net} at ${k}`); if (item) j.items.push(item); else j.wires++; String(step).split(' ').forEach(s => j.steps.add(+s)); joints.set(k, j); }
const UNIT = { '10 Ω': '10', '68 Ω': '68', '680 Ω': '680', '1 kΩ': '1000', '2.2 kΩ': '2200', '4.7 kΩ': '4700', '10 kΩ': '10000', '22 kΩ': '22000', '47 kΩ': '47000', '100 kΩ': '100000', '104': '1e-07' };
function check(csv) {
  const want = new Map(); for (const [ref, v, pin, net] of fs.readFileSync(csv, 'utf8').trim().split(/\r?\n/).slice(1).map(r => r.split(','))) { want.set(ref + '.' + pin, net); const p = parts.get(ref); assert(p, 'not drawn: ' + ref); assert.equal(UNIT[p.value] || p.value, v, ref); }
  for (const [id, p] of parts) for (const [pin, xy] of Object.entries(p.pins)) { const net = want.get(id + '.' + pin); assert(net !== undefined, 'not in the wiring list: ' + id + '.' + pin); join(xy, net, id + '.' + pin, id === 'J1' ? (pin === '1' ? '5 7' : '6 7') : steps(id)); }
  for (const w of wires) for (const p of w.pts) join(p, w.net, null, w.step);
  const drawn = [...joints.values()].flatMap(j => j.items).sort(); assert.deepEqual(drawn, [...want.keys()].sort());
  const link = new Map([...joints.keys()].map(k => [k, new Set()])); for (const w of wires) for (let i = 1; i < w.pts.length; i++) { link.get(key(w.pts[i])).add(key(w.pts[i - 1])); link.get(key(w.pts[i - 1])).add(key(w.pts[i])); }
  const two = { '3V3': ['U2.3V3a', 'U2.3V3b'] }; // the ESP joins its own two 3V3 pins
  for (const net of new Set(want.values())) { const mine = [...joints].filter(([, j]) => j.net === net).map(([k]) => k), seen = new Set(), q = [mine[0]]; if (two[net]) q.push(key(parts.get('U2').pins['3V3a']), key(parts.get('U2').pins['3V3b'])); while (q.length) { const k = q.pop(); if (!seen.has(k)) { seen.add(k); q.push(...link.get(k)); } } assert.equal(seen.size, mine.length, 'net in two pieces: ' + net + ' ' + mine.filter(k => !seen.has(k))); }
  const seg = wires.flatMap(w => w.pts.slice(1).map((q, j) => ({ net: w.net, a: w.pts[j], b: q }))), cross = [], within = (v, a, z) => v > Math.min(a, z) && v < Math.max(a, z);
  for (const s of seg) for (const [k, j] of joints) if ((s.a[0] === s.b[0] && j.p[0] === s.a[0] && within(j.p[1], s.a[1], s.b[1])) || (s.a[1] === s.b[1] && j.p[1] === s.a[1] && within(j.p[0], s.a[0], s.b[0]))) throw new Error('wire runs through a joint without stopping: ' + s.net + ' at ' + k);
  for (const s of seg) for (const t of seg) if (s.a[0] === s.b[0] && t.a[1] === t.b[1] && within(s.a[0], t.a[0], t.b[0]) && within(t.a[1], s.a[1], s.b[1])) { assert.notEqual(s.net, t.net, 'same net crosses itself with no joint'); cross.push({ at: [s.a[0], t.a[1]], nets: [s.net, t.net] }); }
  return { pins: drawn.length, nets: new Set(want.values()).size, cross };
}
const nwire = k => wires.filter(w => w.pts.some(p => key(p) === k)).length;
const nlink = k => { let n = 0; for (const w of wires) w.pts.forEach((p, i) => { if (key(p) === k) n += (i > 0) + (i < w.pts.length - 1); }); return n; };
function render(extra = '') {
  const d = w => 'M' + w.pts.map(p => p.join(' ')).join('L'), order = ['0', '3V3', 'NF', 'PIN5', 'PIN15', 'F', 'PUMP', 'VF', 'NP', 'VIN', 'OUT', 'SEND', 'LISTEN', 'K', 'H', 'T', 'LINE'];
  assert.deepEqual([...new Set(wires.map(w => w.net))].sort(), [...order].sort());
  const wiring = order.map(n => { const ws = wires.filter(w => w.net === n), c = NETS[n][1]; return `<g class="n" data-n="${n}">` + ws.map(w => `<path class="halo" data-s="${w.step}" d="${d(w)}" fill="none" stroke-width="30" stroke-linejoin="round" stroke-linecap="round"/>`).join('') + ws.map(w => path(d(w), '#fff', w.w + 9, 'none', `class="k" data-s="${w.step}"`)).join('') + ws.map(w => `<g class="w" data-s="${w.step}">` + path(d(w), '#13212d', w.w + 1.5) + path(d(w), c, w.w - 1) + path(d(w), '#fff', (w.w * .22).toFixed(1), 'none', 'opacity=".28"') + '</g>').join('') + '</g>'; }).join('');
  let dots = ''; for (const [k, j] of joints) { if (skip.has(k) || (!j.items.length && nlink(k) < 3 && nwire(k) < 2)) continue; const r = j.items.some(i => i[0] === 'Q') ? 9 : j.net === '0' && j.p[1] === GR ? 12 : 10.5; dots += `<g class="j" data-n="${j.net}" data-s="${[...j.steps].sort((a, z) => a - z).join(' ')}" data-i="${j.items.join(' ')}"><circle class="halo" cx="${j.p[0]}" cy="${j.p[1]}" r="21"/>${tin(j.p[0], j.p[1], r)}</g>`; }
  return boards.join('') + leads.join('') + wiring + bodies.join('') + dots + tags.join('') + labels.join('') + extra;
}
// The same drawing cut down to a few parts, for the pictures in compare.cjs. Call check() first.
const strand = (net, pts, w = 11, over = true) => { const d = 'M' + pts.map(p => p.join(' ')).join('L'); return (over ? path(d, '#fff', w + 9) : '') + path(d, '#13212d', w + 1.5) + path(d, NETS[net][1], w - 1) + path(d, '#fff', (w * .22).toFixed(1), 'none', 'opacity=".28"'); };
function detail(ids, [x0, y0, x1, y1]) {
  const mine = s => ids.some(id => s.includes(`data-p="${id}"`)), clean = s => s.replace(/<rect class="halo"[^>]*\/>/g, '').replace(/<path d="[^"]*" fill="none" stroke="#fff" stroke-width="11"[^>]*\/>/g, '').replace(/ (class|data-\w)="[^"]*"/g, ''), pick = a => a.filter(mine).map(clean).join('');
  const near = w => w.pts.some((p, i) => i && Math.max(p[0], w.pts[i - 1][0]) >= x0 && Math.min(p[0], w.pts[i - 1][0]) <= x1 && Math.max(p[1], w.pts[i - 1][1]) >= y0 && Math.min(p[1], w.pts[i - 1][1]) <= y1);
  return { wires: wires.filter(near).map(w => strand(w.net, w.pts, w.w, false)).join(''), parts: pick(leads) + pick(bodies), words: pick(labels),
    dots: [...joints.values()].filter(j => j.items.length && !skip.has(key(j.p)) && j.p[0] >= x0 && j.p[0] <= x1 && j.p[1] >= y0 && j.p[1] <= y1).map(j => tin(j.p[0], j.p[1], j.net === '0' ? 12 : 10.5)).join('') };
}
module.exports = { W, H, NETS, parts, wires, joints, check, render, strand, detail, plate, GR, LR, R2 };
