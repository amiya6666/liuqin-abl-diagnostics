"""Simulated RAM only. QTest mutations go to a private QEMU guest, never hardware."""
import argparse
import gzip
import json
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
import time
from fdt import encode, pack
from smoke import region

ROOT = Path(__file__).resolve().parents[1]
LO = 0xffc00000
SIZE = 4 * 1024 * 1024
CASES = {'zero': 64, 'patterns': 77, 'change': 67, 'ff': 65, 'conflict': 60,
         'metadata': 60, 'gap': 60, 'exception': 0}

def fixture(case):
    cells = {'#address-cells': pack(2), '#size-cells': pack(2)}
    splash = region(0xb8000000, 0x2b00000)
    top = 0xebfffff if case == 'gap' else 0xec00000
    ram = region(0x80000000, 0x6a000000) + region(0xf1400000, top)
    base = LO if case == 'conflict' else 0xc0000000
    return encode({
        '/': {**cells, 'model': b'Liuqin based on Qualcomm Technologies, Inc SM8475\0',
              'compatible': b'qcom,cape-mtp\0qcom,cape\0qcom,mtp\0'},
        '/memory': {'device_type': b'memory\0', 'reg': ram},
        '/memory/ebuff': {'name': b'ebuff\0'} if case == 'metadata' else {},
        '/chosen': {'linux,initrd-start': pack(0, 0xb7ffe000),
                    'linux,initrd-end': pack(0, 0xb7ffe033)},
        '/chosen/framebuffer@b8000000': {
            'compatible': b'simple-framebuffer\0', 'reg': splash, 'width': pack(1800),
            'height': pack(2880), 'stride': pack(7200), 'format': b'a8r8g8b8\0'},
        '/reserved-memory': {**cells, 'ranges': b''},
        '/reserved-memory/splash_region@b8000000': {'reg': splash},
        '/reserved-memory/test': {'reg': region(base,4096) +
            b''.join(region(0xc0010000+i*8192,4096) for i in range(45))}
    })

def check_panel(frame, case):
    # Decode the displayed hex counters from their 5x7 glyphs, not guest RAM.
    source = (ROOT/'src/fb_text.h').read_text().split('font[][5]={')[1].split('};')[0]
    font = [tuple(map(int,x.split(','))) for x in re.findall(r'\{([0-9,]+)\}', source)][:16]
    def pixel(x,y):
        return struct.unpack_from('<I',frame,4*(y*1800+x))[0] != 0xff0c1728
    def number(col,row):
        value = 0
        for c in range(col,col+8):
            glyph = tuple(sum(int(pixel(92+30*c+5*i,90+46*row+5*j)) << j
                              for j in range(7)) for i in range(5))
            value = value*16 + font.index(glyph)
        return value
    for n in range(5):
        zero = 1024
        if case == 'patterns':
            zero = 1021
        elif case == 'ff':
            zero = 0
        elif case == 'change' and n == 1:
            zero = 1022
        assert number(7,7+n) == zero
        assert number(18,7+n) == (1024 if case == 'ff' else 0)
        if n:
            assert number(29,7+n) == (2 if case == 'change' and n in (1,2) else 0)
        assert number(40,7+n) == int(case == 'patterns')
    for row in range(15,21):
        assert number(28,row) == (5 if case == 'patterns' else 0)

