// node build.cjs   Rebuilds ../picture-guide.html, then pictures.cjs turns the posters into PNGs.
// Stops if the drawing or the written steps disagree with ../simulation/wiring.csv.
'use strict';
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
const A = require('./art.cjs'), W = require('./wiring.cjs'), E = require('./extra.cjs'), O = require('./plug.cjs'), T = require('./steps.cjs'), S = require('./solder.cjs'), C = require('./compare.cjs'), M = require('./meter.cjs');
const csv = process.argv[2] || path.join(__dirname, '../simulation/wiring.csv'), out = process.argv[3] || path.join(__dirname, '..');
const report = W.check(csv), covered = T.verify(W.joints); assert.equal(covered, report.pins); C.verify(); M.verify();
const { use, lead, at } = A, esc = s => A.esc(s).replace(/(\d) (k?Ω|V\b)/g, '$1\u00a0$2'), N = W.NETS, name = n => N[n][0];
const chip = n => `<button class="tag" style="--c:${N[n][1]}${n === 'VIN' ? ';color:#1b1400' : ''}" data-net="${n}">${esc(name(n))}</button>`;
const netOf = l => [...W.joints.values()].find(j => j.items.includes(l)).net;
for (const [leg, qs] of Object.entries(E.LEGS)) for (const [q, net] of Object.entries(qs)) assert.equal(netOf(q + '.' + leg), net, 'close-up is wrong for ' + q + ' ' + leg);
const scene = W.render(E.all());

// ---- steps
const todo = (s, n) => {
  let i = 0; const row = (tags, words, fresh) => { const id = `t${n}-${++i}`; return `<li><input type="checkbox" id="${id}"><div>${tags}${fresh ? '<span class="new">new</span>' : ''}<label for="${id}">${words}</label></div></li>`; };
  if (s.legs) return '<ul class="todo">' + s.legs.map(q => row('', `<b>${q}</b>`) .replace('</label>', '</label><div class="legs">' + ['D', 'G', 'S'].map(p => `<span>${T.POS[p][1].replace(' leg', '')} ${chip(netOf(q + '.' + p))}</span>`).join('') + '</div>')).join('') + '</ul>';
  return s.lines ? '<ul class="todo">' + s.lines.map(([net, leads, extra, fresh]) => row(chip(net), esc(T.sentence(leads, extra)), fresh)).join('') + '</ul>' : '';
};
const steps = T.steps.map((s, i) => `<section class="step" id="s${i + 1}"><p class="of">Step ${i + 1} of ${T.steps.length}${s.power ? ', needs the meter' : ''}</p><h2>${esc(s.title)}</h2><p>${esc(s.text)}</p>${s.how ? '<ol class="how">' + S.panels.slice(0, s.how).map(p => `<li>${p.svg}<div><b>${esc(p.title)}</b> ${esc(p.words)}</div></li>`).join('') + '</ol><p>When all three are glued, solder only to the far ends of their wires:</p>' : ''}${todo(s, i + 1)}${s.table ? '<table class="reads">' + s.table.map(r => `<tr><td>${esc(r[0])}</td><td>${esc(r[1])}</td></tr>`).join('') + '</table>' : ''}${s.after ? '<ol class="then">' + s.after.map(t => `<li>${esc(t)}</li>`).join('') + '</ol>' : ''}${s.notes ? '<ul class="notes">' + s.notes.map(t => `<li>${esc(t)}</li>`).join('') + '</ul>' : ''}</section>`).join('');
const list = T.steps.map((s, i) => `<li><button data-go="${i + 1}"><span>${i + 1}. ${esc(s.title)}</span><small></small></button></li>`).join('');

