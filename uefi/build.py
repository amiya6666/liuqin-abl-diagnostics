"""Compile the ARM64 DXE and optionally replace only the pinned lab FD marker."""
from pathlib import Path
import argparse,struct,lzma,hashlib,subprocess,os

sha=lambda z:hashlib.sha256(z).hexdigest()
u=lambda b,i:int.from_bytes(b[i:i+3],'little')
p=lambda n:n.to_bytes(3,'little')
def pad(z,n=8):return z+b'\xff'*(-len(z)%n)
def section(t,data):return p(4+len(data))+bytes([t])+data
def file(g,t,b):
 h=bytearray(g+b'\0\xaa'+bytes([t,0])+p(len(b)+24)+b'\xf8')
 h[16]=(-sum(h[:17]+h[18:23]))&255
 return bytes(h)+b
def files(v):
 assert v[40:44]==b'_FVH' and not sum(struct.unpack_from('<36H',v))%65536
 i=72
 while i+24<=len(v) and v[i:i+24]!=b'\xff'*24:
  n=u(v,i+20);assert 24<=n<=len(v)-i
  x=v[i:i+n];assert not (sum(x[:17])+sum(x[18:23]))%256
  yield x
  i+=(n+7)&~7
 assert all(y==255 for y in v[i:])
def sections(x):
 i=24
 while i<len(x):
  n=u(x,i);assert n>=4 and n<=len(x)-i
  yield x[i+3],x[i+4:i+n]
  i+=(n+3)&~3
def unpack(fd):
 a,c,f=list(files(fd))
 assert f[18]==11 and f[27]==2 and f[44:46]==b'\x18\0'
 blob=lzma.decompress(f[48:],format=lzma.FORMAT_ALONE,memlimit=64000000)
 assert blob[7]==23 and len(blob)==u(blob,4)+4
 return a,c,f,blob[8:]

def run(*args):
 subprocess.run(args,check=True)

if __name__ == '__main__':
 if not __debug__: raise SystemExit('Do not use -O')
 cli=argparse.ArgumentParser()
 cli.add_argument("include",type=Path,help="MdePkg/Include")
 cli.add_argument("--fd",type=Path,help="Optional existing early.fd.offline")
 args=cli.parse_args()
 include=args.include.resolve()
 source=Path(__file__).resolve().parent/'FbGuard.c'
 base=args.fd.resolve() if args.fd else None
 Path("build/uefi").mkdir(exist_ok=True,parents=True)
 os.chdir("build/uefi")
 run('clang','--target=aarch64-pc-windows-msvc','-Os','-ffreestanding','-fno-builtin','-fno-stack-protector','-Wall','-Werror','-I'+str(include/'AArch64'),'-I'+str(include),'-c',str(source),'-o','FbGuard.obj')
 run('ld.lld.exe' if os.name=='nt' else 'ld.lld','-flavor','link','/machine:arm64','/subsystem:efi_boot_service_driver','/entry:entry','/nodefaultlib','/timestamp:0','/out:FbGuard.efi','FbGuard.obj')
 pe=Path('FbGuard.efi').read_bytes()
 i=struct.unpack_from('<I',pe,60)[0]
 assert pe[i:i+6]==b'PE\0\0\x64\xaa' and not any(pe[i+144:i+152])
 print('DXE',sha(pe))
 if not base: raise SystemExit(0)
 fd=base.read_bytes()
 assert sha(fd)=='999fca6572336b74ff25b6a99ade30490cb1e418eee04724820fb16aece3d772'
 pre,cfg,f,v=unpack(fd)
 original=list(files(v))
 g=original[-1][:16]
 marker=file(g,7,pad(section(19,b'\x06\x08'),4)+pad(section(16,pe),4)+section(21,'SimpleFbLite\0'.encode('utf-16le')))
 new=bytearray(pad(v[:72]+b''.join(pad(x) for x in original[:-1]+[marker]),4096))
 struct.pack_into('<Q',new,32,len(new));struct.pack_into('<I',new,56,len(new)//4096)
 struct.pack_into('<H',new,50,0);struct.pack_into('<H',new,50,(-sum(struct.unpack_from('<36H',new)))&65535)
 blob=section(25,b'')+section(23,new)
 packed=bytearray(lzma.compress(blob,format=lzma.FORMAT_ALONE))
 struct.pack_into('<Q',packed,5,len(blob))
 outer=file(f[:16],11,section(2,f[28:48]+packed))
 out=(fd[:72]+pad(pre)+pad(cfg)+pad(outer)).ljust(len(fd),b'\xff')
 assert len(out)==len(fd)==4194304
 sec,config,_,inner=unpack(out)
 assert sec==pre and config==cfg and inner==new
 assert list(files(inner))==original[:-1]+[marker] and dict(sections(marker))[16]==pe
 Path('fb.fd.offline').write_bytes(out)
 print('offline FD',sha(out))
