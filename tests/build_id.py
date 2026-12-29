"""Isolated synthetic library tests. No device, system images or public IDs required."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

from elf_scan import elf, ROOT, SIZE, test
from fd_scan import CASES


def library(wide):
    b = elf(wide)
    struct.pack_into('<H', b, 16, 3)
    struct.pack_into('<H', b, 56 if wide else 44, 3)
    step = 16 if wide else 8
    def segment(offset, typ, pos, size):
        if wide:
            struct.pack_into('<IIQQQQQQ', b, offset, typ, 4, pos, pos, 0, size, size, 4)
        else:
            struct.pack_into('<8I', b, offset, typ, pos, pos, 0, size, size, 4, 4)
    segment(120 if wide else 84, 4, 256, 32)
    segment(176 if wide else 116, 2, 320, 5*step)
    struct.pack_into('<III4s16s', b, 256, 4, 16, 3, b'GNU\0', bytes(range(16)))
    for i,(tag,value) in enumerate([(1,7),(14,1),(5,0xffffffff),(0x6ffffffb,0x08000000),(0,0)]):
        struct.pack_into('<QQ' if wide else '<II', b, 320+i*step, tag, value)
    return b


def samples():
    seed = bytearray(SIZE)
    for i in range(10):
        b = library(i != 1)
        if i == 2:
            b[79] ^= 1                       # same ID, different table
        if i == 3:
            b[287] ^= 1                      # only last byte of ID differs
        if i == 4:
            struct.pack_into('<I', b, 260, 0xffffffff)
        if i == 5:
            struct.pack_into('<Q', b, 128, 2**64-8)
        if i == 6:
            struct.pack_into('<Q', b, 184, 2**64-8)
        if i == 7:
            struct.pack_into('<Q', b, 384, 1)   # no DT_NULL
        if i == 8:
            b[268] = 0                          # not GNU
        if i == 9:
            struct.pack_into('<H', b, 18, 62)  # same bitness, different machine
        seed[i*4096:(i+1)*4096] = b
    return seed


def check(frame):
    from elf_scan import glyph_reader
    glyph,number = glyph_reader(frame)
    assert [number(12,r,8) for r in (4,5,6)] == [10]*3
    expected = [('YY',3,2,2), ('YY',3,1,1), ('YY',2,2,2),
                ('YY',1,2,2), ('XY',1,2,2), ('TY',0,0,0),
                ('YT',2,2,2), ('YX',3,2,2), ('-Y',1,2,2), ('YY',0,0,0)]
    for r,(flags,level,ref,ties) in enumerate(expected,9):
        actual = (glyph(11,r)+glyph(13,r),number(34,r),number(39,r),number(44,r))
        assert actual == (flags,level,ref,ties), (r,actual)
        if flags[1]=='Y':
            assert glyph(15,r)==glyph(17,r)=='Y' and number(19,r)==1
    print('PASS: 10 rows, ID bytes, bounds, DT_NULL, SONAME, PIE, DT_NEEDED and ties')


def main():
    if not __debug__:
        raise RuntimeError('Run without -O')
    (ROOT/'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        d=Path(tmp)
        shutil.copytree(ROOT/'src',d/'src')
        for f in ['build.py','buildid_index.py','tests/el1.S']:
            (d/f).parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT/f,d/f)
        refs=d/'fixtures'
        refs.mkdir()
        for name in ['a32','b64','c64']:
            (refs/(name+'.so')).write_bytes(library(name!='a32'))
        subprocess.run([sys.executable,'buildid_index.py','fixtures'],cwd=d,check=True)
        subprocess.run([sys.executable,'build.py','--build-id'],cwd=d,check=True)
        (d/'el1.S').write_text((ROOT/'tests/el1.S').read_text().replace(
            'mov x4,#0xa8000000','ldr x4,=0xa8080000'))
        subprocess.run(['clang','--target=aarch64-none-elf','-nostdlib','-fuse-ld=lld',
                        '-Wl,-Ttext=0x41000000,--oformat=binary','el1.S','-o','el1.bin'],
                       cwd=d,check=True)
        gate=(d/'build/buildid.bin').read_bytes()
        for case in ('conflict','metadata','gap','exception'):
            test(case,gate,d,initial=bytearray(SIZE),expected=CASES[case])
        check(test('buildid',gate,d,initial=samples(),expected=83))


if __name__=='__main__':
    main()
