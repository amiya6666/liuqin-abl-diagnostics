"""QEMU only. Run after build.py --page-map and optionally pack.py."""
import gzip, struct, subprocess, tempfile, sys, zlib
from pathlib import Path
from fd_scan import ROOT, SIZE, test
from elf_scan import glyph_reader

def simulate():
    folder = ROOT/'build'
    gate = (folder/'pagemap.bin').read_bytes()
    if '--packed' in sys.argv:
        img = (folder/'wide-pagemap.img').read_bytes()
        assert len(img)==18382848
        raw = gzip.decompress(img[4096:4096+18143450])
        assert len(raw)==57027072 and raw[:16]==gate[:16]
        assert raw[24:len(gate)]==gate[24:] and not any(raw[len(gate):])
        gate = raw
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        d = Path(tmp)
        (d/'el1.S').write_text((ROOT/'tests/el1.S').read_text().replace(
            'mov x4,#0xa8000000','ldr x4,=0xa8080000'))
        subprocess.run(['clang','--target=aarch64-none-elf','-nostdlib','-fuse-ld=lld',
                        '-Wl,-Ttext=0x41000000,--oformat=binary','el1.S','-o','el1.bin'],
                       cwd=d,check=True)
        for case in ['exception','metadata','conflict','gap']:
            test(case,gate,d)
        for case,code in [('change',97),('second',96)]:
            data=bytearray(SIZE)
            for i in range(1,1023):
                struct.pack_into('<I',data,i*4096,i)
            if case=='second':
                data[4096]=5
                data[-1]=1
            frame=test(case,gate,d,initial=data,expected=code)
            (folder/f'grid-{case}.bgra').write_bytes(frame)
            g,_=glyph_reader(frame)
            for i in range(1,5):
                assert int(''.join(g(25+j,2+i) for j in range(8)),16)==(
                    2 if case=='change' and i<=2 else 0)
            for i in range(32):
                crc=0
                for p in range(i*32,i*32+32):
                    x=zlib.crc32(data[p*4096:(p+1)*4096],0xffffffff)^0xffffffff
                    crc=zlib.crc32(struct.pack('<I',x),crc)
                assert crc==int(''.join(g((i%4)*13+j,44+i//4) for j in range(8)),16)
if __name__=='__main__':
    if not __debug__: raise RuntimeError('Run without -O')
    simulate()
