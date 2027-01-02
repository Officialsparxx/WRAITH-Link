"""Compile the real pump.c for this PC with Visual Studio, run it against the pretend circuit and check what it says."""
from pathlib import Path
import re, subprocess, tempfile
HERE = Path(__file__).resolve().parent
VSWHERE = r'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
HEADERS = 'bootloader_random esp_private/regi2c_ctrl driver/gpio driver/uart esp_adc/adc_cali esp_adc/adc_cali_scheme esp_adc/adc_oneshot hal/adc_ll esp_cpu esp_rom_sys freertos/FreeRTOS freertos/task soc/gpio_reg'
studio = subprocess.run([VSWHERE, '-latest', '-products', '*', '-property', 'installationPath'], capture_output=True, text=True, check=True).stdout.strip()
with tempfile.TemporaryDirectory(prefix='pumptest-') as d:
    for name in HEADERS.split():
        p = Path(d, name + '.h'); p.parent.mkdir(parents=True, exist_ok=True); p.write_text('#include "stubs.h"\n')
    flags = '/nologo /std:c11 /O2 /W3 /WX /DCONFIG_IDF_TARGET_ESP32S3=1 /DCONFIG_APP_BUILD_TYPE_PURE_RAM_APP=1 /DCONFIG_ESP_CONSOLE_UART_DEFAULT=1'
    Path(d, 'go.cmd').write_text(f'@call "{studio}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\n@cl {flags} /I"{d}" /I"{HERE}" /Fe"{d}\\t.exe" /Fo"{d}\\\\" "{HERE}\\firmware_on_pc.c"\n')
    built = subprocess.run(['cmd', '/c', str(Path(d, 'go.cmd'))], capture_output=True, text=True, cwd=d)
    assert Path(d, 't.exe').exists(), built.stdout + built.stderr
    try: out = subprocess.run([str(Path(d, 't.exe'))], capture_output=True, text=True, timeout=30).stdout
    except subprocess.TimeoutExpired as e: raise SystemExit('stuck after: ' + (e.stdout or b'').decode()[-600:])
cases = {c.split('\n', 1)[0]: c for c in out.split('CASE ')[1:]}
def has(case, *bits):
    for b in bits: assert b in cases[case], f'{case}: expected {b!r} in\n{cases[case]}'
assert out.rstrip().endswith('PASS'), out[-1500:]
has('normal run, stopped from the keyboard', 'DETAIL 0 0 632 00 0 0 3299 10', 'PUMP JOINTS good', 'PUMP ON', 'PUMP RUN 1', 'PUMP OFF asked')
has('window closed while running', 'PUMP OFF quiet'); has('left running', 'PUMP RUN 599', 'PUMP OFF time'); has('line goes high while running', 'PUMP OFF line')
has('R13 missing', 'CHECK r13 bad', 'JOINTS bad', 'PUMP OFF refused', 'never ran'); has('joints touching', 'CHECK apart bad', 'PUMP OFF refused', 'never ran')
has('joints touching, R13 missing', 'CHECK apart bad', 'CHECK r13 bad', 'never ran'); has('R11 or R14 open', 'CHECK ground skip', 'PUMP ON', 'PUMP OFF asked') # looks the same as the blue wire being off
has('R13 missing, told to go ahead', 'CHECK r13 bad', 'JOINTS bad', 'PUMP ON', 'PUMP OFF asked')
has('joints touching, told to go ahead', 'PUMP OFF refused', 'never ran'); has('R11 or R14 open, told to go ahead', 'PUMP ON')
has('data line touching VIN+', 'CHECK apart ok 0', 'CHECK line high 59', 'PUMP ON') # low enough to go on, and run_pump() watches it
has('self-test', 'SELF path 33', 'SELF heard 100 100', 'SELF done ok', 'HOLD up', 'HOLD down asked'); has('self-test, window closed during the hold', 'HOLD up', 'HOLD down quiet'); has('hold without a self-test', 'HOLD down refused', 'never ran')
for c, w in (('sending side broken', 'path'), ('Q3 dead', 'stuck'), ('line never rises', 'never'), ('line never lets go', 'holds'), ('car on the line', 'busy'), ('far too slow', 'garbled'), ('joints bad', 'joints'), ('blue wire off', 'blue')): has('self-test, ' + c, 'SELF done ' + w); assert 'HOLD up' not in cases['self-test, ' + c]
for c in ('sending side broken', 'car on the line', 'joints bad', 'blue wire off'): has('self-test, ' + c, 'never ran')
has('Q3 check', 'PUMP Q3 low 0', 'PUMP Q3 high', 'never ran'); has('Q3 check, window closed', 'PUMP Q3 high'); has('Q3 check, then the pump', 'PUMP Q3 high', 'PUMP ON', 'PUMP OFF asked')
has('blue wire off', 'CHECK apart skip', 'JOINTS good', 'PUMP ON', 'PUMP OFF asked'); has('blue wire off, as on the real one', 'DETAIL 542 1069 2169 10 0 0 3299 10', 'CHECK line skip', 'PUMP ON', 'PUMP OFF asked'); has('blue wire off, R13 missing', 'JOINTS bad', 'PUMP OFF refused', 'PUMP ON')
assert cases['run twice'].count('PUMP ON') == 2 and cases['run twice'].count('PUMP OFF asked') == 2
for name, c in cases.items():
    m = re.search(r'  (\d+) pulses.*', c)
    if m: print(f'{name:40s}{m[0].strip()}')
    for lo, hi in re.findall(r', ([\d.]+) to ([\d.]+) us apart', c): assert name == 'left running' or name.startswith('self-test') and 9.9 < float(lo) or (9.5 < float(lo) and (float(hi) < 10.5 or name == 'run twice')), c
ms = float(re.search(r'stopped (\d+) us', cases['line goes high while running'])[1]); assert ms <= 230, ms
quiet = float(re.search(r'ran ([\d.]+) s', cases['window closed while running'])[1]); assert 2.2 < quiet < 2.6, quiet
print('ESP code: all', len(cases), 'cases behave. Pin 9 never went low with the pump on, except in the self-test.')
