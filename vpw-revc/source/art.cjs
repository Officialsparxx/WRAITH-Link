// Drawings of the real parts, seen from above. Adapted from the earlier Rev B component drawings.
'use strict';
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const rect = (x, y, w, h, f, rx = 0, s = '', sw = 1) => `<rect x="${x}" y="${y}" width="${w}" height="${h}"${rx ? ` rx="${rx}"` : ''} fill="${f}"${s ? ` stroke="${s}" stroke-width="${sw}"` : ''}/>`;
const circ = (x, y, r, f, s = '', sw = 1) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${f}"${s ? ` stroke="${s}" stroke-width="${sw}"` : ''}/>`;
const path = (d, s, w = 1, f = 'none', more = '') => `<path d="${d}" fill="${f}" stroke="${s}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"${more ? ' ' + more : ''}/>`;
const text = (x, y, t, size, o = {}) => `<text x="${x}" y="${y}" font-size="${size}" font-weight="${o.w || 500}" fill="${o.f || '#15293a'}"${o.a ? ` text-anchor="${o.a}"` : ''}${o.more ? ' ' + o.more : ''}>${esc(t)}</text>`;
const mid = (x, y, t, size, o = {}) => text(x, y, t, size, { ...o, a: 'middle' });
const at = (x, y, body, deg = 0, k = 1) => `<g transform="translate(${x} ${y})${deg ? ` rotate(${deg})` : ''}${k !== 1 ? ` scale(${k})` : ''}">${body}</g>`;
const grad = (id, stops, flat) => `<linearGradient id="${id}" x1="0" y1="0" x2="${flat ? 1 : 0}" y2="${flat ? 0 : 1}">${stops.map((s, i) => `<stop offset="${(i / (stops.length - 1)).toFixed(3)}" stop-color="${s}"/>`).join('')}</linearGradient>`;
const g = id => `url(#${id})`;

const gradients = [
  grad('g-tan', ['#b1743a', '#efd6a2', '#fff2c9', '#eccf97', '#b67d49']),
  grad('g-metal', ['#74868d', '#e7e8e2', '#ffffff', '#b3bfbe', '#6b7b89']),
  grad('g-leg', ['#7a8488', '#f5f6f4', '#bac4c9', '#808c90', '#c9d2d1'], true),
  grad('g-gold', ['#94661f', '#ffe697', '#ba7f18', '#ffe06b'], true),
  grad('g-black', ['#1b2632', '#4b5866', '#25313f', '#151f2b', '#0c131d']),
  grad('g-drop', ['#ffe04a', '#fab41a', '#e98d06']),
  grad('g-glass', ['#6d2a22', '#e4552f', '#ffa071', '#c03a26', '#581f1e']),
  grad('g-pcb', ['#1a63a0', '#1b6fb0', '#0e5590']),
  grad('g-trim', ['#4fabfb', '#0f7bdc', '#045cb2']),
  grad('g-esp', ['#26323c', '#131d28', '#222e37']),
  grad('g-can', ['#a3aeb1', '#e6e4d6', '#c4c6ba', '#dcddd3']),
  '<radialGradient id="g-tin" cx=".38" cy=".3" r=".72"><stop stop-color="#fff"/><stop offset=".4" stop-color="#e9f1f3"/><stop offset=".75" stop-color="#8ba1a9"/><stop offset="1" stop-color="#5f7480"/></radialGradient>',
].join('');

const BAND = { k: '#161c24', n: '#6b3518', r: '#bd2a1d', o: '#f07c17', y: '#ffd21c', v: '#7c3a96', b: '#2456b8', e: '#8b9298' };
const RES = { r10: 'nkk', r68: 'bek', r680: 'ben', r1k: 'nkr', r2k2: 'rrr', r4k7: 'yvr', r10k: 'nko', r22k: 'rro', r47k: 'yvo', r100k: 'nky' };
const resistor = code => path('M-32-10C-25-13-20-11-15-10H15Q26-14 32-10Q37-8 37 0T32 10Q26 14 15 10H-15Q-25 13-32 10Q-37 8-37 0T-32-10Z', '#8a6540', 1.4, g('g-tan')) +
  [...code].map((k, i) => rect([-28, -15.5, -3][i], i ? -10 : -11.3, 7.5, i ? 20 : 22.6, BAND[k], 1)).join('') + rect(20, -11.3, 6.5, 22.6, '#c1922f', 1) +
  path('M-29-5H30', '#fff', 2.6, 'none', 'opacity=".25"');

