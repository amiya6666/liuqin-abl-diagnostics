"""Assemble an offline lab pair from private Mu inputs. No Android encapsulation."""
from pathlib import Path
import struct,sys,zlib
from build import unpack,files,pad,run,sha
from private_layout import change

if not __debug__:
    raise SystemExit('Assertions required')
src=Path(sys.argv[1])
old=Path(sys.argv[2])
dest=Path('build/labram')
dest.mkdir(parents=True,exist_ok=True)
base=(old/'fb.fd.offline').read_bytes()
assert sha(base)=='c9caf41fcb15c084086ce08a4d7cf7771049e4e1b9666ac4549f51d73dffcba9'
assert sha((old/'fb.bin').read_bytes())=='f9aa0b1290b07c2380468e07702f0db73783a853ca252419ff53d9687224da07'
pre,cfg,outer,inner=unpack(base)
new,config,_,new_inner=unpack(src.read_bytes())
assert pre[:16]==new[:16] and config==cfg
assert [x[:16] for x in files(inner)]==[x[:16] for x in files(new_inner)]
# Retain the audited DXE volume including FbGuard byte for byte.
fd=(base[:72]+pad(new)+pad(cfg)+pad(outer)).ljust(4194304,b'\xff')
assert len(fd)==4194304 and unpack(fd)==(new,cfg,outer,inner)
assert new.count(b'Private Vectors'.ljust(32,b'\0')+struct.pack('<QQ',0xf9c00000,4096))==1
assert struct.pack('<Q',0xa7600800) not in new
asm=(old/'fb.S').read_text()
asm=change(asm,hex(zlib.crc32(base)),hex(zlib.crc32(fd)))
asm=change(asm,'0xa7600800','0xf9c00800')
# Restrict this simulation to the fixture source and DTB with a bounded size.
asm=change(asm,'    ldr x8, _StackBase','''    adr x8,_Head
    ldr x9,=0xa8080000
    cmp x8,x9
    b.ne _Reset
    ldr x9,=0xb7dfd000
    cmp x0,x9
    b.ne _Reset
    ldr w8,[x0]
    ldr w9,=0xedfe0dd0
    cmp w8,w9
    b.ne _Reset
    ldr w8,[x0,#4]
    rev w8,w8
    cmp w8,#40
    b.lo _Reset
    cmp w8,#0x200000
    b.hi _Reset
    ldr x8, _StackBase''')
(dest/'lab.S').write_text(asm)
run('clang','--target=aarch64-none-elf','-march=armv8-a+crc','-c',str(dest/'lab.S'),
    '-DUEFI_BASE=0xFFC00000','-DUEFI_SIZE=0x400000','-o',str(dest/'lab.o'))
run('llvm-objcopy','-O','binary',str(dest/'lab.o'),str(dest/'lab.bin'))
shim=(dest/'lab.bin').read_bytes()
assert len(shim)==4096 and struct.pack('<Q',0xa7600800) not in shim
assert struct.pack('<Q',0xf9c00800) in shim
assert struct.pack('<I',zlib.crc32(fd)) in shim
(dest/'lab.fd.offline').write_bytes(fd)
print('FD',sha(fd),'shim',sha(shim))
