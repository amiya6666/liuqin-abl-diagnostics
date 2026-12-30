"""Check a specific offline QEMU lab snapshot, never a live device.
Inputs and observed addresses are build-specific. Do not use with Python -O.
"""
from pathlib import Path
import hashlib
import struct
import sys

if not __debug__:
    raise SystemExit('Assertions required')
root = Path(sys.argv[1])
guard = '--guard' in sys.argv[2:]
lab = guard or '--labram' in sys.argv[2:]
fd = (root/('lab.fd.offline' if lab else 'fb.fd.offline')).read_bytes()
expected = '422418995b41e1594728769f3e254a4a85a47fa5756fa886b9079a0dfd559249' if lab else 'c9caf41fcb15c084086ce08a4d7cf7771049e4e1b9666ac4549f51d73dffcba9'
if guard: expected='3a669f0ce73c02861f1e5d74ab5812366ef432cef28cbd24a58e5779f0f58593'
assert hashlib.sha256(fd).hexdigest()==expected
base = 0xf8700000
ram = (root/'audit-0xf8700000').read_bytes()
low = (root/'audit-0xa7400000').read_bytes()
assert len(ram) == 2**32-base and len(low) == 0xc00000
fill = bytes([0xa5])*4096

def read(pa,size=4096):
    assert base <= pa <= 2**32-size
    return ram[pa-base:pa-base+size]

def changed(buf):
    return {i for i in range(0,len(buf),4096) if buf[i:i+4096]!=fill}

assert changed(low)==(set() if lab else {0x200000})
fb=bytearray((root/'audit-0xb8000000').read_bytes())
assert len(fb)==0x2b00000
for left,y,width,height in [(90,272,1620,128),(772,136,256,24)]:
    assert any(fb[7200*y+4*left:7200*y+4*(left+width)])
    for j in range(y,y+height):
        start=j*7200+4*left
        fb[start:start+width*4]=bytes(width*4)
assert not any(fb)
assert not changed(read(base,0xf9c00000-base))
if lab:
    assert changed(read(0xf9c00000,0x400000))=={0}
    page=read(0xf9c00000)
    for offset in range(0,2048,128):
        assert page[offset:offset+32]==bytes.fromhex(
            '9f3f03d5200180d20080b0f2030000d47f2003d5ffffff171f2003d51f2003d5')
        assert page[offset+32:offset+128]==fill[:96]
    assert 0<int.from_bytes(page[2048:2056],'little')<2**48
    assert page[2056:]==fill[2056:]
    assert len(changed(read(0xff800000,0x400000)))==1024
else:
    assert len(changed(read(0xf9c00000,0x400000)))==1024
    assert not changed(read(0xffbc0000,0x40000))
assert read(0xffc00000,0x400000)==fd
top,bottom,free_top,free_bottom,end = struct.unpack('<5Q',read(0xfa000010,40))
assert (bottom,top)==(0xfa000000,0xff7ff000 if guard else 0xffc00000)
assert bottom < end < free_bottom <= free_top < top

# Walk the original HOB chain and correlate allocations with active table pages.
alloc=set()
stack_hobs=[]
p=bottom
while p<end:
    kind,n=struct.unpack('<HH',read(p,4))
    assert n>=8 and n%8==0 and p+n<=end
    if kind==2:
        assert n>=48
        record=struct.unpack('<QQI',read(p+24,20))
        alloc.add(record)
        if read(p+8,16)==bytes.fromhex('27bfd44e9240e942807d527b1d00c9bd'):
            stack_hobs.append(record)
    p+=n
assert p==end and read(p,2)==b'\xff\xff'
if lab:
    assert stack_hobs==[(0xff800000,0x400000,4)]
    assert (0xf9c00000,4096,0) in alloc
    assert not any(t==7 and a>=2**32 for a,n,t in alloc)
else:
    assert (0xffbc0000,0x40000,4) in alloc
    assert (0xf9c00000,0x400000,4) in alloc

# Captured TTBR0_EL1 and TCR_EL1, 40-bit VA, 4 KiB granule, two root entries.
tables=set()
def visit(pa,level):
    assert pa not in tables and (pa,4096,4) in alloc
    tables.add(pa)
    if level<3:
        for x, in struct.iter_unpack('<Q',read(pa,16 if level==0 else 4096)):
            if x&3==3:
                visit(x&0xfffffffff000,level+1)
ttbr=0xff7fe000 if guard else 0xff7ff000 if lab else 0xffbbf000
visit(ttbr,0)
if guard:
    assert read(0xff7ff000)==fill
    pa=ttbr
    for shift in (39,30,21,12):
        desc,=struct.unpack('<Q',read(pa+8*((0xff7ff000>>shift)&511),8))
        if shift==12:
            assert not desc&1
        else:
            assert desc&3==3
            pa=desc&0xfffffffff000
    assert not any(a<0xff800000 and a+n>0xff7ff000 for a,n,t in alloc)
first=0xff7e5000 if guard else 0xff7e6000 if lab else 0xffba7000
assert tables==set(range(first,ttbr+4096,4096))
if lab:
    for lo,hi in [(0x800000000,0x830000000),(0x840000000,0x980000000)]:
        for va in range(lo,hi,1<<21):
            pa=ttbr
            for shift in (39,30,21):
                desc,=struct.unpack('<Q',read(pa+8*((va>>shift)&511),8))
                if not desc&1:
                    break
                assert desc&3==3
                pa=desc&0xfffffffff000
            else:
                raise AssertionError(hex(va))
for va in (0xffc00000,0xffe00000):
    pa=ttbr
    for shift in (39,30,21):
        desc,=struct.unpack('<Q',read(pa+8*((va>>shift)&511),8))
        if shift==21:
            assert desc==va|0x70d
        else:
            assert desc&3==3
            pa=desc&0xfffffffff000

# FbGuard GetMemoryMap scratch address, size and stride from this snapshot.
stride,_,used=struct.unpack('<3Q',read(0xffbfea40 if lab else 0xf9ffea30,24))
assert (stride,used)==(48,0x690 if guard else 0x630 if lab else 0x6c0)
descs=[]
for off in range(0,used,stride):
    t,a,_,n,_=struct.unpack('<I4xQQQQ',read((0xff324080 if guard else 0xff323080 if lab else 0xff6e4080)+off,40))
    assert n
    descs.append((a,a+n*4096,t))
descs.sort()
assert all(x[1]<=y[0] for x,y in zip(descs,descs[1:]))
vbar=0xff796000 if lab else 0xffb57000
checks=[(0xf8700000,0xf8980000,0),(0xf9c00000,bottom,0 if lab else 4),
                  (first,top,4),(top,2**32,0),(vbar,vbar+4096,3)]
if guard:
    checks[-2:]=[(0xff7ff000,0xff800000,0),(0xff800000,0xffc00000,4),
                 (0xffc00000,2**32,0)]
for lo,hi,typ in checks:
    assert any(a<=lo and hi<=b and t==typ for a,b,t in descs)
high=[]
for a,b,t in descs:
    if t==7 and not bottom<=a<b<=(top if guard else 0xff800000 if lab else top):
        high.append((a,b))
assert high==([] if lab else [(0x800000000,0x830000000),(0x840000000,0x980000000)])
print('PASS lab snapshot only:',len(descs),'descriptors,',len(tables),'table pages')
print('Unverified high conventional ranges:',[(hex(a),hex(b)) for a,b in high])
