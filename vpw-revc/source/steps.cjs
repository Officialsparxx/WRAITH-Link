// Build order for Rev C. verify() proves the lines cover the whole simulated wiring list.
'use strict';
const assert = require('node:assert/strict');
const { parts } = require('./wiring.cjs');
const steps = [
  { title: 'Wire the three transistors', box: [1584, 838, 548, 372], text: 'The legs are as thin as paper, and a wire that moves will tear them off. Fix the wires to a card first and add the transistor last.', how: 5, legs: ['Q1', 'Q2', 'Q3'],
    notes: ['Lay one on its back and left and right swap. Always work with the A09T print facing you.', 'Joint broke? Let it cool, add a touch of fresh solder, reheat once and hold still. If a leg is loose at the black body, use another transistor.'] },
  { title: 'Build the pump', box: [196, 396, 580, 590], text: 'Start with one long, thick wire for ground. Then set three black diodes in a row.',
    lines: [['P1', ['R1.2', 'C1.1']], ['A', ['C1.2', 'D1.K', 'D2.A']], ['P2', ['R2.2', 'C2.1']], ['B', ['C2.2', 'D2.K', 'D3.A']], ['PUMP', ['D3.K', 'C3.1']], ['0', ['C3.2']]],
    notes: ['All three silver bands point right.'] },
  { title: 'Build the release switch', box: [130, 360, 970, 620], text: 'Q3 is what lets go of the data line.',
    lines: [['PUMP', ['R5.1', 'D4.A']], ['SEND', ['R5.2', 'Q3.G']], ['VF', ['D4.K', 'R8.1']], ['K', ['R8.2', 'Q3.D']], ['0', ['Q3.S']], ['SEND', ['R13.1'], 'the SEND joint', 1], ['3V3', ['R13.2'], 'D1 plain end', 1]], notes: ['D4’s silver band points right too.'] },
  { title: 'Add the power switch and blue board', box: [30, 560, 730, 650], power: true, text: 'Set the blue board before you build it in. Use temporary wires to join the ESP’s 3V3 to VIN+ and GND to VIN−, so your hands are free. Then turn the brass screw until VOUT reads about 9.5 V.',
    lines: [['PUMP', ['R3.1']], ['F', ['R3.2', 'R4.1', 'Q1.G']], ['NF', ['R6.2', 'Q1.D']], ['VIN', ['Q1.S', 'U1.VIN+']], ['0', ['R4.2', 'U1.VIN-', 'U1.VOUT-']]],
    table: [['Black probe on ground, no program yet', 'Should read'], ['ESP 3V3 pin', '3.2 to 3.4 V'], ['R6, both ends', 'Same as 3V3'], ['PUMP', 'About 2.9 V'], ['VIN+ as built', 'About 1 V or less'], ['VIN+ fed straight from 3V3', 'Same as 3V3'], ['VOUT+ once the screw is set', '9.5 V']],
    notes: ['Stuck near 3 V? That is normal at first. It can take 10 or more full turns before the voltage moves, then it climbs about 1 V per turn. Counterclockwise is usually up. If 30 turns do nothing, go 30 the other way.',
      'Already built in? Q1 keeps the blue board off until the ESP program runs. For initial setup only, disconnect USB and isolate R7 before fitting the temporary 3V3 to VIN+ jumper. It bypasses R6 and Q1. Disconnect USB and remove it after adjustment. Never leave it installed.',
      'VIN+ near 1.5 V without that wire? Check that R4’s lower end is really soldered to ground.',
      'Is the 3V3 pin itself under 3 V? Remove USB power, disconnect the circuit and retest the ESP alone. If it comes back up, something in the circuit is dragging it down. If not, try another USB cable and port.',
      'No meter yet? Leave the blue board out and carry on. Nothing else depends on it.', 'Anywhere from 9 to 10 V is fine. Once VOUT+ is joined to R7, never go over 12 V. That can damage Q2.', 'The board sits with its print upside down here. Go by the pad names.'] },
  { title: 'Build the output', box: [540, 968, 960, 244], text: 'D5 is the only glass diode in the circuit.',
    lines: [['OUT', ['U1.VOUT+', 'R7.1']], ['NP', ['R7.2', 'Q2.D']], ['K', ['Q2.G']], ['H', ['Q2.S', 'D5.A']], ['T', ['D5.K', 'J1.1']]], notes: ['Blue board not set yet? Do every other joint first and leave VOUT+ to R7 for last. Insulate the loose end. Unplug USB before changing wires.', 'D5’s black band points right, toward the link.'] },
  { title: 'Build the listener', box: [1050, 418, 540, 740], text: 'This divider scales LINE for GPIO10. Wiring faults or a wrongly configured pin can load the line.',
    lines: [['LINE', ['J1.2', 'R9.1', 'R12.1']], ['M', ['R9.2', 'R10.1']], ['LISTEN', ['R10.2', 'R14.1']], ['0', ['R11.2', 'R12.2']], ['LOW', ['R14.2', 'R11.1'], '', 1]],
    notes: ['Already joined R11 straight to R10? Cut between them and put R14 in the gap.', 'Leave the two halves of J1 apart for now.', 'R12 comes off later, so tack it on lightly. In the car, the OBD plug takes its place.'] },
  { title: 'Look it over', box: [30, 380, 1560, 840], text: 'Nothing is powered yet, so mistakes are free to fix.',
    after: ['Every silver band points right, and so does D5’s black one.', 'A09T reads upright on all three transistors.', 'No solder bridges a transistor’s legs.', 'J1 is apart.', 'With a meter on beep: ground should not beep to 3V3, PUMP, VOUT+ or LINE.'] },
  { title: 'Connect the ESP', box: [40, 40, 1110, 720], text: 'Do this with USB unplugged.',
    lines: [['3V3', ['U2.3V3a', 'R6.1']], ['3V3', ['U2.3V3b', 'D1.A']], ['PIN5', ['U2.5', 'R1.1']], ['PIN15', ['U2.15', 'R2.1']], ['SEND', ['U2.9'], 'the SEND joint'], ['LISTEN', ['U2.10'], 'the LISTEN joint'], ['0', ['U2.GND'], 'the ground wire']],
    notes: ['Leave the 5Vin pin empty.', 'Use the Rev C desk tool only on an isolated bench. The passive listener is a separate RAM program. Never assume an unknown program in flash leaves the pins idle.'] },
];
const POS = { D: ['drain', 'top leg'], G: ['gate', 'lower left leg'], S: ['source', 'lower right leg'] };
function end(id, pin) {
  const p = parts.get(id), [x, y] = p.pins[pin];
  if (id[0] === 'Q') return POS[pin][0]; if (id === 'U2') return pin.startsWith('3V3') ? '3V3' : pin === 'GND' ? 'GND' : 'pin ' + pin; if (id === 'U1') return pin.replace('-', '−'); if (id === 'J1') return pin === '1' ? 'plug half' : 'socket half'; if (id[0] === 'D') return pin === 'K' ? 'banded end' : 'plain end';
  const o = Object.entries(p.pins).find(([k]) => k !== pin)[1], n = id[0] === 'C' ? 'leg' : 'end'; return (x < o[0] ? 'left ' : x > o[0] ? 'right ' : y < o[1] ? (n === 'leg' ? 'upper ' : 'top ') : (n === 'leg' ? 'lower ' : 'bottom ')) + n;
}
const say = l => { const i = l.indexOf('.'), id = l.slice(0, i), pin = l.slice(i + 1); return id === 'J1' ? `${end(id, pin)} of J1` : id === 'U2' ? `ESP ${end(id, pin)}` : id === 'U1' ? `blue board ${end(id, pin)}` : `${id} ${end(id, pin)}${id[0] === 'Q' ? ' wire' : ''}`; };
const sentence = (leads, extra) => { const s = [...leads.map(say), ...(extra ? [extra] : [])].join(', '); return s[0].toUpperCase() + s.slice(1); };
function verify(joints) {
  const net = new Map(); for (const j of joints.values()) for (const i of j.items) net.set(i, j.net); const seen = new Map();
  steps.forEach((s, n) => (s.lines || []).forEach(([k, ls]) => ls.forEach(l => { assert.equal(net.get(l), k, `step ${n + 1}: ${l} is on ${net.get(l)}, not ${k}`); assert(!seen.has(l), l + ' twice'); seen.set(l, n + 1); })));
  assert.deepEqual([...seen.keys()].sort(), [...net.keys()].sort(), 'a lead is missing from the steps'); return seen.size;
}
module.exports = { steps, end, say, sentence, verify, POS };
