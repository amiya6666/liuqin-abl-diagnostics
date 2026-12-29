"""Standalone QEMU smoke test. No firmware, physical device or disk backend."""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess
import time
from fdt import encode, pack

def region(base, size):
    return struct.pack('>QQ', base, size)

# Internal return code, nominal seconds, expect visible framebuffer writes.
CASES = {
    'rows256': (0, 24, True),
    'last-conflict': (21, 26, True),
    'overflow': (30, 20, False),
    'unsafe-child': (48, 33, False),
    'bad-stride': (24, 16, False),
    'empty': (22, 28, True),
    'opaque': (48, 33, False),
    'reg-hit': (53, 40, False),
    'reg-other': (52, 39, False),
    'reg-bad': (48, 33, False),
    'metadata': (22, 28, True),
    'unterminated': (41, 37, False),
    'root-name': (43, 38, False),
    'exception': (0, 0, False),
}

def fixture(case):
    cells = {'#address-cells': pack(2), '#size-cells': pack(2)}
    splash = region(0xb8000000, 0x2b00000)
    tree = {
        '/': {**cells, 'model': b'Xiaomi Pad 6 Pro\0',
              'compatible': b'xiaomi,liuqin\0qcom,sm8475\0'},
        '/memory@a0000000': {'device_type': b'memory\0', 'reg': region(0xa0000000, 0x60000000)},
        '/chosen': {'linux,initrd-start': pack(0, 0xb7ffe000),
                    'linux,initrd-end': pack(0, 0xb7ffe033)},
        '/chosen/framebuffer@b8000000': {
            'compatible': b'simple-framebuffer\0', 'reg': splash, 'width': pack(1800),
            'height': pack(2880), 'stride': pack(7200), 'format': b'a8r8g8b8\0'},
        '/reserved-memory': {**cells, 'ranges': b''},
        '/reserved-memory/splash_region@b8000000': {'reg': splash},
        '/reserved-memory/test': {'reg': b''.join(region(0xc0000000+i*8192,4096) for i in range(253))}
    }
    if case == 'last-conflict':
        # The parser adds initrd last, after 255 memory/reservation records.
        tree['/chosen']['linux,initrd-start'] = pack(0, 0xffc00000)
        tree['/chosen']['linux,initrd-end'] = pack(0, 0xffc01000)
    elif case == 'overflow':
        tree['/reserved-memory/test']['reg'] += region(0xc1000000, 4096)
    elif case == 'unsafe-child':
        tree['/memory@a0000000/extra'] = {'reg': region(0xc2000000, 4096)}
    elif case == 'bad-stride':
        tree['/chosen/framebuffer@b8000000']['stride'] = pack(7196)
    elif case == 'metadata':
        tree['/memory@a0000000/ebuff'] = {'ddr_device_type': pack(1)}
    eb = '/memory@a0000000/ebuff'
    if case == 'empty':
        tree[eb] = {}
    elif case == 'opaque':
        tree[eb] = {'unknown-key': pack(1)}
    elif case.startswith('reg-'):
        addr = {'reg-hit': 0xffc00000, 'reg-other': 0xffbff000,
                'reg-bad': 2**64-1}[case]
        tree[eb] = {'reg': region(addr, 4096)}
    blob = bytearray(encode(tree))
    if case == 'unterminated':
        # First BEGIN_NODE at 56, with only four non-NUL name bytes remaining.
        blob[36:40] = pack(8)
        blob[60:64] = b'XXXX'
    elif case == 'root-name':
        blob[60] = ord('X')
    return blob

def test(case):
    code, delay, draw = CASES[case]
    if not __debug__:
        raise RuntimeError('Run without -O')
    seed = bytes(range(256))*16384
    Path('build/seed').write_bytes(seed)
    Path('build/test.dtb').write_bytes(fixture(case))
    gate = 'gate.bin'
    if case == 'exception':
        # Inject BRK only into an isolated copy, at the first BL after VBAR setup.
        data = bytearray(Path('build/gate.bin').read_bytes())
        calls = [i for i in range(64, 2048, 4)
                 if struct.unpack_from('<I', data, i)[0] >> 26 == 0b100101]
        assert len(calls) == 1
        struct.pack_into('<I', data, calls[0], 0xd4200000)
        gate = 'fault.bin'
        Path('build/fault.bin').write_bytes(data)
    cmd = ['qemu-system-aarch64', '-M', 'virt,gic-version=3,virtualization=on',
           '-cpu', 'cortex-a76', '-m', '3072', '-nic', 'none', '-nodefaults',
           '-display', 'none', '-no-reboot', '-no-shutdown', '-qmp', 'stdio', '-S']
    for file, addr in [('seed','0xffc00000'), (gate,'0xa8000000'),
                       ('test.dtb','0xb7dfd000'), ('el1.bin','0x41000000,cpu-num=0')]:
        cmd += ['-device', f'loader,file={file},addr={addr},force-raw=on']
    p = subprocess.Popen(cmd, cwd='build', stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    events = []
    def q(command, **kwargs):
        print(json.dumps(dict(execute=command, arguments=kwargs)), file=p.stdin, flush=True)
        for line in p.stdout:
            msg = json.loads(line)
            if 'event' in msg:
                events.append(msg)
            if 'return' in msg:
                return msg['return']
            assert 'error' not in msg, msg
        raise EOFError
    def snap(addr, size):
        q('pmemsave', val=addr, size=size, filename='snapshot')
        return Path('build/snapshot').read_bytes()
    try:
        q('qmp_capabilities')
        assert not q('query-block')
        assert snap(0xffc00000,len(seed)) == seed
        start = time.monotonic()
        q('cont')
        while q('query-status')['running']:
            assert time.monotonic()-start < delay + 5, 'timeout'
            time.sleep(.05)
        elapsed = time.monotonic()-start
        regs = q('human-monitor-command', **{'command-line':'info registers'})
        status = int(re.search(r'X22=([0-9a-f]+)', regs, re.I)[1],16)
        print(f'{case}: {elapsed:.3f}s X22={status}', flush=True)
        assert status == code and abs(elapsed-delay) <= 0.30
        assert any(e.get('data',{}).get('reason')=='guest-reset' for e in events), events
        assert snap(0xffc00000,len(seed)) == seed
        frame = snap(0xb8000000,7200*2880)
        assert any(frame) == draw
        if case in ('empty', 'metadata'):
            # The first property line must be blank for an empty node.
            offset = (88+46*46)*7200
            assert (bytes.fromhex('f9eee5ff') in frame[offset:offset+35*7200]) == (case == 'metadata')
        print(f'PASS: framebuffer changed={draw}, FD unchanged, guest reset', flush=True)
    finally:
        p.kill()
        p.wait()

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('case', nargs='?', default='rows256', choices=[*CASES, 'all'])
    choice = parser.parse_args().case
    for case in CASES if choice == 'all' else [choice]:
        test(case)
