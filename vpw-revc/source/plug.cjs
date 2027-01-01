// The 16-pin connector in the three views that matter.
'use strict';
const { rect, circ, path, mid, at, g } = require('./art.cjs');
// Diagram colors identify contacts. Never identify a plug wire by color alone.
const PIN = { 2: ['#7d46b8', '#fff'], 4: ['#687581', '#fff'], 5: ['#1c2731', '#fff'], 16: ['#f07c17', '#1b1400'] };
const pinX = (n, flip) => { const i = (n - 1) % 8; return -189 + 54 * (flip ? 7 - i : i); };
const pinY = n => n < 9 ? -31 : 31;
function plug(view, show = Object.keys(PIN).map(Number)) { // 'socket' in the car, 'blades' looking into the plug, 'tails' from its wire side
  const flip = view === 'blades', shell = 'M-232-96H232Q250-96 247-78L222 80Q219 96 203 96H-203Q-219 96-222 80L-247-78Q-250-96-232-96Z';
  let s = '';
  if (view === 'socket') for (const k of [-1, 1]) s += at(0, 0, path(k < 0 ? 'M-238-108H-318V-40Q-314 10-262 10H-228Z' : 'M238-108H318V-40Q314 10 262 10H228Z', '#0b131c', 2, '#2c3843') + rect(k < 0 ? -302 : 270, -66, 32, 20, '#f4f7f8', 10));
  s += path(shell, '#080f17', 3, view === 'tails' ? '#33414d' : '#1a242e');
  s += path('M-222-86H222Q238-86 235-72L212 74Q210 86 196 86H-196Q-210 86-212 74L-235-72Q-238-86-222-86Z', view === 'tails' ? '#4a5a67' : '#3b4853', 2, view === 'tails' ? '#3c4b58' : '#222e39');
  if (view === 'socket') s += rect(-214, -8, 428, 16, '#0a121b', 3);
  for (let n = 1; n <= 16; n++) {
    const x = pinX(n, flip), y = pinY(n), on = show.includes(n) && PIN[n], up = n < 9;
    if (on) s += rect(x - 24, up ? -86 : 5, 48, 81, PIN[n][0], 7, n === 5 || n === 4 ? '#fff' : '', 2);
    if (view === 'socket') s += rect(x - 9, y - (up ? 17 : 5), 18, 23, '#05090e', 2, '#8b9aa4', 1.5);
    else if (view === 'blades') s += rect(x - 8, y - (up ? 19 : 7), 16, 27, g('g-gold'), 2, '#5b410f', 1.5);
    else s += circ(x, y + (up ? -5 : 6), 11.5, g('g-tin'), '#22313d', 1.8);
    s += mid(x, up ? -58 : 77, String(n), 25, { w: 700, f: on ? PIN[n][1] : '#c5d1d9' });
  }
  return s;
}

module.exports = { plug, PIN, pinX };
