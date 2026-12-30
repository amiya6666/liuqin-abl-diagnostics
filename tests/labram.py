"""Local QEMU-only tests. Injection affects temporary simulated copies."""
from pathlib import Path
import json,re,struct,subprocess,tempfile,time,zlib,sys

root=Path(__file__).resolve().parents[1]
lab=root/'build/labram'
inputs=root/'build/uefi'

def replace_one(buf,a,b):
    assert buf.count(a)==1 and len(a)==len(b)
    return buf.replace(a,b)

def trial(case,d,guard=False):
    shim=(lab/'lab.bin').read_bytes()
    fd=(lab/'lab.fd.offline').read_bytes()
    dt=(inputs/'board.dtb').read_bytes()
    if guard:
        from labguard import variant
        shim,fd,dt=variant(case,d)
    assert len(shim)==(32768 if guard else 4096) and len(fd)==4194304
    mrs=bytes.fromhex('4fe03bd5')
    if case=='prepi':
        # Undefined instruction following VBAR_EL1 synchronization.
        old=struct.pack('<I',zlib.crc32(fd))
        seq=bytes.fromhex('00c018d5df3f03d5')
        i=fd.index(seq)+len(seq)
        assert fd.count(seq)==1
        fd=fd[:i]+bytes(4)+fd[i+4:]
        shim=replace_one(shim,old,struct.pack('<I',zlib.crc32(fd)))
    elif case=='clock':
        shim=replace_one(shim,mrs,bytes.fromhex('0f00b0d2')) # inconsistent start
    elif case=='entry':
        shim=replace_one(shim,mrs,bytes(4))
    elif case=='crc':
        fd=fd[:-1]+bytes([fd[-1]^1])
    elif case=='dtb':
        dt=dt[:4]+bytes.fromhex('00200001')+dt[8:]
    (d/'guest').write_bytes(shim+fd)
    (d/'dt').write_bytes(dt)
    (d/'fill').write_bytes(bytes([165])*4096)
    cmd='qemu-system-aarch64 -M virt,gic-version=3,virtualization=on -cpu cortex-a76 -m 3072 -nic none -nodefaults -display none -no-reboot -no-shutdown -S -qmp stdio -d int -D irq.log'.split()
    seeds=[('fill','0xa7600000'),('fill','0xf9c00000')]
    if guard:
        seeds.append(('fill','0xff7ff000'))
    if case=='snapshot':
        (d/'pattern').write_bytes(bytes([165])*0x100000)
        seeds=[('pattern',hex(i<<20)) for i in [*range(0xa74,0xa80),*range(0xf87,0x1000)]]
    for f,addr in [('guest','0xa8080000'),('el1','0x41000000,cpu-num=0'),('dt','0xb7dfd000'),*seeds]:
        cmd+=['-device',f'loader,file={f},addr={addr},force-raw=on']
    if case!='missing':
        cmd+=['-device','loader,file=stock,addr=0xa7000000,force-raw=on']
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=d,text=True)
    events=[]
    def q(name,**args):
        print(json.dumps(dict(execute=name,arguments=args)),file=p.stdin,flush=True)
        for line in p.stdout:
            r=json.loads(line)
            if 'event' in r: events.append(r)
            if 'return' in r: return r['return']
            assert 'error' not in r,r
        raise EOFError
    def read(addr,n):
        q('pmemsave',val=addr,size=n,filename='view')
        return (d/'view').read_bytes()
    try:
        q('qmp_capabilities')
        assert not q('query-block')
        t=time.monotonic()
        q('cont')
        if case=='snapshot':
            time.sleep(1.5)
            q('stop')
            regs=q('human-monitor-command',**{'command-line':'info registers'})
            sp=int(re.search(r'SP=([0-9a-f]+)',regs,re.I)[1],16)
            assert 0xff800000<=sp<0xffc00000
            print('DXE SP',hex(sp))
            stock=(d/'stock').read_bytes()
            assert read(0xa7000000,len(stock))==stock
            for a,n in [(0xa7400000,0xc00000),(0xf8700000,0x7900000),(0xb8000000,0x2b00000)]:
                q('pmemsave',val=a,size=n,filename='audit-'+hex(a))
            if guard:
                from labguard import snapshot
                snapshot(d,fd,sp)
                return
            (d/'lab.fd.offline').write_bytes(fd)
            subprocess.run([sys.executable,'-B',str(root/'uefi/check_snapshot.py'),str(d),'--labram'],check=True)
            return
        while q('query-status')['running']:
            assert time.monotonic()-t<(32 if case=='normal' else 4),case
            time.sleep(.04)
        elapsed=time.monotonic()-t
        assert any(e.get('data',{}).get('reason')=='guest-reset' for e in events)
        assert read(0xa7600000,4096)==(d/'fill').read_bytes()
        private=read(0xf9c00000,4096)
        assert (private!=(d/'fill').read_bytes())==(case in ('normal','clock','prepi','overflow','dxe')),case
        if guard:
            assert read(0xff7ff000,4096)==(d/'fill').read_bytes()
        if case in ('dtb','missing','entry') or (guard and case not in ('normal','clock','prepi','overflow','dxe')):
            assert not any(read(0xffc00000,len(fd)))
            if guard:
                for addr in (0xfa000000,0xff7fe000,0xff800000,0xffbff000):
                    assert not any(read(addr,4096))
        banner=read(0xb8000000+272*7200,128*7200)
        assert any(banner)==(case=='normal')
        assert (24<=elapsed<31 if case=='normal' else elapsed<3)
        print(case,round(elapsed,3),'guest-reset',flush=True)
    finally:
        p.terminate()
        p.wait(5)
    log=(d/'irq.log').read_text(errors='replace')
    if case in ('overflow','dxe'):
        assert 'Data Abort' in log and '0xff7ffff0' in log and 'to EL1 PC 0xf9c00200' in log,log[-900:]
    if case in ('entry','prepi'):
        target='0xf9c00200' if case=='prepi' else '0xa8080a00'
        assert 'Undefined Instruction' in log and 'to EL1 PC '+target in log,log[-800:]

if __name__=='__main__':
    if not __debug__: raise SystemExit('Assertions required')
    with tempfile.TemporaryDirectory(dir=lab) as tmp:
        d=Path(tmp)
        (d/'stock').write_bytes((inputs/'stock.fv').read_bytes())
        (d/'el1.S').write_text((root/'tests/el1.S').read_text().replace(
            'mov x4,#0xa8000000','ldr x4,=0xa8080000'))
        subprocess.run('clang --target=aarch64-none-elf -nostdlib -fuse-ld=lld -Wl,-Ttext=0x41000000,--oformat=binary el1.S -o el1'.split(),cwd=d,check=True)
        cases=['snapshot'] if '--snapshot' in sys.argv else ['missing','dtb','crc','entry','prepi','clock','normal']
        for case in cases:
            trial(case,d)
