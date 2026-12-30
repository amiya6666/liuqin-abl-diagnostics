"""Synthetic handoff and negative tests. All writes target a diskless QEMU guest."""
import sys,struct,zlib,subprocess,tempfile
from pathlib import Path
from labram import root,inputs,trial,replace_one
from fd_scan import fixture
sys.path.insert(0,str(root/'uefi'))
from guard_image import rebuild
from build import files,unpack,sections
lab=root/'build/labguard'
conflicts={'private':0xf9c00000,'heap':0xfa000000,'tables':0xff7fe000,
           'guard':0xff7ff000,'stack':0xff800000,'fd':0xffc00000,'last':0xfffff000,
           'source':0xa8080000,'tree':0xb7dfd000,'ramdisk':0xb7ffe000,'fb':0xb8000000}
def variant(case,d):
    shim=(lab/'guard.bin').read_bytes()
    fd=(lab/'guard.fd.offline').read_bytes()
    dt=fixture('valid')
    if case in conflicts:
        dt=replace_one(dt,struct.pack('>QQ',0xc0000000,4096),struct.pack('>QQ',conflicts[case],4096))
    if case in ('gap','metadata','conflict'):
        dt=fixture(case)
    if case=='initrd':
        dt=replace_one(dt,struct.pack('>Q',0xb7ffe033),struct.pack('>Q',0xffc00001))
    if case=='wrap':
        dt=replace_one(dt,struct.pack('>QQ',0xc0000000,4096),struct.pack('>QQ',2**64-8,4096))
    if case=='untrusted':
        dt=dt.replace(b'test\0',b'junk\0')
        assert dt!=fixture('valid')
    if case in ('overflow','dxe'):
        orig=struct.pack('<I',zlib.crc32(fd))
        # Set SP to the legal bottom, then push a 16-byte frame into the hole.
        (d/'push.S').write_text('mov x9,#0xff800000\nmov sp,x9\nstp x9,x9,[sp,#-16]!\nb .\n')
        subprocess.run('clang --target=aarch64-none-elf -nostdlib -fuse-ld=lld -Wl,-Ttext=0x41000000,--oformat=binary push.S -o push'.split(),cwd=d,check=True)
        push=(d/'push').read_bytes()
        if case=='overflow':
            sig=bytes.fromhex('f0ffff17')+bytes.fromhex('1f2003d5')*5
            fd=replace_one(fd,sig,sig[:4]+push+sig[-4:])
        else:
            marker=list(files(unpack(fd)[3]))[-1]
            pe=dict(sections(marker))[16]
            nt=struct.unpack_from('<I',pe,60)[0]
            rva=struct.unpack_from('<I',pe,nt+40)[0]
            num=struct.unpack_from('<H',pe,nt+6)[0]
            start=nt+24+struct.unpack_from('<H',pe,nt+20)[0]
            for j in range(num):
                va,n,raw=struct.unpack_from('<III',pe,start+j*40+12)
                if va<=rva and rva+len(push)<=va+n:
                    pos=raw+rva-va
                    break
            else: raise ValueError('Missing entry')
            marker=replace_one(marker,pe,pe[:pos]+push+pe[pos+len(push):])
            fd=rebuild(fd,marker)
        shim=replace_one(shim,orig,struct.pack('<I',zlib.crc32(fd)))
    return shim,fd,dt

def snapshot(d,fd,sp):
    (d/'lab.fd.offline').write_bytes(fd)
    subprocess.run([sys.executable,'-B',str(root/'uefi/check_snapshot.py'),str(d),'--guard'],check=True)

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory(dir=lab) as tmp:
        d=Path(tmp)
        (d/'stock').write_bytes((inputs/'stock.fv').read_bytes())
        (d/'el1.S').write_text((root/'tests/el1.S').read_text().replace(
            'mov x4,#0xa8000000','ldr x4,=0xa8080000'))
        subprocess.run('clang --target=aarch64-none-elf -nostdlib -fuse-ld=lld -Wl,-Ttext=0x41000000,--oformat=binary el1.S -o el1'.split(),cwd=d,check=True)
        for case in sys.argv[1:] or [*conflicts,'conflict','wrap','metadata','gap','untrusted','initrd',
                'dtb','missing','crc','entry','prepi','clock','overflow','dxe','snapshot','normal']:
            trial(case,d,guard=True)
