"""Offline LabGuard pair. Requires the local LabRam shim and private Mu FD."""
from pathlib import Path
import sys,struct,zlib,lzma,os
from build import pad,file,section,unpack,files,sha,run
from private_layout import change
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tests'))
from fd_scan import fixture

def rebuild(fd,marker):
    pre,cfg,f,v=unpack(fd)
    entries=list(files(v))
    assert [e[18] for e in entries]==[240,2,5,7,7]
    assert entries[-1][:16]==marker[:16]
    entries[-1]=marker
    inner=bytearray(pad(v[:72]+b''.join(map(pad,entries)),4096))
    struct.pack_into('<Q',inner,32,len(inner))
    struct.pack_into('<I',inner,56,len(inner)//4096)
    struct.pack_into('<H',inner,50,0)
    struct.pack_into('<H',inner,50,(-sum(struct.unpack_from('<36H',inner)))&65535)
    data=section(25,b'')+section(23,inner)
    packed=bytearray(lzma.compress(data,format=lzma.FORMAT_ALONE))
    struct.pack_into('<Q',packed,5,len(data))
    outer=file(f[:16],11,section(2,f[28:48]+packed))
    result=(fd[:72]+pad(pre)+pad(cfg)+pad(outer)).ljust(4194304,b'\xff')
    assert len(result)==4194304 and list(files(unpack(result)[3]))==entries
    return result

def main():
    src=Path(sys.argv[1]).read_bytes()
    old=root/'build/labram'
    base=(old/'lab.fd.offline').read_bytes()
    assert sha(base)=='422418995b41e1594728769f3e254a4a85a47fa5756fa886b9079a0dfd559249'
    pre,cfg,_,v=unpack(src)
    assert unpack(base)[1]==cfg
    assert [i[:16] for i in files(v)]==[i[:16] for i in files(unpack(base)[3])]
    fd=rebuild(src,list(files(unpack(base)[3]))[-1])
    d=root/'build/labguard'
    d.mkdir(exist_ok=True)
    os.chdir(d)
    Path('fixture.dtb').write_bytes(fixture('valid'))
    asm=(old/'lab.S').read_text()
    asm=change(asm,hex(zlib.crc32(base)),hex(zlib.crc32(fd)))
    asm=change(asm,'_Payload:',r'''
.global fixture_start,fixture_end
fixture_start:
.incbin "fixture.dtb"
fixture_end:
''')
    asm=change(asm,'    ldr x8, _StackBase',r'''
    mrs x8,sctlr_el1
    tbnz x8,#0,_Reset
    tbnz x8,#2,_Reset
    mov x19,x15
    adr x8,_Payload
    mov sp,x8
    adr x1,_Head
    bl admit
    cbnz w0,_Reset
    mov x15,x19
    adr x1,_Payload
    // Validate the source before any copy, then verify again at destination.
    mov x11,x1
    ldr x12,_StackSize
    mov w13,#-1
0:  ldr x14,[x11],#8
    crc32x w13,w13,x14
    subs x12,x12,#8
    b.ne 0b
    mvn w13,w13
    ldr w14,=EXPECTED_CRC
    cmp w13,w14
    b.ne _Reset
    ldr x8, _StackBase''')
    # The former x0 DTB check precedes the C call. Restore the pinned pointer.
    asm=change(asm,'    mov x15,x19','    mov x15,x19\n    ldr x0,=0xb7dfd000')
    Path('entry.S').write_text('.section .head,"ax"\n'+asm.replace('\n.text\n','\n.section .head,"ax"\n'))
    Path('lab.ld').write_text('''SECTIONS {
      . = 0; .head : { *(.head) }
      .text : { *(.text*) *(.rodata*) }
      .pad : { . = ALIGN(4096); BYTE(0); . += 16383; _Payload = .; }
      /DISCARD/ : { *(.comment) *(.eh_frame*) }
    }''')
    flags='--target=aarch64-none-elf -march=armv8-a+crc -mgeneral-regs-only -ffreestanding -fno-stack-protector -fno-builtin -Os -Wall -Werror -Wno-unused-function -Wframe-larger-than=8192 -mstrict-align -DLAB_GUARD -DFD_SCAN -DSECONDS=24'.split()
    run('clang',*flags,'-fstack-usage','-c','../../src/diag_map.c','-o','map.o')
    run('clang',*flags,'-nostdlib','-fuse-ld=lld','-DUEFI_BASE=0xFFC00000','-DUEFI_SIZE=0x400000',
        '-DEXPECTED_CRC='+hex(zlib.crc32(fd)),'-Wl,-T,lab.ld,--oformat=binary','entry.S','map.o','-o','guard.bin')
    shim=Path('guard.bin').read_bytes()
    assert len(shim)<=65536 and len(shim)%4096==0
    assert struct.unpack_from('<QQ',shim,8)==(0xffc00000,0x400000)
    Path('guard.fd.offline').write_bytes(fd)
    print(len(shim),sha(shim),sha(fd))

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