// Diodes: the band is always on the +x side, which is the cathode end.
const schottky = rect(-38, -15, 76, 30, g('g-black'), 5, '#070f19', 1.5) + rect(19, -15, 11, 30, g('g-metal'), 1) + mid(-9, 5, '1N5817', 14, { w: 700, f: '#e6edf4' });
const glass = rect(-30, -10, 60, 20, g('g-glass'), 6, '#6f241b', 1.5) + rect(13, -10.6, 9, 21.2, '#10161f', 1) + '<rect x="-26" y="-5.5" width="36" height="3" rx="1" fill="#fff6e4" opacity=".5"/>';
const capacitor = path('M-28 9Q-33-25-22-37Q-8-47 12-42Q32-40 29-7L28 10Q25 16 19 9Q0-3-18 9Q-29 17-28 9Z', '#b8760f', 1.7, g('g-drop')) + path('M-21-26Q-19-36-8-36', '#fff1a6', 3) + mid(0, -13, '104', 20, { w: 700, f: '#553406' });

// SOT-23. Leg tips sit at (0,-60) drain, (-36,60) gate and (36,60) source.
const fet = [[0, -62], [-36, 24], [36, 24]].map(([x, y]) => rect(x - 11, y, 22, 40, g('g-leg'), 3, '#56616d', 1.4)).join('') +
  rect(-62, -34, 124, 68, '#0c1520', 6, '#050c15', 1.8) + rect(-58, -31, 116, 59, '#2b3744', 4) + path('M-54-29H54', '#66737f', 2) + mid(0, 10, 'A09T', 29, { w: 500, f: '#b7bfc4' });

