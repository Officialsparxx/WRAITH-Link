// The desk version next to the car version, cut from the checked wiring picture, and the whole setup in the car.
'use strict';
const assert = require('node:assert/strict');
const { rect, circ, path, text, mid, at, g, tin } = require('./art.cjs'), W = require('./wiring.cjs'), { plug, pinX } = require('./plug.cjs');
const Y = W.GR, J = W.R2, LINE = [1520, Y], GND = [1410, Y], X0 = 1186, Y0 = 796, Y1 = 1216, END = { desk: 1600, car: 2084 }, HI = '#ffd21f', soft = { f: '#4a6070' };
const num = (x, y, n, r = 22) => circ(x, y, r, '#17619f', '#fff', 4) + mid(x, y + r * .48, n, r * 1.42, { w: 700, f: '#fff' });
const black = (x, w) => rect(x, J - 13, w, 26, g('g-black'), 4, '#070f19', 1);
const joined = W => W.strand('T', [[1320, J], [1412, J]], 11, false) + black(1408, 28) + black(1436, 34) + path(`M1436 ${J - 12}V${J + 12}`, '#8b9aa4', 1.6);
const ghost = path(`M${GND[0] + 12} ${Y}H1428M1502 ${Y}H${LINE[0] - 12}`, '#7d8f9b', 3, 'none', 'stroke-dasharray="5 6"') + `<rect x="1428" y="${Y - 15}" width="74" height="30" rx="11" fill="#fff" stroke="#7d8f9b" stroke-width="3" stroke-dasharray="6 6"/>` + mid(1465, Y + 8, 'R12', 23, { w: 700, f: '#7d8f9b' });
const same = text(1222, 1016, 'The rest of the build', 25, soft) + text(1222, 1045, 'stays the same', 25, soft) + path('M1214 1020H1196M1203 1012L1195 1020L1203 1028', '#4a6070', 3);
const CX = 1852, CY = 1066, K = .86, px = n => CX + pinX(n) * K, TOP = CY - 92 * K, G = 866;
const carWires = W => W.strand('0', [GND, [GND[0], G], [px(5), G], [px(5), TOP + 6]]) + W.strand('LINE', [LINE, [px(2), Y], [px(2), TOP + 6]], 11, false);
const spot = (x, y, w, h) => rect(x, y, w, h, HI, 14);
const svg = (w, h, body, label, x = 0, y = 0) => `<svg viewBox="${x} ${y} ${w} ${h}" role="img" aria-label="${label}">${body}</svg>`;