def test(case, gate, folder, *, initial=None, expected=None):
    seed = bytearray(SIZE) if initial is None else initial
    assert len(seed)==SIZE
    if case == 'ff':
        seed[:] = b'\xff'*SIZE
    if case == 'patterns':
        seed[40:44] = b'_FVH'
        seed[128:136] = b'IBI SYST'
        seed[256:260] = b'PE\0\0'
        seed[264:268] = b'\x7fELF'
        seed[272:276] = b'\xd0\x0d\xfe\xed'
        seed[-4:] = b'ARMd'
        for i in range(16):
            struct.pack_into('<Q',seed,4096+i*8,0x81000703+4096*i)
    if case == 'exception':
        # Only the temporary simulated copy gets BRK instead of the load.
        pair = bytes.fromhex('000040f9c0035fd6' if initial is None else '000140b9c0035fd6')
        assert gate.count(pair) == 1
        gate = gate.replace(pair,bytes.fromhex('000020d4c0035fd6'))
    (folder/'seed').write_bytes(seed)
    (folder/'gate').write_bytes(gate)
    (folder/'test.dtb').write_bytes(fixture(case))
    cmd = ['qemu-system-aarch64','-M','virt,gic-version=3,virtualization=on',
           '-cpu','cortex-a76','-m','3072','-nic','none','-nodefaults','-display','none',
           '-no-reboot','-no-shutdown','-qmp','stdio','-S']
    for file, addr in [('seed','0xffc00000'), ('gate','0xa8080000'),
                       ('test.dtb','0xb7dfd000'), ('el1.bin','0x41000000,cpu-num=0')]:
        cmd += ['-device', f'loader,file={file},addr={addr},force-raw=on']
    listener = conn = None
    if case == 'change':
        listener = socket.socket()
        listener.bind(('127.0.0.1',0))
        listener.listen(1)
        listener.settimeout(5)
        cmd += ['-qtest', f'tcp:127.0.0.1:{listener.getsockname()[1]}']
    p = subprocess.Popen(cmd,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    events = []
    def q(command, **kwargs):
        print(json.dumps(dict(execute=command,arguments=kwargs)),file=p.stdin,flush=True)
        for line in p.stdout:
            msg = json.loads(line)
            if 'event' in msg:
                events.append(msg)
            if 'return' in msg:
                return msg['return']
            assert 'error' not in msg, msg
        raise EOFError
    def snap(addr,size):
        q('pmemsave',val=addr,size=size,filename='snapshot')
        return (folder/'snapshot').read_bytes()
    try:
        if listener:
            conn,_ = listener.accept()
            conn.settimeout(3)
        q('qmp_capabilities')
        assert not q('query-block') and snap(LO,SIZE) == seed
        start = time.monotonic()
        q('cont')
        changes = [(2,1),(6,0)] if conn else []
        while q('query-status')['running']:
            elapsed = time.monotonic()-start
            assert elapsed < 30
            if changes and elapsed >= changes[0][0]:
                _,value = changes.pop(0)
                for addr in (LO,LO+SIZE-1):
                    conn.sendall(f'writeb {addr:#x} {value}\n'.encode())
                    assert conn.recv(128).strip() == b'OK'
                    assert snap(addr,1) == bytes([value])
            time.sleep(.05)
        elapsed = time.monotonic()-start
        regs = q('human-monitor-command', **{'command-line':'info registers'})
        status = int(re.search(r'X22=([0-9a-f]+)',regs,re.I)[1],16)
        print(f'{case}: {elapsed:.3f}s X22={status}',flush=True)
        assert not changes and status == (CASES[case] if expected is None else expected)
        assert any(e.get('data',{}).get('reason')=='guest-reset' for e in events)
        assert snap(LO,SIZE)==seed
        frame = snap(0xb8000000,7200*2880)
        if status>=64:
            assert abs(elapsed-24)<1 and any(frame)
            if initial is not None:
                return frame
            check_panel(frame, case)
            (ROOT/'build'/f'scan-{case}.bgra').write_bytes(frame)
        else:
            assert elapsed<2
            if status == 60:
                assert not any(frame)
        print('PASS',case,flush=True)
    finally:
        p.kill()
        p.wait()
        if listener:
            listener.close()
        if conn:
            conn.close()

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser()
    parser.add_argument('case',choices=[*CASES,'all'],default='all',nargs='?')
    parser.add_argument('--packed',action='store_true')
    args = parser.parse_args()
    gate = (ROOT/'build/fdscan.bin').read_bytes()
    if args.packed:
        raw = (ROOT/'build/wide-fdscan.img').read_bytes()
        assert len(raw)==18382848 and struct.unpack_from('<I',raw,8)[0]==18143450
        kernel = gzip.decompress(raw[4096:4096+18143450])
        assert len(kernel)==57027072 and struct.unpack_from('<Q',kernel,16)[0]==len(kernel)
        assert kernel[:16]==gate[:16] and kernel[24:len(gate)]==gate[24:] and not any(kernel[len(gate):])
        gate=kernel
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        d = Path(tmp)
        (d/'el1.S').write_text((ROOT/'tests/el1.S').read_text().replace(
            'mov x4,#0xa8000000','ldr x4,=0xa8080000'))
        subprocess.run(['clang','--target=aarch64-none-elf','-nostdlib','-fuse-ld=lld',
                        '-Wl,-Ttext=0x41000000,--oformat=binary','el1.S','-o','el1.bin'],
                       cwd=d,check=True)
        for name in CASES if args.case=='all' else [args.case]:
            test(name,gate,d)
