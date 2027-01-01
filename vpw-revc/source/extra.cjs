// Everything around the circuit: why it is safe on the line, the key, the plug and the transistor close-up.
'use strict';
const { rect, path, text, mid, at, use, tin, lead } = require('./art.cjs'), { NETS, LR } = require('./wiring.cjs'), { plug, pinX } = require('./plug.cjs');
const LEGS = { D: { Q1: 'NF', Q2: 'NP', Q3: 'K' }, G: { Q1: 'F', Q2: 'K', Q3: 'SEND' }, S: { Q1: 'VIN', Q2: 'H', Q3: '0' } }; // checked in build.cjs
const SHORT = { NF: 'R6', NP: 'R7', K: 'K', F: 'F', SEND: 'SEND', VIN: 'VIN+', H: 'D5', 0: 'ground' };
const soft = { f: '#4a6070' };
function why() {
  return `<g data-s="0">` + text(1074, 62, 'How the transmitter releases the line', 34, { w: 700 }) + ['The ESP pulses GPIO5 and GPIO15 to power the transmitter during a desk test.', 'The passive listener holds both pins low. The release time depends on the circuit', 'and stored charge. A short or wiring fault can still interfere with the vehicle.', 'Disconnect the vehicle plug before removing USB power.'].map((t, i) => text(1074, 102 + i * 31, t, 25.5)).join('') + '</g>';
}
function key() {
  const y = 282, x = 1036, w = (d, c) => path(d, '#fff', 20) + path(d, '#13212d', 12.5) + path(d, c, 10), two = (a, l, m) => text(x + a, y - 5, l, 25) + text(x + a, y + 23, m, 25);
  return `<g data-s="0">` + path(`M1074 ${y - 58}H2106`, '#d3dde1', 2) + lead([[x + 40, y], [x + 110, y]]) + lead([[x + 75, y], [x + 75, y + 32]]) + tin(x + 75, y, 11) + two(126, 'Dot: solder every', 'lead that meets here') +
    w(`M${x + 420} ${y - 34}V${y + 34}`, NETS[0][1]) + w(`M${x + 386} ${y}H${x + 454}`, NETS.K[1]) + two(472, 'No dot: the wires', 'only pass over') +
    w(`M${x + 706} ${y}H${x + 796}`, NETS.LINE[1]) + rect(x + 718, y - 17, 66, 34, NETS.LINE[1], 9, '#fff', 3) + mid(x + 751, y + 8.5, 'LINE', 25, { w: 700, f: '#fff' }) + two(812, 'Same name,', 'same joint') + '</g>';
}
function later() {
  const cx = 1852, cy = 612, k = .86, px = n => cx + pinX(n) * k, top = cy - 90 * k, dash = (d, c) => path(d, '#fff', 13) + path(d, c, 6, 'none', 'stroke-dasharray="3 13"');
  return `<g data-s="0">` + at(cx, cy, plug('tails', [2, 5]), 0, k) + dash(`M1548 ${LR}H${px(2)}V${top}`, NETS.LINE[1]) + dash(`M1098 402H${px(5)}V${top}`, NETS[0][1]) +
    mid(cx, 730, 'Your OBD plug from its wire side, wide edge up', 24, soft) + mid(cx, 764, 'Only pins 2 and 5, and only after the desk tests', 26, { w: 700, f: '#a62d17' }) + mid(cx, 794, 'Pin 16, the car’s battery, is never used. Insulate it.', 24) + '</g>';
}
function closeup() {
  const x = 1852, y = 1030, k = 1.55, pill = (px, py, q, net) => { const w = SHORT[net].length * 12 + 74; return rect(px, py, w, 33, NETS[net][1], 9) + mid(px + w / 2, py + 24.5, `${q} → ${SHORT[net]}`, 24, { w: 700, f: net === 'VIN' ? '#1b1400' : '#fff' }); };
  const stack = (px, py, leg) => Object.entries(LEGS[leg]).map(([q, n], i) => pill(px, py + i * 39, q, n)).join(''), leg = (tx, ty, dx, dy) => path(`M${tx} ${ty}L${tx + dx} ${ty + dy}`, '#546877', 9) + path(`M${tx} ${ty}L${tx + dx} ${ty + dy}`, '#dfe6e6', 5);
  return `<g data-s="1">` + path('M1596 836H2108', '#d3dde1', 2) + text(1596, 880, 'The transistors up close', 30, { w: 700 }) + text(1596, 911, '3 mm wide in real life.', 24, soft) + text(1596, 939, 'Turn A09T upright.', 24, soft) +
    leg(x, y - 93, 0, -26) + leg(x - 56, y + 93, -40, 26) + leg(x + 56, y + 93, 40, 26) + use('fet', x, y, 0, k) + tin(x, y - 93, 13) + tin(x - 56, y + 93, 13) + tin(x + 56, y + 93, 13) +
    text(1980, 878, 'Top leg', 25, { w: 700 }) + stack(1980, 890, 'D') + text(1596, 1062, 'Lower left', 25, { w: 700 }) + stack(1596, 1076, 'G') + text(1976, 1062, 'Lower right', 25, { w: 700 }) + stack(1976, 1076, 'S') + '</g>';
}
module.exports = { LEGS, SHORT, all: () => why() + key() + later() + closeup() };