function desk() {
  const d = W.detail(['D5', 'J1', 'R12'], [X0, Y0, END.desk, Y1]);
  return svg(END.desk - X0, Y1 - Y0, spot(1390, Y - 23, 150, 46) + spot(1334, J - 24, 146, 48) + d.wires + d.parts + d.dots + d.words + W.plate('0', 1262, Y) + W.plate('LINE', 1520, 822) + same + mid(1407, J + 58, 'apart for now', 25, soft), 'Desk version: resistor R12 sits between LINE and ground, and link J1 is apart', X0, Y0);
}
function car() {
  const d = W.detail(['D5'], [X0, Y0, END.desk, Y1]);
  return svg(END.car - X0, Y1 - Y0, spot(1390, Y - 23, 150, 46) + spot(1398, J - 24, 82, 48) + d.wires + carWires(W) + ghost + d.parts + joined(W) + d.dots + at(CX, CY, plug('tails', [2, 5]), 0, K) + W.plate('0', 1262, Y) + W.plate('LINE', 1628, Y) + W.plate('LINE', 1520, 822) + W.plate('0', 1700, G) +
    same + num(1465, Y - 49, 1) + num(1803, Y - 14, 2) + num(1439, J + 54, 3) + mid(1439, J - 62, 'J1', 28, { w: 700 }) + mid(1439, J - 35, 'joined', 25) + d.words + mid(CX, 1190, 'OBD plug, seen from its wire side', 25, soft), 'Car version: R12 is gone, LINE runs to OBD pin 2, ground runs to OBD pin 5, and link J1 is joined', X0, Y0);
}
function setup() {
  const k = .46, bx = 48, by = 46, S = (x, y) => [bx + (x - 30) * k, by + (y - 40) * k], [, ly] = S(0, Y), [, gy] = S(0, G), wall = 790, cx = 1150, cy = 600, q = .84, pin = n => cx + pinX(n) * q, top = cy - 92 * q + 6, [ux, uy] = S(1032, 161);
  const build = W.render('').replace(/<g class="t"[^>]*><rect [^>]*fill="#ffd21f"[^>]*\/>.*?<\/g>/g, '').replace(/<g class="[lpt]"[^>]*data-p="(?:R12|J1)"[^>]*>.*?<\/g>/g, '').replace(/ (class|data-\w)="[^"]*"/g, '').replace(/<(rect|path|circle)(?=[^>]*(?:width="30"|r="21"|rx="12"))[^>]*\/>/g, m => /fill="none" stroke-width="30"|^<circle[^>]*r="21"|^<rect x="[^"]*" y="[^"]*" width="[^"]*" height="[^"]*" rx="12"\/>/.test(m) ? '' : m);
  const cable = `M${ux} ${uy}H1120C1190 ${uy} 1190 236 1262 236`;
  const laptop = rect(1290, 24, 372, 212, '#22313d', 14, '#0d1720', 3) + rect(1306, 40, 340, 180, '#0f1b25', 5) + path('M1246 236H1706L1680 266H1272Z', '#0d1720', 3, '#33454f') + rect(1420, 104, 104, 52, 'none', 9, '#dfeaec', 5) + rect(1526, 120, 9, 20, '#dfeaec', 2) + rect(1429, 113, 76, 34, '#57b894', 4);
  return svg(2140, 720, rect(26, 26, wall - 26, 600, '#dfe5e6', 26) + rect(20, 20, wall - 26, 600, '#f6fafc', 26, '#8fa6b3', 5) + at(bx - 30 * k, by - 40 * k, build + carInside(), 0, k) +
    path(cable, '#fff', 20) + path(cable, '#33454f', 12) + rect(ux - 4, uy - 17, 46, 34, '#2b3a45', 5, '#0d1720', 2) + laptop + mid(1000, uy - 20, 'USB', 27, { w: 700 }) +
    W.strand('0', [[wall - 22, gy], [pin(5), gy], [pin(5), top]], 9) + W.strand('LINE', [[wall - 22, ly], [pin(2), ly], [pin(2), top]], 9) + rect(wall - 17, gy - 22, 22, ly - gy + 44, '#2b3a45', 6) + rect(wall - 17, uy - 17, 22, 34, '#2b3a45', 6) + at(cx, cy, plug('tails', [2, 5]), 0, q) +
    path('M1392 600H1456M1436 582L1458 600L1436 618', '#17619f', 9) + at(1752, 600, plug('socket', [2, 5]), 0, q) + num(36, 36, 4, 27) +
    text(1726, 120, 'Your laptop,', 30, { w: 700 }) + text(1726, 156, 'running on its battery', 30) + mid(cx, 712, 'Your OBD plug', 30, { w: 700 }) + mid(1752, 712, 'The car’s socket, under the dash', 30, { w: 700 }) + mid(400, 668, 'The same build, boxed up', 30, { w: 700 }), 'The whole setup in the car: the covered build runs from a laptop over USB, and two wires lead to the OBD plug');
}
// inside the box: the wires that replaced R12 run to the wall, and J1 is joined
const carInside = () => W.strand('0', [GND, [GND[0], G], [1604, G]]) + W.strand('LINE', [LINE, [1604, Y]], 11, false) + joined(W) + tin(...GND, 12) + tin(...LINE, 10.5) + tin(1320, J, 10.5);
const notes = [
  ['R12 comes off', 'On the desk it stands in for the car. Once the real car is there, it has to go.'],
  ['The OBD plug takes its place', 'It uses the same two joints. LINE goes to pin 2 and ground goes to pin 5. No other pin is used. Insulate 16, because it is always live.'],
  ['J1 isolates the sender', 'Open it for passive capture if fitted. A soldered D5 to R9 joint, shown here as a closed link, leaves the sender attached. No switching between messages.'],
  ['Everything gets covered', 'The car’s bare metal is ground. If LINE touched it, the car’s data line would be stuck until you unplugged.'],
];
const first = ['Check the finished adapter on the bench. Resolve any idle voltage or wiring issue. Use a secured, verified plug on a known VPW vehicle.', 'Battery laptop, engine off. Start the passive listener with the plug disconnected. Wait for LISTENING. Disconnect the plug before USB. Never transmit or flash.'];
function verify() { for (const [p, net] of [[LINE, 'LINE'], [GND, '0']]) { const j = W.joints.get(p.join(',')); assert.equal(j.net, net); assert(j.items.some(i => i.startsWith('R12.')), 'R12 has moved'); } }
module.exports = { desk, car, setup, notes, first, verify, num };