// ---- parts to lay out, counted from the drawing itself
const count = v => [...W.parts.values()].filter(p => p.value === v).length, ids = v => [...W.parts.values()].filter(p => p.value === v).map(p => p.id).sort((a, z) => a.localeCompare(z, 'en', { numeric: true })).join(', ');
const pic = (vb, body, label) => `<svg viewBox="${vb}" role="img" aria-label="${esc(label)}">${body}</svg>`, ax = (id, label, k = 1) => pic('-105 -40 210 80', lead([[-92, 0], [92, 0]]) + use(id, 0, 0, 0, 1.25 * k), label);
const res = (v, sym, bands, extra = '') => [count(v), v, ids(v), bands + (extra ? '. ' + extra : ''), ax(sym, v + ' resistor')];
const tray = [
  [1, 'ESP32-S3 board', 'U2', 'Powers everything from USB.', pic('46 50 990 336', '<use href="#espflat"/>', 'ESP32-S3 board')],
  [count('HW-045'), 'Blue HW-045 board', 'U1', 'Set it to about 9.5 V.', pic('-40 -12 424 190', '<use href="#boost"/>', 'Blue boost board')],
  [count('AO3400'), 'AO3400 transistor', ids('AO3400'), 'Printed A09T. About 3 mm wide.', pic('-130 -72 260 144', '<use href="#fet"/>', 'AO3400 transistor')],
  [count('1N5817'), '1N5817 diode', ids('1N5817'), 'Black with a silver band. Direction matters.', ax('d5817', '1N5817 diode')],
  [count('1N4148'), '1N4148 diode', ids('1N4148'), 'Small orange glass, black band. Direction matters.', ax('d4148', '1N4148 diode', .85)],
  [count('104'), '104 capacitor', ids('104'), 'Either way round. Rated 16 V or more.', pic('-95 -52 190 92', lead([[-22, 0], [-22, 36]]) + lead([[22, 0], [22, 36]]) + use('c104', 0, 0), '104 capacitor')],
  res('10 Ω', 'r10', 'Brown, black, black'), res('68 Ω', 'r68', 'Blue, gray, black'), res('680 Ω', 'r680', 'Blue, gray, brown'), res('1 kΩ', 'r1k', 'Brown, black, red', 'Desk only'), res('2.2 kΩ', 'r2k2', 'Red, red, red'), res('4.7 kΩ', 'r4k7', 'Yellow, violet, red'), res('10 kΩ', 'r10k', 'Brown, black, orange'), res('22 kΩ', 'r22k', 'Red, red, orange'), res('47 kΩ', 'r47k', 'Yellow, violet, orange'), res('100 kΩ', 'r100k', 'Brown, black, yellow'),
  [1, 'Link', 'J1', 'Any plug and socket that pull apart.', pic('-110 -42 220 84', A.path('M-100 0H-50', N.LINE[1], 9) + A.path('M50 0H100', N.LINE[1], 9) + A.rect(-18, -4, 26, 8, A.g('g-gold'), 1) + A.rect(-66, -13, 50, 26, A.g('g-black'), 4) + A.rect(16, -13, 50, 26, A.g('g-black'), 4) + A.rect(17, -5, 9, 10, '#d2a24c', 1), 'Two-part link')],
  ['', 'Insulated wire', 'Any colors', 'Thin for the transistor legs, thick for ground.', pic('-105 -44 210 88', ['#7d46b8', '#1f6fd0', '#ea6a12', '#26323c'].map((c, i) => { const d = `M-96 ${-27 + i * 17}C-50 ${-52 + i * 17} -20 ${8 + i * 17} 30 ${-22 + i * 16}S70 ${-22 + i * 16} 80 ${-24 + i * 16}`; return A.path(d, '#cdd6d8', 4) + A.path(d.replace('M-96', 'M-84'), c, i === 3 ? 10 : 7); }).join(''), 'Insulated wires')],
];
assert.deepEqual(tray.slice(1, 16).map(t => t[0]), [1, 3, 4, 1, 3, 1, 3, 1, 1, 1, 1, 2, 1, 1, 2]);
const trayHtml = tray.map(([n, t, i, look, p]) => `<div>${p}<h3>${n ? `<span class="count">${n} ×</span> ` : ''}${esc(t).replace('HW-045', '<span class="nb">HW-045</span>')}</h3><p class="ids">${esc(i)}</p><p>${esc(look)}</p></div>`).join('');

