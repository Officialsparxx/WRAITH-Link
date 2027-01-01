// How to solder the three AO3400s by hand: wires fixed to a card first, transistor last, then glue.
// Shape from the maker's SOT23 outline (PO-00001): body 2.9 x 1.6 mm, legs 0.4 mm wide and 0.13 mm thick, lower two 1.9 mm apart.
'use strict';
const { rect, path, text, mid, at, g, use, tin } = require('./art.cjs'), { NETS } = require('./wiring.cjs'), { LEGS, SHORT } = require('./extra.cjs');
const W = 600, H = 520, X = 300, Y = 262, K = 1.35, GX = 36 * K, INK = { w: 700, f: '#1b4fa0' }, note = (x, y, t, a) => text(x, y, t, 27, { f: '#33495a', a });
const TOP = 222, LOW = 302; // where the bare wires stop, just under the legs

const sheet = rect(0, 0, W, H, '#edf4f9', 18), card = rect(100, 68, 408, 400, '#cdd8de', 8) + rect(96, 62, 408, 400, '#e7cfa4', 8, '#b8965f', 2) + path('M104 74H496', '#f6e7c8', 3);
const bare = (x, y, h) => rect(x - 16, y, 32, h, g('g-leg'), 3, '#5d6a74', 1.4);
const wires = bare(X, -12, TOP + 12) + bare(X - GX, LOW, H - LOW + 12) + bare(X + GX, LOW, H - LOW + 12);
const strip = (x, y, w) => { let d = `M${x} ${y}H${x + w}`; for (let i = 0; i < 4; i++) d += `l${i % 2 ? 7 : -7} 10`; d += `H${x}`; for (let i = 0; i < 4; i++) d += `l${i % 2 ? -7 : 7} -10`; return `<path d="${d}Z" fill="#fbf3cf" fill-opacity=".87" stroke="#c9b676" stroke-width="1.6" stroke-linejoin="round"/>`; };
const tape = strip(212, 88, 176) + strip(166, 394, 268);
const blob = (x, y) => `<ellipse cx="${x}" cy="${y}" rx="19" ry="25" fill="${g('g-tin')}" stroke="#5f7480" stroke-width="1.4"/>` + path(`M${x - 8} ${y - 10}q4-7 10-7`, '#fff', 3.4);
const grip = (x, y) => `<ellipse cx="${x}" cy="${y}" rx="20" ry="15" fill="${g('g-tin')}" stroke="#5f7480" stroke-width="1.4"/>` + path(`M${x - 8} ${y - 5}q4-5 10-5`, '#fff', 3);
const bumps = blob(X, 194) + blob(X - GX, 331) + blob(X + GX, 331), part = use('fet', X, Y, 0, K);
const iron = (x, y, deg) => at(x, y, path('M0-9 34-17 92-24V24L34 17 0 9Z', '#55646d', 1.6, g('g-metal')) + path('M2-4 34-9', '#fff', 2.4) + rect(92, -31, 74, 62, g('g-metal'), 5, '#55646d', 1.6) + rect(166, -38, 300, 76, g('g-trim'), 12, '#034a8c', 2), deg);
const pick = (x, y) => at(x, y, path('M0 0 70-9H430V9H70Z', '#98712f', 1.5, '#dcb876') + path('M70-4H430', '#f3deb0', 2.4), 198);
const order = (x, y, t) => rect(x - 31, y - 20, 62, 40, '#17619f', 10, '#fff', 3) + mid(x, y + 9.5, t, 27, { w: 700, f: '#fff' });
const glue = `<path d="M300 140C356 136 404 166 416 226 428 292 410 352 372 378 330 394 270 394 228 378 190 352 172 292 184 226 196 166 244 136 300 140Z" fill="#fffdf2" fill-opacity=".6" stroke="#b9b08c" stroke-width="2.4"/>` + path('M214 226Q226 176 272 162', '#fff', 8, 'none', 'opacity=".9"') + path('M210 262V250', '#fff', 8, 'none', 'opacity=".9"');

const ruler = at(X, Y, [[0, -62], [-36, 24], [36, 24]].map(([x, y]) => `<rect x="${x - 11}" y="${y}" width="22" height="40" rx="3" fill="#2b3744" fill-opacity=".16" stroke="#15293a" stroke-width="2" stroke-dasharray="6 4"/>`).join('') + '<rect x="-62" y="-34" width="124" height="68" rx="6" fill="#2b3744" fill-opacity=".16" stroke="#15293a" stroke-width="2" stroke-dasharray="6 4"/>', 0, K);
const gap = path(`M${X - GX} 370V386M${X + GX} 370V386M${X - GX + 2} 378H${X + GX - 2}`, '#15293a', 2.6);

