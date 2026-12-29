"""Standalone QEMU smoke test. No firmware, physical device or disk backend."""
import json
from pathlib import Path
import re
import struct
import subprocess
import time
from fdt import encode, pack

def region(base, size):
    return struct.pack('>QQ', base, size)

def fixture():
    cells = {'#address-cells': pack(2), '#size-cells': pack(2)}
    splash = region(0xb8000000, 0x2b00000)
    return encode({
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
    })

def test():
    if not __debug__:
        raise RuntimeError('Run without -O')
    seed = bytes(range(256))*16384
    Path('build/seed').write_bytes(seed)
    Path('build/test.dtb').write_bytes(fixture())
    cmd = ['qemu-system-aarch64', '-M', 'virt,gic-version=3,virtualization=on',
           '-cpu', 'cortex-a76', '-m', '3072', '-nic', 'none', '-nodefaults',
           '-display', 'none', '-no-reboot', '-no-shutdown', '-qmp', 'stdio', '-S']
    for file, addr in [('seed','0xffc00000'), ('gate.bin','0xa8000000'),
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
            assert time.monotonic()-start < 40, 'timeout'
            time.sleep(.05)
        elapsed = time.monotonic()-start
        regs = q('human-monitor-command', **{'command-line':'info registers'})
        status = int(re.search(r'X22=([0-9a-f]+)', regs, re.I)[1],16)
        print(f'{elapsed:.3f}s X22={status}')
        assert status == 0 and 23.9 <= elapsed < 28
        assert any(e.get('data',{}).get('reason')=='guest-reset' for e in events), events
        assert snap(0xffc00000,len(seed)) == seed
        assert any(snap(0xb8000000,7200*2880))
        print('PASS: 256 rows, framebuffer written, FD unchanged, guest reset')
    finally:
        p.kill()
        p.wait()

if __name__ == '__main__':
    test()
