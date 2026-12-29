"""Self-contained ELF test. The temporary build uses only synthetic reference files."""
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

import fd_scan
from fd_scan import ROOT, SIZE, test


def elf(wide):
    blob = bytearray(4096)
    blob[:7] = b'\x7fELF' + bytes([2 if wide else 1,1,1])
    if wide:
        struct.pack_into('<HHIQQQIHHHHHH',blob,16,2,183,1,0,64,0,0,64,56,1,0,0,0)
        struct.pack_into('<IIQQQQQQ',blob,64,1,5,0,0,0,512,1024,4096)
    else:
        struct.pack_into('<HHIIIIIHHHHHH',blob,16,2,40,1,0,52,0,0,52,32,1,0,0,0)
        struct.pack_into('<8I',blob,52,1,0,0,0,512,1024,5,4096)
    return blob


def sample():
    seed = bytearray(SIZE)
    for i in range(10):
        item = elf(i != 1)
        if i == 2:
            item[5] = 2                        # unsupported endian
        if i == 3:
            struct.pack_into('<Q',item,32,2**64-4)
        if i == 4:
            struct.pack_into('<Q',item,104,1)  # filesz > memsz
        if i == 5:
            item[64] = 0                       # no load
        if i == 6:
            item[300] = 1                      # only first 4K differs
        if i == 7:
            item[68] = 4                       # program table differs
        if i == 8:
            struct.pack_into('<QQ',item,96,SIZE,SIZE)
        if i == 9:
            item[16] = 3                       # no matching header
        seed[i*4096:(i+1)*4096] = item
    seed[-4:] = b'\x7fELF'
    return seed


def glyph_reader(frame):
    font = (ROOT/'src/fb_text.h').read_text().split('font[][5]={')[1].split('};')[0]
    codes = [tuple(map(int,s.split(','))) for s in re.findall(r'\{([0-9,]+)\}',font)]
    def glyph(col,row):
        def bit(i,j):
            k = (90+46*row+5*j)*1800+92+30*col+5*i
            return struct.unpack_from('<I',frame,k*4)[0] != 0xff0c1728
        g = tuple(sum(int(bit(i,j))<<j for j in range(7)) for i in range(5))
        return '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ- '[codes.index(g)]
    def number(col,row,n=4):
        return int(''.join(glyph(col+i,row) for i in range(n)),16)
    return glyph,number


def check(frame, expected):
    glyph,number = glyph_reader(frame)
    assert [number(12,r,8) for r in (4,5,6)] == [len(expected)]*3
    for r,(state,level,ident,count) in enumerate(expected,9):
        got = (glyph(9,r),number(34,r),number(40,r),number(46,r))
        assert got == (state,level,ident,count), (r,got)
    print('PASS panel',len(expected),'rows')


def main():
    if not __debug__:
        raise RuntimeError('Run without -O')
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        d=Path(tmp)
        shutil.copytree(ROOT/'src',d/'src')
        for f in ['build.py','elf_index.py','tests/el1.S']:
            (d/f).parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT/f,d/f)
        refs=d/'fixtures'
        refs.mkdir()
        for name in ['a32','b64','c64']:
            (refs/name).write_bytes(elf(name!='a32'))
        subprocess.run([sys.executable,'elf_index.py','fixtures'],cwd=d,check=True)
        subprocess.run([sys.executable,'build.py','--elf-scan'],cwd=d,check=True)
        (d/'el1.S').write_text((ROOT/'tests/el1.S').read_text().replace(
            'mov x4,#0xa8000000','ldr x4,=0xa8080000'))
        subprocess.run(['clang','--target=aarch64-none-elf','-nostdlib','-fuse-ld=lld',
                        '-Wl,-Ttext=0x41000000,--oformat=binary','el1.S','-o','el1.bin'],
                       cwd=d,check=True)
        gate=(d/'build/elfscan.bin').read_bytes()
        for case in ('conflict','metadata','gap','exception'):
            test(case,gate,d,initial=bytearray(SIZE),expected=fd_scan.CASES[case])
        frame=test('elf',gate,d,initial=sample(),expected=83)
        check(frame,[('L',3,2,2),('L',3,1,1),('X',0,0,0),('H',0,0,0),
                     ('B',1,2,2),('P',1,2,2),('L',2,2,2),('L',1,2,2),
                     ('C',1,2,2),('L',0,0,0),('T',0,0,0)])


if __name__=='__main__':
    (ROOT/'build').mkdir(exist_ok=True)
    main()