// ---- OBD
const plugs = [['socket', 'The car’s socket, facing you', '-330 -114 660 220'], ['blades', 'Your plug, blades facing you', '-262 -114 524 220'], ['tails', 'Your plug, wire side', '-262 -114 524 220']].map(([v, c, vb]) => `<figure>${pic(vb, O.plug(v), c + ', wide edge up')}<figcaption>${c}</figcaption></figure>`).join('');
const pin = n => `<span class="pin" style="--c:${O.PIN[n][0]};--t:${O.PIN[n][1]}">${n}</span>`;
const pins = [
  [[2], 'J1850 VPW data, if supported', 'LINE (DATA)'],
  [[5], 'Signal ground', 'Adapter ground'],
  [[16], 'Battery power. May be live with key off', 'Leave open and insulated'],
  [[4], 'Chassis ground', 'Leave open and insulated'],
  [[], 'Other functions vary by vehicle', 'Leave open and insulated']]
  .map(([n, a, b]) => `<tr><td>${n.map(pin).join(' ') || 'Rest'}</td><td>${esc(a)}</td><td>${esc(b)}</td></tr>`).join('');

// ---- data for the tap cards
const cap = s => s[0].toUpperCase() + s.slice(1);
const data = { w: W.W, h: W.H, steps: T.steps.map(s => s.box),
  parts: Object.fromEntries([...W.parts.values()].map(p => [p.id, { t: `${p.id}: ${p.name}`, way: p.way, bands: p.bands, job: p.job, ends: Object.keys(p.pins).map(k => [p.id[0] === 'Q' ? `${cap(T.POS[k][0])}, ${T.POS[k][1]}` : cap(T.end(p.id, k)), netOf(p.id + '.' + k)]) }])),
  nets: Object.fromEntries(Object.keys(N).map(n => { const l = [...W.joints.values()].filter(j => j.net === n).flatMap(j => j.items); return [n, { t: name(n), c: N[n][1], joint: name(n).length < 7 && !/^(3V3|Ground|Pin)/.test(name(n)) ? 'Joint ' + name(n) : name(n), d: N[n][2], v: N[n][3], leads: l.map(T.say).join(', ') }]; })) };

const fill = (tpl, map) => tpl.replace(/\{\{(\w+)\}\}/g, (_, k) => { assert(k in map, k); return map[k]; });
const fonts = fs.readFileSync(path.join(__dirname, 'fonts.css'), 'utf8');
const map = { METER: M.picture(), METERROWS: M.rows.map(([a, b, c], i) => `<tr><td><span class="n">${i + 1}</span>${esc(a)}</td>` + `<td>${esc(b)}</td><td>${esc(c)}</td></tr>`).join(''), METERNOTES: M.notes.map(([t, w]) => `<div><h3>${esc(t)}</h3><p>${esc(w)}</p></div>`).join(''), METERGREEN: esc(M.green), FONTS: fonts, SYMBOLS: A.symbols, SCENE: scene, W: W.W, H: W.H, LIST: list, STEPS: steps, TRAY: trayHtml, PLUGS: plugs, PINS: pins, PINCOUNT: report.pins, SOLDER: S.panels.map((p, i) => `<div><h2><span class="n">${i + 1}</span>${esc(p.title)}</h2>${p.svg}<p>${esc(p.words)}</p></div>`).join(''), DESK: C.desk(), CAR: C.car(), SETUP: C.setup(), NOTES: C.notes.map(([t, w], i) => `<div><h3><span class="n">${i + 1}</span>${esc(t)}</h3><p>${esc(w)}</p></div>`).join(''), CHANGES: C.notes.map(([t, w]) => `<li><b>${esc(t)}</b>${esc(w)}</li>`).join(''), FIRST: C.first.map(t => `<p>${esc(t)}</p>`).join(''), SOLDERTIPS: S.tips.map(([a, b]) => `<p><b>${esc(a)}</b>${esc(b)}</p>`).join(''), DATA: JSON.stringify(data).replace(/</g, '\\u003c') };
fs.writeFileSync(path.join(out, 'picture-guide.html'), fill(fs.readFileSync(path.join(__dirname, 'page.html'), 'utf8'), map));
for (const p of ['poster-wiring', 'poster-obd', 'poster-solder', 'poster-compare', 'poster-meter']) if (fs.existsSync(path.join(__dirname, p + '.html'))) fs.writeFileSync(path.join(__dirname, p + '.built.html'), fill(fs.readFileSync(path.join(__dirname, p + '.html'), 'utf8'), map));
console.log(`${report.pins} lead connections on ${report.nets} joints match the wiring list. ${report.cross.length} places where wires cross without joining.`);
