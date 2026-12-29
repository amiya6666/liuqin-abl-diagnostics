"""Build a private GNU Build ID catalogue from unpacked Android .so files."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import zlib


def notes(data):
    pos = 0
    while pos+12 <= len(data):
        ns, ds, kind = struct.unpack_from('<III',data,pos)
        pos += 12
        desc = pos + ((ns+3)&~3)
        end = desc + ((ds+3)&~3)
        if end > len(data):
            return
        if kind == 3 and ns == 4 and data[pos:pos+4] == b'GNU\0' and 4 <= ds <= 32:
            yield data[desc:desc+ds]
        pos = end


def describe(b):
    if b[:4]!=b'\x7fELF' or len(b)<64 or b[4] not in (1,2) or b[5:7]!=b'\1\1':
        return None
    wide = b[4]==2
    size,step = (64,56) if wide else (52,32)
    typ,arch,version = struct.unpack_from('<HHI',b,16)
    ph = struct.unpack_from('<Q' if wide else '<I',b,32 if wide else 28)[0]
    eh,pe,n = struct.unpack_from('<HHH',b,52 if wide else 40)
    if (typ!=3 or version!=1 or eh!=size or pe!=step or not 1<=n<=128
            or ph<size or ph%4 or ph+step*n>len(b)):
        return None
    ids=set()
    dynamic=[]
    for j in range(n):
        p=ph+step*j
        kind=struct.unpack_from('<I',b,p)[0]
        pos=struct.unpack_from('<Q' if wide else '<I',b,p+(8 if wide else 4))[0]
        length=struct.unpack_from('<Q' if wide else '<I',b,p+(32 if wide else 16))[0]
        if kind==4 and pos%4==0 and length<=65536 and pos+length<=len(b):
            ids.update(notes(b[pos:pos+length]))
        if kind==2:
            dynamic.append([pos,length])
    return dict(bits=64 if wide else 32,arch=arch,phnum=n,dynamic=dynamic,
                head=zlib.crc32(b[:size]),table=zlib.crc32(b[ph:ph+n*step]),
                bid=next(iter(ids)).hex() if len(ids)==1 else '')


def generate(root,out):
    records=[]
    counts=Counter()
    for f in sorted(root.rglob('*.so'),key=lambda p:p.relative_to(root).as_posix()):
        if not f.is_file() or f.is_symlink():
            continue
        with f.open('rb') as stream:
            record=describe(stream.read(1<<20))
        if record is None:
            counts['unsupported']+=1
            continue
        counts['with_id' if record['bid'] else 'no_id']+=1
        record.update(path=f.relative_to(root).as_posix(),id=f'{len(records)+1:04X}')
        records.append(record)
    if not 1<=len(records)<=16000:
        raise ValueError('Expected 1..16000 ET_DYN records')
    out.mkdir(exist_ok=True,parents=True)
    with (out/'buildids.h').open('w') as h:
        print('#define LIBRARY_INDEX_VERSION 2',file=h)
        print('static const Library libraries[]={',file=h)
        for r in records:
            bid=bytes.fromhex(r['bid'])
            octets=','.join(map(str,bid)) or '0'
            print('{%dU,%dU,%dU,%dU,%dU,{%s}},'%(
                r['head'],r['table'],r['arch'],r['bits'],len(bid),octets),file=h)
        print('};',file=h)
    (out/'buildids.json').write_text(json.dumps(records,indent=2),encoding='utf8')
    print(dict(counts),'unique IDs',len({r['bid'] for r in records if r['bid']}))
    print(Counter((r['bits'],len(r['bid'])//2) for r in records))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    generate(parser.parse_args().root,Path('build'))
