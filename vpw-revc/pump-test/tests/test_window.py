"""The window on the computer, talking to a pretend ESP that follows the same rules as pump.c. No serial port is opened."""
from contextlib import redirect_stdout
from pathlib import Path
import io, sys, time, unittest
from unittest.mock import patch
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pump_test as pt

class Esp:
    """Answers c, g, k and s. Lines come out in small scraps, the way a real port can deliver them."""
    def __init__(self, apart='ok', line='ok', r13='ok', ground='ok', end=None, dies=None, leak=0, self_='ok'):
        self.low, self.leak, self.self_, self.up = None, leak, self_, False
        self.joints = {'apart': (apart, 2), 'line': (line, 0 if line == 'ok' else 600), 'r13': (r13, 3140), 'ground': (ground, 630)}; self.end, self.dies = end, dies
        self.out, self.on, self.kept, self.ran, self.log, self.closed = b'ESP-ROM boot text\r\nPUMP READY 1\r\n', None, 0, 0, [], False
    def say(self, text): self.out += f'PUMP {text}\r\n'.encode()
    def check(self):
        for k, (v, mv) in self.joints.items(): self.say(f'CHECK {k} {v} {mv}')
        return all(v in ('ok', 'high', 'skip') for v, _ in self.joints.values())
    def write(self, key):
        self.log.append(key); now = time.monotonic()
        if key == b'c': self.say('JOINTS good' if self.check() else 'JOINTS bad')
        elif key in (b'g', b'n'):
            if self.check() or key == b'n' and [k for k, (v, _) in self.joints.items() if v not in ('ok', 'high', 'skip')] == ['r13']: self.say('ON'); self.on = self.kept = now; self.ran = 0
            else: self.say('OFF refused')
        elif key == b'k' and self.on: self.kept = now
        elif key == b's' and self.on: self.on = None; self.say('OFF asked')
        elif key == b'0' and not self.on: self.low = now; self.say(f'Q3 low {self.leak}')
        elif key == b't':
            self.check()
            for s in {'ok': ('path 336', 'pulse 41 12', 'heard 100 100'), 'path': ('path 2',), 'garbled': ('path 336', 'pulse 41 12', 'heard 61 100')}.get(self.self_, ()): self.say('SELF ' + s)
            self.say('SELF done ' + self.self_)
        elif key == b'h': self.up = True; self.say('HOLD up')
        elif key == b's' and self.up: self.up = False; self.say('HOLD down asked')
        elif key == b'1' and self.low: self.low = None; self.say('Q3 high')
    def tick(self):
        now = time.monotonic()
        if self.dies and self.on and now - self.on > self.dies: self.on = None; self.out += b'ESP-ROM restarted\r\n'
        if not self.on: return
        if now - self.on > (self.ran + 1) * .1: self.ran += 1; self.say(f'RUN {self.ran}')  # ten times faster than the real one
        if now - self.kept > 1.5: self.on = None; self.say('OFF quiet')
        elif self.end and now - self.on > self.end[0]: self.on = None; self.say('OFF ' + self.end[1])
    @property
    def in_waiting(self): self.tick(); return min(len(self.out), 5)
    def read(self, n):
        self.tick()
        if not self.out: time.sleep(.005); return b''
        bit, self.out = self.out[:n], self.out[n:]; return bit
    def close(self): self.closed = True

class Typed:
    """A keyboard: each entry is (seconds to wait, text)."""
    def __init__(self, *keys): self.keys = keys
    def __iter__(self):
        for wait, text in self.keys: time.sleep(wait); yield text + '\n'
        time.sleep(30)

