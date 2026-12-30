"""Offline Android v2 packaging. Requires a locally supplied, pinned DTB."""
import gzip
import hashlib
import struct
import argparse
import zlib
from pathlib import Path

def stream(x,target):
 # Store a prefix in byte-aligned nonfinal DEFLATE blocks. Finish with
 # one raw deflate stream of the remaining zero bytes. No trailer padding.
 n=target-18-5*((target+65534)//65535)-max(0,(len(x)-target)//1024)
 for _ in range(16):
  n=min(n,len(x))
  assert n>=4120 and not any(memoryview(x)[n:n+16])
  tail=zlib.compress(x[n:],6,wbits=-15)
  delta=target-(18+n+5*((n+65534)//65535)+len(tail))
  if delta==0:break
  n+=delta
 else:raise ValueError((n,delta))
 out=bytearray(bytes.fromhex('1f8b08000000000000ff'))
 for i in range(0,n,65535):
  t=x[i:min(i+65535,n)]
  out+=struct.pack('<BHH',0,len(t),65535-len(t))+t
 out+=tail+struct.pack('<II',zlib.crc32(x),len(x))
 assert len(out)==target and gzip.decompress(out)==x
 return bytes(out)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('board', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fd-scan', action='store_true')
    mode.add_argument('--elf-scan', action='store_true')
    mode.add_argument('--build-id', action='store_true')
    mode.add_argument('--page-map', action='store_true')
    args = parser.parse_args()
    board = args.board.read_bytes()
    if hashlib.sha256(board).hexdigest() != '12f6780ab88d91b6f9b5deff95bd1c6bb1a61dbc8538a633d68be96cc14b5d73':
        raise SystemExit('Unrecognized DTB')
    stem = 'pagemap' if args.page_map else 'buildid' if args.build_id else 'elfscan' if args.elf_scan else 'fdscan' if args.fd_scan else 'gate'
    gate = Path(f'build/{stem}.bin').read_bytes()
    if len(gate) > (786432 if args.build_id else 65536) or gate[56:60] != b'ARMd':
        raise SystemExit('Invalid gate')
    raw = bytearray(57027072)
    raw[:len(gate)] = gate
    struct.pack_into('<Q', raw, 16, len(raw))
    kernel = stream(raw, 18143450)
    rd = b'070701'+b'00000000'*4+b'00000001'+b'00000000'*6+b'0000000B00000000TRAILER!!!\0'
    ramdisk = bytearray(gzip.compress(rd.ljust(512,b'\0'), compresslevel=6, mtime=0))
    ramdisk[9] = 255
    parts = [kernel, ramdisk, b'', b'', board]
    image = bytearray(4096)
    image[:8] = b'ANDROID!'
    struct.pack_into('<10I', image, 8, len(kernel), 0x8000, len(ramdisk), 0x1000000, 0, 0, 0x100, 4096, 2, 0)
    struct.pack_into('<IIQ', image, 1644, 1660, len(board), 0x1f00000)
    image[576:596] = hashlib.sha1(b''.join(part+struct.pack('<I',len(part)) for part in parts)).digest()
    for part in parts:
        image += part + bytes(-len(part)%4096)
    if len(image) != 18382848:
        raise SystemExit('Unexpected image size')
    print('SHA256', hashlib.sha256(image).hexdigest())
    name = {'pagemap':'pagemap','buildid':'buildid','elfscan':'elf','fdscan':'fdscan','gate':'ebuff'}[stem]
    Path(f'build/wide-{name}.img').write_bytes(image)

if __name__ == '__main__':
    main()