// Three finished cards. Each far end carries the wire color and the name used in the wiring picture.
function done(q, x) {
  const y = 226, k = .4, far = { D: [x, y - 112], G: [x - GX * k, y + 112], S: [x + GX * k, y + 112] }, pill = { D: [x, 54], G: [x - 42, 418], S: [x + 42, 466] };
  const run = Object.keys(far).map(l => { const n = LEGS[l][q], [a, b] = far[l], [c, d] = pill[l], line = `M${a} ${b}C${a} ${(b + d) / 2} ${c} ${(b + d) / 2} ${c} ${d}`; return path(line, '#13212d', 11) + path(line, NETS[n][1], 8.6); }).join('');
  const names = Object.keys(far).map(l => { const n = LEGS[l][q], [c, d] = pill[l], w = SHORT[n].length * 13 + 24; return `<g data-leg="${q}.${l}" data-net="${n}">${rect(c - w / 2, d - 19, w, 38, NETS[n][1], 9, '#fff', 3)}${mid(c, d + 9, SHORT[n], 26, { w: 700, f: n === 'VIN' ? '#1b1400' : '#fff' })}</g>`; }).join('');
  const mini = rect(-81, -80, 162, 160, '#e7cfa4', 6, '#b8965f', 1.6) + bare(0, -112 / k, 95 / k).replace(/^/, `<g transform="scale(${k})">`) + bare(-GX, 40, 240) + bare(GX, 40, 240) + use('fet', 0, 0, 0, K) + `<g transform="translate(${-X} ${-Y})">${glue}</g></g>`;
  return run + at(x, y, mini) + Object.values(far).map(([a, b]) => tin(a, b, 9)).join('') + names + text(x - 72, y - 50, q, 30, INK) + text(x + 18, y - 54, 'D', 25, INK) + text(x - 45, y + 72, 'G', 25, { ...INK, a: 'middle' }) + text(x + 45, y + 72, 'S', 25, { ...INK, a: 'middle' });
}

const panels = [
  ['Tape three bare wires to a card', 'Use thin legs cut off resistors, about an inch each. Let half hang past the card. Line the ends up under the transistor’s legs, then lift it away.',
    sheet + card + wires + tape + ruler + gap + note(330, 44, 'bare wire') + note(370, 387, '2 mm apart') + note(108, 112, 'stiff card') + note(398, 106, 'masking') + note(398, 133, 'tape')],
  ['Put solder on each end', 'A small, shiny bump is plenty. Touch the iron to the wire, then feed solder in from the other side. Let it cool.',
    sheet + card + wires + tape + bumps + path('M-10 250C90 262 190 236 282 206', '#5f6e77', 11) + path('M-10 250C90 262 190 236 282 206', '#dfe6e9', 6.5) + iron(319, 186, -14) + note(112, 222, 'solder')],
  ['Set the transistor on top', 'A09T facing you and readable. Hold the black body down with a toothpick.',
    sheet + card + wires + tape + bumps + part + pick(284, 241) + note(112, 160, 'toothpick')],
  ['Heat the wire beside each leg', 'Keep it there about a second, until the solder grabs the leg. Hold still until it sets, then do the next one.',
    sheet + card + wires + tape + bumps + part + grip(X, 181) + iron(319, 168, -24) + pick(284, 241) + order(238, 178, '1st') + order(X + GX + 58, 338, '2nd') + order(X - GX - 58, 338, '3rd')],
  ['Label it, then glue over it', 'First check that no solder joins the lower two wires. Cover the part and the wire ends with hot glue or epoxy. It stays on the card.',
    sheet + card + wires + tape + bumps + part + grip(X, 181) + grip(X - GX, 345) + grip(X + GX, 345) + glue + text(118, 128, 'Q1', 46, INK) + text(338, 120, 'D', 33, INK) + text(194, 426, 'G', 33, INK) + text(384, 426, 'S', 33, INK)],
  ['Solder only to the far ends', 'The glue takes the pulling now, so the tiny legs never move again. Colors match the wiring picture.',
    sheet + done('Q1', 104) + done('Q2', 300) + done('Q3', 496)],
].map(([title, words, art], i) => ({ title, words, svg: `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${title}"><defs><clipPath id="sp${i}"><rect width="${W}" height="${H}" rx="18"/></clipPath></defs><g clip-path="url(#sp${i})">${art}</g></svg>` }));
const tips = [['Joint broke again?', 'Let it cool, add a touch of fresh solder, reheat once and hold still.'], ['Leg loose at the black body?', 'That one is finished. Use another.'], ['Hard to see?', 'Your phone’s camera, zoomed in, makes a good magnifier.']];
module.exports = { panels, tips };