def sit(esp, *keys, argv=('pump_test.py',)):
    """Run the whole program against the pretend ESP and return (exit code, what the window showed)."""
    shown = io.StringIO()
    with patch.object(pt.loader, 'ports', return_value=['COM5']), patch.object(pt.loader, 'run_image'), patch.object(pt.loader.serial, 'Serial', return_value=esp), \
         patch.object(sys, 'stdin', Typed(*keys)), patch.object(sys, 'argv', list(argv)), redirect_stdout(shown):
        esp.open = lambda: None; esp.port = None
        try: code = pt.main()
        except pt.Stop as why: code = 1; print(why)
    return code, shown.getvalue()

class Window(unittest.TestCase):
    def test_normal(self):
        e = Esp(); code, text = sit(e, (0, ''), (.1, '2'), (.1, ''), (.9, ''), (.2, 'q'))
        self.assertEqual(code, 0); self.assertEqual(text.count('PUMP ON'), 1); self.assertIn('PUMP OFF. You stopped it.', text); self.assertIn('on for 0:0', text)
        self.assertEqual(text.count('good   ('), 4); self.assertIsNone(e.on); self.assertTrue(e.closed); self.assertGreaterEqual(e.log.count(b'k'), 3)
    def test_twice(self):
        e = Esp(); code, text = sit(e, (0, ''), (.1, '2'), (.1, ''), (.4, ''), (.2, '2'), (.1, ''), (.4, ''), (.2, 'q'))
        self.assertEqual((code, text.count('PUMP ON'), text.count('You stopped it')), (0, 2, 2))
    def test_bad_joints_never_start(self):
        for bad, words in (({'r13': 'bad', 'apart': 'bad'}, 'those two joints are touching'), ({'apart': 'bad'}, 'those two joints are touching'), ({'line': 'bad', 'r13': 'bad'}, "pull the blue wire's plug off"), ({'ground': 'open'}, 'R14 (blue, gray, brown)'), ({'ground': 'short'}, 'straight to ground')):
            e = Esp(**bad); code, text = sit(e, (0, ''), (.1, '2'), (.1, ''), (.1, 'q'))
            self.assertEqual(code, 1); self.assertIn(words, text); self.assertIn('NOT YET', text); self.assertNotIn(b'g', e.log); self.assertNotIn(b'n', e.log); self.assertNotIn('PUMP ON', text)
    def test_without_r13(self):
        e = Esp(r13='bad'); code, text = sit(e, (0, ''), (.1, '2'), (.1, ''), (.5, ''), (.2, 'q'))
        self.assertEqual((code, text.count('PUMP ON')), (0, 1)); self.assertIn('R13 is missing or loose', text); self.assertIn('Do not unplug USB', text); self.assertIn(b'n', e.log); self.assertNotIn(b'g', e.log)
        e = Esp(r13='bad'); code, text = sit(e, (0, ''), (.1, 'q')); self.assertEqual(code, 0); self.assertNotIn('PUMP ON', text)
        code, text = sit(Esp(r13='bad'), argv=('pump_test.py', '--joints')); self.assertEqual(code, 0); self.assertIn('before the self-test', text)
    def test_blue_wire_off(self):
        e = Esp(apart='skip', line='skip', ground='skip', r13='bad'); code, text = sit(e, (0, ''), (.1, '2'), (.1, ''), (.4, ''), (.2, 'q'))
        self.assertEqual((code, text.count('PUMP ON')), (0, 1)); self.assertIn('blue wire is off the ESP', text); self.assertNotIn('kept apart', text); self.assertIn(b'n', e.log)
    def test_line_goes_high(self):
        code, text = sit(Esp(end=(.3, 'line')), (0, ''), (.1, '2'), (.1, '')); self.assertEqual(code, 1); self.assertIn('Check that R7 is loose', text)
    def test_time_is_up_then_again(self):
        e = Esp(end=(.3, 'time')); code, text = sit(e, (0, ''), (.1, '2'), (.1, ''), (.8, '2'), (.1, ''), (.8, 'q')); self.assertEqual(code, 0); self.assertEqual(text.count('Ten minutes are up.'), 2)
    def test_esp_restarts(self):
        code, text = sit(Esp(dies=.2), (0, ''), (.1, '2'), (.1, '')); self.assertEqual(code, 1); self.assertIn('Lost contact with the ESP', text); self.assertIn('Unplug USB before', text)
    def test_q3(self):
        for e in (Esp(), Esp(line='bad')):  # allowed even when a joint is bad, because the pump stays off
            code, text = sit(e, (0, ''), (.1, '1'), (.1, ''), (.6, ''), (.2, 'q'))
            self.assertIn('Q3 should be OFF now', text); self.assertIn('Q3 works.', text); self.assertNotIn('PUMP ON', text); self.assertIsNone(e.low)
            self.assertEqual([k for k in e.log if k in (b'0', b'1')], [b'0', b'1']); self.assertGreaterEqual(e.log.count(b'k'), 2)
        e = Esp(); sit(e, (0, ''), (.1, '1'), (.1, 'q'), (.1, 'q')); self.assertNotIn(b'0', e.log)
    def test_self_test(self):
        e = Esp(line='high'); code, text = sit(e, (0, ''), (.1, '3'), (.1, ''), (.2, ''), (.6, ''), (.2, 'q'))
        self.assertEqual(code, 0)
        for words in ('high, bench only', '336 mV', 'Slowest up 4.1 us', '100 of 100', 'Desk loopback passed', '7.3 to 8.3 V', 'Holding.', 'Line released.'): self.assertIn(words, text)
        self.assertFalse(e.up); self.assertGreaterEqual(e.log.count(b'k'), 2)
        for how, words in (('path', 'Look at R7, Q2, D5 and R9'), ('busy', 'Is this plugged into the car'), ('stuck', 'Run the Q3 check'), ('garbled', '61 of 100'), ('blue', 'Plug the blue wire back'), ('holds', 'did not let go'), ('never', 'never went up'), ('joints', 'has to be sorted out first')):
            e = Esp(self_=how); code, text = sit(e, (0, ''), (.05, '3'), (.05, ''), (.1, 'q')); self.assertIn(words, text); self.assertIn('NOT YET', text); self.assertNotIn('Desk loopback passed', text); self.assertNotIn(b'h', e.log)
        e = Esp(); sit(e, (0, ''), (.05, '3'), (.05, 'q'), (.05, 'q')); self.assertNotIn(b't', e.log)
        class Later(Esp):  # good at first, bad by the time the self-test looks again
            def check(self):
                if b't' in self.log: self.joints['line'] = ('bad', 910); self.self_ = 'joints'
                return super().check()
        code, text = sit(Later(), (0, ''), (.05, '3'), (.05, ''), (.1, 'q')); tail = text[text.index('SELF-TEST'):]
        self.assertIn('NOT YET   (0.910 V)', tail); self.assertIn('Nothing was sent', tail); self.assertNotIn('Desk loopback passed', tail)
    def test_quit_early(self):
        e = Esp(); code, _ = sit(e, (0, 'q')); self.assertEqual((code, e.log), (1, []))
    def test_joints_only(self):
        e = Esp(); code, text = sit(e, argv=('pump_test.py', '--joints')); self.assertEqual(code, 0); self.assertEqual(e.log, [b'c']); self.assertTrue(e.closed)
    def test_no_board(self):
        from types import SimpleNamespace as N
        for there, words in (([], 'No ESP found'), ([N(vid=0x303A, pid=0x1001)], 'wrong USB socket'), ([N(vid=None, pid=None)], 'No ESP found')):
            with patch.object(pt.loader, 'ports', return_value=[]), patch.object(pt.loader.list_ports, 'comports', return_value=there), self.assertRaises(pt.Stop) as caught: pt.choose_port(None)
            self.assertIn(words, str(caught.exception))
    def test_program_file(self): pt.loader.verified_image(pt.IMAGE.read_bytes())

if __name__ == '__main__': unittest.main(verbosity=1)
