"""The listener's window, talking to a pretend ESP. No serial port is opened and no real log folder is touched."""
from contextlib import redirect_stdout
from pathlib import Path
import io, sys, tempfile, time, unittest
from unittest.mock import patch
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import listen as app

class Esp:
    """Says READY, then plays back (seconds after the start, text) once the listener has cleared its buffer."""
    def __init__(self, *play, rest=3, ticks=True, up=0, edges=0, preflight=None):
        self.play, self.ticks, self.up, self.edges = list(play), ticks, up, edges
        self.preflight = preflight if preflight is not None else [
            "TICK 1 0 0 0", "TICK 2 0 0 0", "TICK 3 0 0 0"]
        self.out, self.t0, self.n, self.closed, self.sent = f'ESP-ROM boot\r\nLISTEN READY 1 {rest}\r\n'.encode(), None, 0, False, b''
    def open(self): pass
    def close(self): self.closed = True
    def write(self, b): self.sent += b
    def reset_input_buffer(self):
        self.out = ''.join(f'LISTEN {row}\n' for row in self.preflight).encode()
        self.t0 = time.monotonic()
    def tick(self):
        if self.t0 is None: return
        now = time.monotonic() - self.t0
        while self.play and now >= self.play[0][0]: self.out += f'LISTEN {self.play.pop(0)[1]}\n'.encode()
        if self.ticks and now > (self.n + 1) * .1: self.n += 1; self.out += f'LISTEN TICK {self.n + 3} {self.edges} {self.up} 0\n'.encode()
    @property
    def in_waiting(self): self.tick(); return min(len(self.out), 7)
    def read(self, n):
        self.tick()
        if not self.out: time.sleep(.005); return b''
        b, self.out = self.out[:n], self.out[n:]; return b

class Typed:
    def __init__(self, *keys): self.keys = keys
    def __iter__(self):
        for wait, text in self.keys: time.sleep(wait); yield text + '\n'
        time.sleep(30)

def sit(esp, *keys, hint=15, desk=False):
    shown = io.StringIO(); keep = app.listen
    with tempfile.TemporaryDirectory() as d, patch.object(app.desk.loader, 'ports', return_value=['COM5']), patch.object(app.desk.loader, 'run_image'), patch.object(app.desk.loader.serial, 'Serial', return_value=esp), \
         patch.object(app.Log.__init__, '__defaults__', (Path(d) / 'logs',)), patch.object(app, 'listen', lambda e, k, l: keep(e, k, l, hint)), patch.object(sys, 'stdin', Typed(*keys)), patch.object(sys, 'argv', ['listen.py', '--desk'] if desk else ['listen.py']), redirect_stdout(shown):
        try: code = app.main()
        except app.desk.Stop as why: code = 1; print(why)
        saved = [p.read_text() for p in Path(d).rglob('*.txt')]
    return code, shown.getvalue(), saved