function usb(x) {
  let s = rect(0, 0, 62, 74, g('g-metal'), 7, '#8fa0a3', 2.5) + rect(5, 4, 52, 57, g('g-black'), 5);
  for (const k of [11, 38]) s += rect(k, 11, 13, 17, '#18242f', 2, '#8a969a', 2) + circ(k + 6.5, 45, 3.4, '#d3dedd');
  for (let i = 0; i < 9; i++) s += rect(9 + 5.1 * i, 74, 2.9, 8, g('g-gold'), 1);
  return at(x, -22, s);
}
const RIGHT = ['GND', '5Vin', '14', '13', '12', '11', '10', '9', '46', '3', '8', '18', '17', '16', '15', '7', '6', '5', '4', 'RST', '3V3', '3V3'];
const LEFT = ['GND', 'GND', '19', '20', '21', '47', '48', '45', '0', '35', '36', '37', '38', '39', '40', '41', '42', '2', '1', 'RX', 'TX', 'GND'];
const PITCH = 26, PIN0 = 22, PINX = 262; // right-hand header position inside the drawing
function esp() {
  let s = rect(6, 5, 284, 590, '#dfe5e6', 10) + rect(0, 0, 284, 590, g('g-esp'), 9, '#040f1b', 2) + usb(72) + usb(138);
  s += rect(92, 80, 32, 36, '#0a131e', 3, '#4b5865');
  for (const x of [82, 108, 134]) s += rect(x, 138, 13, 24, g('g-metal'), 2) + rect(x, 143, 13, 14, '#f3e9c6', 1);
  s += rect(168, 122, 46, 46, '#f6f8f1', 4, '#9b9b99', 2) + circ(191, 145, 17, '#d5dac9');
  s += rect(176, 214, 36, 62, '#0c131b', 2, '#34444d') + rect(160, 226, 16, 38, g('g-metal'), 1);
  for (let i = 0; i < 3; i++) s += rect(212, 220 + i * 19, 12, 11, g('g-metal'), 2);
  for (const [n, y] of [['BOOT', 222], ['RST', 278]]) s += rect(92, y, 40, 32, g('g-metal'), 4) + circ(112, y + 16, 12, '#18242f', '#43525a', 3) + mid(74, y + 21, n, 12, { w: 500, f: '#dfeaec' });
  s += rect(68, 348, 148, 288, '#141f29', 4, '#3c4a54', 2);
  for (let i = 0; i < 13; i++) for (const x of [64, 211]) s += rect(x, 360 + i * 15, 9, 8.5, g('g-metal'));
  s += rect(77, 358, 130, 194, g('g-can'), 6, '#b9beb3', 2) + circ(92, 374, 3.6, '#55696f') + mid(142, 442, 'ESP32-S3', 25, { w: 700, f: '#4b5653' }) + mid(142, 468, 'WROOM-1', 17, { f: '#5d655f' });
  s += path('M84 572v44h19v-30h19v30h19v-30h19v30h19v-30h19v30', '#4d5e59', 4);
  for (let i = 0; i < 22; i++) for (const [x, n, side] of [[22, LEFT[i], 1], [PINX, RIGHT[i], -1]]) {
    const y = PIN0 + PITCH * i, used = side < 0 && (i === 0 || i === 3 || i === 18);
    s += rect(x - 12, y - 12.4, 24, 24.8, '#ffd21f', 5, '#b98306', 1) + rect(x - 5, y - 5, 10, 10, g('g-gold'), 1, '#5f3f0f', 1);
    if (used) s += rect(x - (n.length > 2 ? 60 : 48), y - 13, n.length > 2 ? 44 : 32, 26, '#ffffff', 5) + mid(x - (n.length > 2 ? 38 : 32), y + 7.5, n, 21, { w: 700, f: '#0b1a28' });
    else s += text(x + side * 16, y + 4.5, n, 12.5, { f: '#e4eef2', a: side > 0 ? 'start' : 'end' });
  }
  return s;
}
const FLAT = { x0: 126, pitch: 40, y: 346 }, flatX = row => FLAT.x0 + FLAT.pitch * (21 - row);
function espFlat(used) {
  let s = rect(104, 68, 902, 312, '#dfe5e6', 12) + rect(98, 62, 902, 312, g('g-esp'), 11, '#040f1b', 2);
  s += rect(58, 128, 372, 160, '#141f29', 4, '#3c4a54', 2) + rect(150, 138, 262, 140, g('g-can'), 6, '#b9beb3', 2) + circ(396, 154, 4, '#55696f') + mid(281, 204, 'ESP32-S3', 34, { w: 700, f: '#4b5653' }) + mid(281, 236, 'WROOM-1', 22, { f: '#5d655f' });
  s += path('M136 146H78v22h42v22h-42v22h42v22h-42v22h42v20', '#4d5e59', 4);
  for (let i = 0; i < 15; i++) for (const y of [121, 285]) s += rect(150 + i * 17.5, y, 10, 10, g('g-metal'));
  for (const [n, x] of [['BOOT', 470], ['RST', 556]]) s += rect(x, 190, 50, 42, g('g-metal'), 5) + circ(x + 25, 211, 15, '#18242f', '#43525a', 3) + mid(x + 25, 178, n, 17, { f: '#dfeaec' });
  s += rect(660, 170, 60, 60, '#f6f8f1', 5, '#9b9b99', 2) + circ(690, 200, 22, '#d5dac9') + rect(780, 128, 44, 44, '#0a131e', 4, '#4b5865');
  for (const y of [204, 228, 252]) s += rect(780, y, 30, 16, g('g-metal'), 2) + rect(787, y, 16, 16, '#f3e9c6', 1);
  for (const y of [124, 212]) s += rect(934, y, 92, 74, g('g-metal'), 8, '#8fa0a3', 2.5) + rect(948, y + 6, 72, 62, g('g-black'), 6) + rect(990, y + 13, 20, 15, '#18242f', 2, '#8a969a', 2) + rect(990, y + 46, 20, 15, '#18242f', 2, '#8a969a', 2);
  s += mid(894, 212, 'USB', 22, { w: 700, f: '#dfeaec' });
  for (let i = 0; i < 22; i++) {
    const x = flatX(i);
    s += rect(x - 17, 70, 34, 34, '#ffd21f', 6, '#b98306', 1) + rect(x - 6, 81, 12, 12, g('g-gold'), 1, '#5f3f0f', 1) + rect(x - 17, FLAT.y - 17, 34, 34, '#ffd21f', 6, '#b98306', 1) + rect(x - 6, FLAT.y - 6, 12, 12, g('g-gold'), 1, '#5f3f0f', 1);
    if (used.includes(i)) { const w = RIGHT[i].length > 2 ? 50 : 34; s += rect(x - w / 2 + (i === 21 ? -5 : i === 20 ? 5 : 0), 292, w - (i > 19 ? 10 : 0), 30, '#fff', 5) + mid(x + (i === 21 ? -10 : i === 20 ? 0 : 0), 315, RIGHT[i], i > 19 ? 20 : 24, { w: 700, f: '#0b1a28' }); }
    else s += mid(x, 314, RIGHT[i], RIGHT[i].length > 3 ? 14.5 : 16, { f: '#e4eef2' });
  }
  return s;
}
function boost(id, volts) { // HW-045 module, 340 x 160, output pads on the left as photographed
  let s = rect(4, 6, 340, 160, '#cfdadd', 15) + rect(0, 0, 340, 160, g('g-pcb'), 15, '#0a4475', 2);
  for (const [x, y] of [[30, 43], [30, 119], [310, 43], [310, 119]]) s += rect(x - 24, y - 17, 48, 34, '#0e2740', 3, '#3a89ba', 2);
  for (const [x, y, n] of [[8, 21, 'VOUT+'], [8, 86, 'HW-045'], [8, 153, 'VOUT−']]) s += text(x, y, n, 16, { w: 700, f: '#eef9ff' });
  for (const [y, n] of [[21, 'VIN+'], [153, 'VIN−']]) s += text(332, y, n, 16, { w: 700, f: '#eef9ff', a: 'end' });
  s += rect(90, 7, 78, 26, g('g-metal'), 2) + rect(103, 6, 52, 27, g('g-black'), 3) + rect(106, 6, 6, 27, '#a9b1b2') + mid(133, 24, 'SS34', 12, { f: '#e8eef4' });
  s += rect(72, 38, 112, 114, '#0e4e92', 3, '#d8eefd', 1.8) + rect(75, 34, 106, 104, g('g-trim'), 4) + rect(77, 126, 102, 24, '#0d5fb0', 4) + circ(92, 138, 11, g('g-gold'), '#8f681a', 1.4) + path('M85 143 99 133', '#6f4d10', 3.6);
  s += rect(190, 5, 92, 94, g('g-black'), 17, '#17232f', 2) + circ(236, 52, 38, '#434d55', '#0f151c', 4) + mid(236, 62, '220', 30, { w: 700, f: '#0d141a' });
  for (const x of [190, 266]) s += rect(x, 110, 16, 40, g('g-metal'), 2) + rect(x, 118, 16, 24, '#b79877', 1);
  s += rect(224, 114, 24, 32, '#0a131e', 3, '#4b5865');
  if (id) s += rect(80, 44, 96, 72, '#ffffff', 4, '#b9c6cc', 1) + mid(128, 72, id, 25, { w: 700 }) + mid(128, 103, volts, 27, { w: 700, f: '#b4243b' });
  return s;
}
const supply = rect(0, 0, 124, 62, '#eef2f4', 9, '#8fa2ad', 2) + mid(62, 22, '5 V supply', 21, { w: 700 });
const posts = circ(42, 44, 12, '#e1452f', '#8d2517', 1.5) + circ(86, 44, 12, '#26323c', '#0c141a', 1.5) + mid(42, 51.5, '+', 23, { w: 700, f: '#fff' }) + mid(86, 51, '−', 23, { w: 700, f: '#fff' });

