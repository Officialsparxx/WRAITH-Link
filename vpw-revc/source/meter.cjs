// Where to put the meter while only 3V3 and GND are connected, and what it should read. The readings come from the simulation in ../simulation.
'use strict';
const assert = require('node:assert/strict');
const { rect, circ, path, text, mid, tin } = require('./art.cjs'), W = require('./wiring.cjs'), { num } = require('./compare.cjs');
const pin = l => W.parts.get(l.slice(0, l.indexOf('.'))).pins[l.slice(l.indexOf('.') + 1)];
const SPOTS = [['U2.3V3a', '3V3', 62, 402], ['R6.2', 'NF', 64, 756], ['U1.VIN+', 'VIN', 226, 1178], ['U1.VOUT+', 'OUT', 642, 1178], ['D3.K', 'PUMP', 526, 684]]; // lead, its net, where the number goes
const SHOW = ['U2', 'R6', 'Q1', 'U1', 'R3', 'R4', 'D1', 'D2', 'D3', '3V3', 'NF', 'VIN', 'F', '0', 'PUMP'], GREEN = '#12994a', soft = { f: '#4a6070' };
const cable = (c, d) => path(d, '#fff', 20) + path(d, '#13212d', 12.5) + path(d, c, 10) + path(d, '#fff', 2.4, 'none', 'opacity=".35"');
// the same drawing with everything else faded, and without the 3V3 wires, which picture() draws in the colors of the real ones
const scene = () => W.render('').replace(/<g class="n" data-n="3V3">.*?<\/g><\/g>/, '').replace(/<g class="j" data-n="3V3"[^>]*>.*?<\/g>/g, '').replace(/<(rect|path|circle) class="halo"[^>]*\/>/g, '').replace(/<g class="t"[^>]*data-p="(?:U1|R13)"[^>]*>.*?<\/g>/g, '').replace(/<g class="b"[^>]*data-n="3V3"[^>]*>.*?<\/g><\/g>|<g class="b"[^>]*data-n="3V3"[^>]*>.*?<\/g>/g, '')
  .replace(/<g class="\w"([^>]*)>/g, (_, a) => { const id = (/data-[pn]="([^"]+)"/.exec(a) || [])[1]; return !id || SHOW.includes(id) ? '<g>' : '<g opacity=".2">'; }).replace(/ class="k"| data-\w="[^"]*"/g, '');
function picture() {
  const [hx, hy] = pin('U2.3V3a'), [gx] = pin('U2.3V3b'), top = pin('R6.1'), d1 = pin('D1.A'), vin = pin('U1.VIN+');
  const jump = `M${top[0]} ${top[1]}H28Q14 ${top[1]} 14 ${top[1] + 14}V1204Q14 1218 28 1218H${vin[0] - 14}Q${vin[0]} 1218 ${vin[0]} 1204V${vin[1]}`;
  const lines = SPOTS.map(([l, , x, y]) => path(`M${x} ${y}L${pin(l).join(' ')}`, '#fff', 11) + path(`M${x} ${y}L${pin(l).join(' ')}`, '#17619f', 5)).join('');
  return `<svg viewBox="-14 286 800 950" role="img" aria-label="The part of the circuit to measure, with five numbered points for the red probe, and a temporary green wire from the top of R6 to VIN plus">` + scene() +
    cable('#f2f5f6', `M${hx} ${hy + 18}V${top[1]}`) + cable('#9aa6ae', `M${gx} ${hy + 18}V${d1[1]}`) + text(110, 520, 'white', 23, { ...soft, a: 'end' }) + text(110, 546, 'wire', 23, { ...soft, a: 'end' }) + text(184, 574, 'gray', 23, soft) + text(184, 600, 'wire', 23, soft) +
    text(280, 989, 'VIN−', 23, { ...soft, a: 'middle' }) + text(572, 989, 'VOUT−', 23, { ...soft, a: 'middle' }) + text(300, 1194, 'VIN+', 23, soft) + text(560, 1194, 'VOUT+', 23, { ...soft, a: 'middle' }) +
    cable(GREEN, jump) + tin(...top, 10.5) + tin(...d1, 10.5) + lines + SPOTS.map(([l]) => circ(...pin(l), 8, '#17619f', '#fff', 3)).join('') + SPOTS.map(([, , x, y], i) => num(x, y, i + 1, 24)).join('') +
    path('M340 982V950', '#111a21', 6) + circ(340, 988, 20, '#111a21', '#fff', 4) + rect(331, 985.5, 18, 5, '#fff', 1) + text(368, 996, 'black probe', 24, { w: 700 }) + '</svg>';
}
const rows = [ // what to touch, as built, with the green wire
  ['ESP 3V3 pin', '3.2 to 3.4 V', 'No change'], ['R6, lower end', 'Same as the 3V3 pin', 'No change'], ['VIN+', 'About 1 V or less', 'Same as the 3V3 pin'], ['VOUT+', 'About 1 V or less', 'Just under the 3V3 pin. 9.5 V once the screw is set'], ['PUMP', 'About 0.4 V less than the 3V3 pin', 'No change'],
];
const notes = [
  ['Spot 1 is under 3 V', 'Unplug USB before removing the white and gray wires. Retest the board alone. Back to 3.3 V? Something in the circuit is dragging it down. Still low? Try another USB cable and port.'],
  ['Spot 2 is well below spot 1', 'Too much current is going through R6. Unplug USB. Check that R6 is 10 Ω (brown, black, black) and that nothing joins VIN+ to ground. If both are fine, suspect the blue board.'],
  ['Spot 3 is near 1.5 V as built', 'Check that R4’s lower leg is really soldered to ground. With that leg loose, Q1 opens partway. Then look for solder joining two of Q1’s legs.'],
];
const green = 'The green jumper bypasses R6 and Q1 for initial setup only. Keep R7 off VOUT+ until it reads 9.5 V. Unplug USB before removing the jumper. Never leave it installed.';
function verify() { const at = (l, net) => assert.equal(W.joints.get(pin(l).join(',')).net, net, l); SPOTS.forEach(([l, net]) => at(l, net)); at('R6.1', '3V3'); at('R4.2', '0'); }
module.exports = { picture, rows, notes, green, verify };