class Window(unittest.TestCase):
    def test_messages(self):
        e = Esp((.05, 'MSG 1204 486B104100BE1FB810AA good'),
                (.1, 'MSG 1400 686AF10100D4 good'), (.15, 'MSG 1500 88 crc'),
                (.2, 'MSG 1600 8A2240112233 good'), (.2, 'MSG 1700 8A2277112233 good'))
        code, text, saved = sit(e, (0, ''), (.1, ''), (.6, ''))
        self.assertEqual(code, 0)
        self.assertIn('Received 5 frames. 4 passed the firmware CRC check.', text)
        for w in ('engine computer (10)', 'scan tool (F1)', 'body computer (40)', 'module 77',
                  '48 6B 10 41 00 BE 1F B8 10 AA', 'private', 'DATA off first'):
            self.assertIn(w, text)
        self.assertEqual(saved[0].splitlines()[1], '1204\t48 6B 10 41 00 BE 1F B8 10 AA\tgood')
        self.assertEqual(len(saved[0].splitlines()), 6)
        self.assertTrue(e.closed)
        self.assertEqual(e.sent, b'')

    def test_silence(self):
        code, text, _ = sit(Esp(), (0, ''), (.1, ''), (.5, ''), hint=.2)
        self.assertEqual(code, 0)
        self.assertIn('no edges detected', text)
        self.assertIn('Heard no messages.', text)
        self.assertIn('Silence does not mean it is broken', text)

    def test_strays(self):
        text = sit(Esp(edges=4), (0, ''), (.1, ''), (.5, ''), hint=.2)[1]
        self.assertIn('stray changes', text)
        self.assertIn('signal changes', text)

    def test_stuck_up(self):
        e = Esp(up=1000)
        code, text, _ = sit(e, (0, ''), (.1, ''), (.5, ''))
        self.assertEqual(code, 1)
        self.assertIn('disconnect DATA now', text)
        self.assertTrue(e.closed)

    def test_bad_rest_never_asks_for_the_car(self):
        for rest in (151, 605, 1400):
            with self.subTest(rest=rest):
                code, text, saved = sit(Esp(rest=rest), (0, ''), (.1, 'CHECKED'), (.1, ''))
                self.assertEqual((code, saved), (1, []))
                self.assertIn(f'{rest / 1000:.3f} V', text)
                self.assertIn('above 0.150 V', text)
                self.assertNotIn('LISTENING', text)
                self.assertNotIn('GROUND to pin 5', text)

    def test_highest_good_rest_still_records(self):
        code, text, _ = sit(Esp(rest=150), (0, ''), (.1, ''), (.3, ''))
        self.assertEqual(code, 0)
        self.assertIn('LISTENING', text)

    def test_desk_check(self):
        for rest, want in ((2, 0), (607, 1)):
            with self.subTest(rest=rest):
                e = Esp(rest=rest)
                e.out += b'LISTEN TICK 1 0 0 0\nLISTEN TICK 2 0 0 0\nLISTEN TICK 3 0 0 0\n'
                code, text, saved = sit(e, (0, ''), desk=True)
                self.assertEqual((code, saved, e.sent, e.closed), (want, [], b'', True))
                self.assertIn(f'{rest / 1000:.3f} V', text)
                self.assertEqual('Three quiet heartbeats' in text, want == 0)
                self.assertNotIn('LISTENING', text)

    def test_cancel_before_recording(self):
        code, text, saved = sit(Esp(), (0, ''), (.1, 'q'))
        self.assertEqual((code, saved), (1, []))
        self.assertNotIn('GROUND to pin 5', text)
        self.assertNotIn('LISTENING', text)

    def test_key_on_arrives_after_recording_starts(self):
        # Replay a single frame the instant the driver is told to turn the key.
        e = Esp()
        def on_prompt(*args, **kwargs):
            print(*args, **kwargs)
            if 'key to on' in ' '.join(map(str, args)).lower():
                e.out += b'LISTEN MSG 1060 486B10410C1AF8B2 good\n'
        with patch.object(app, 'print', on_prompt, create=True):
            code, text, saved = sit(e, (0, ''), (.1, ''), (.4, ''))
        self.assertEqual(code, 0)
        self.assertEqual(saved[0].splitlines()[1:], ['1060\t48 6B 10 41 0C 1A F8 B2\tgood'])
        steps = ['probes OFF the car', 'LISTENING', 'GROUND to pin 5', 'DATA to pin 2', 'key to ON']
        order = [text.index(step) for step in steps]
        self.assertEqual(order, sorted(order))
        self.assertEqual(e.sent, b'')

    def test_lost(self):
        e = Esp((.01, 'MSG 7 486B10410C1AF8B2 good'), ticks=False)
        with patch.object(app.time, 'monotonic', side_effect=lambda s=time.monotonic(), m=time.monotonic: s + (m() - s) * 12):
            code, text, saved = sit(e, (0, ''), (.05, ''))
        self.assertEqual(code, 1)
        self.assertIn('The ESP went quiet', text)
        self.assertIn('48 6B 10 41 0C 1A F8 B2', saved[0])
        self.assertTrue(e.closed)

    def test_health_and_early_flush(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = app.Log(Path(tmp))
            try:
                log.begin(5)
                self.assertTrue(app.report_line('MSG 22 486B10410C1AF8B2 good'.split(), log))
                for bad in ('MSG 3 112 crc', 'MSG 3 ZZZZ good', 'TICK 2 bad 0 3', 'MSG 1 11 mystery'):
                    self.assertFalse(app.report_line(bad.split(), log))
                app.report_line('TICK 1 7 0 0'.split(), log)
                app.report_line('TICK 3 8 13 2'.split(), log)
                self.assertEqual((log.gaps, log.invalid, log.edges, log.dropped), (1, 4, 15, 2))
                self.assertIn('48 6B 10', log.path.read_text())
                self.assertIn('3\t8\t13\t2', Path(log.health.name).read_text())
                with self.assertRaises(app.desk.Stop):
                    app.report_line('TICK 1 0 0 0'.split(), log)
            finally:
                log.close()
            self.assertIn('interrupted', Path(log.health.name).read_text())

    def test_laptop_check_never_opens_serial(self):
        with tempfile.TemporaryDirectory() as d, patch.object(app, 'LOGS', Path(d)), \
             patch.object(app.desk.loader.serial, 'Serial', side_effect=AssertionError('Port opened')), \
             patch.object(app.desk.loader, 'ports', side_effect=[['COM8'], []]), redirect_stdout(io.StringIO()):
            self.assertEqual(app.check_laptop(), 0)
            self.assertEqual(app.check_laptop(), 2)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_desktop_heartbeats(self):
        e = Esp()
        e.out = b''
        e.reset_input_buffer()
        with redirect_stdout(io.StringIO()):
            app.check_desk(app.Ear(e))
        self.assertEqual(e.sent, b'')
        e = Esp(preflight=["TICK 1 1 0 0"])
        e.reset_input_buffer()
        with redirect_stdout(io.StringIO()), self.assertRaises(app.desk.Stop):
            app.check_desk(app.Ear(e))

    def test_refuse_connection_if_board_changed_during_prompt(self):
        for row in ("READY 1 0", "MSG 1 1234 good", "TICK 2 0 1 0", "TICK 2 1 0 0",
                    "TICK 2 0 0 1", "TICK 3 0 0 0", "TICK 2 0 X 0"):
            with self.subTest(row=row):
                e = Esp(preflight=["TICK 1 0 0 0", row])
                code, text, _ = sit(e, (0, ''), (.02, ''))
                self.assertEqual(code, 1)
                self.assertNotIn('LISTENING', text)
                self.assertTrue(e.closed)
                self.assertEqual(e.sent, b'')

    def test_lost_before_connect(self):
        e = Esp(ticks=False, preflight=[])
        with patch.object(app.time, 'monotonic', side_effect=lambda s=time.monotonic(), m=time.monotonic: s + (m() - s) * 12):
            code, text, _ = sit(e, (0, ''), (.02, ''))
        self.assertEqual(code, 1)
        self.assertIn('ESP went quiet', text)
        self.assertNotIn('LISTENING', text)
        self.assertTrue(e.closed)

    def test_program_file(self):
        self.assertEqual(app.listener_image(), app.IMAGE.read_bytes())

    def test_wrong_firmware_rejected_before_open(self):
        pump = app.HERE.parent / 'pump-test' / 'pump_test.bin'
        app.desk.loader.verified_image(pump.read_bytes())
        with patch.object(app, 'IMAGE', pump), patch.object(app.desk.loader.serial, 'Serial') as serial:
            with self.assertRaisesRegex(app.desk.Stop, 'Unexpected listener firmware'):
                app.connect('COM5')
            serial.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=1)