const symbols = '<defs>' + gradients + Object.entries(RES).map(([k, v]) => `<g id="${k}">${resistor(v)}</g>`).join('') + `<g id="espflat">${espFlat([0, 6, 7, 14, 17, 20, 21])}</g>` +
  `<g id="d5817">${schottky}</g><g id="d4148">${glass}</g><g id="c104">${capacitor}</g><g id="fet">${fet}</g><g id="esp">${esp()}</g><g id="supply">${supply}</g><g id="posts">${posts}</g><g id="boost">${boost()}</g></defs>`;
const use = (id, x, y, deg = 0, k = 1) => `<use href="#${id}" transform="translate(${x} ${y})${deg ? ` rotate(${deg})` : ''}${k !== 1 ? ` scale(${k})` : ''}"/>`;
const tin = (x, y, r = 10) => circ(x, y, r + 1.5, '#fff', '#2d4456', 2.6) + circ(x, y, r - 1, g('g-tin')) + circ((x - r * .22).toFixed(1), (y - r * .26).toFixed(1), (r * .24).toFixed(1), '#fff');
const lead = pts => { const d = 'M' + pts.map(p => p.join(' ')).join('L'); return path(d, '#fff', 11) + path(d, '#546877', 6.8) + path(d, '#cad3d3', 4.8) + path(d, '#f8f9f9', 1.7); };
const housing = (x, y, dir, color) => rect(dir > 0 ? x : x - 54, y - 12, 54, 24, g('g-black'), 4, '#070f19', 1) + rect(dir > 0 ? x + 40 : x - 54, y - 11, 14, 22, color, 1);
module.exports = { flatX, FLAT, esc, rect, circ, path, text, mid, at, g, symbols, use, tin, lead, housing, boost, RIGHT, PITCH, PIN0, PINX };
