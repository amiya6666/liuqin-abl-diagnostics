"""Generate a local, non-distributed reference index. No firmware bytes in the header."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

def entries(path):
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    for match in re.finditer(b'\x7fELF', data):
        off = match.start()
        h = data[off:off+64]
        if len(h)<52 or h[4] not in (1,2) or h[5:7]!=b'\x01\x01':
            continue
        wide = h[4]==2
        size, entsize = (64,56) if wide else (52,32)
        if len(h)<size or struct.unpack_from('<I',h,20)[0]!=1:
            continue
        eh,pe,num = struct.unpack_from('<HHH',h,52 if wide else 40)
        ph = struct.unpack_from('<Q' if wide else '<I',h,32 if wide else 28)[0]
        if eh!=size or not 1<=num<=128 or pe!=entsize or ph<size or ph+pe*num>len(data)-off:
            continue
        head = zlib.crc32(h[:size])
        table = zlib.crc32(data[off+ph:off+ph+pe*num])
        prefix = zlib.crc32(data[off:off+4096]) if off+4096<=len(data) else None
        yield dict(file=path.name,offset=off,sha256=sha,head=head,table=table,prefix=prefix)

def generate(directory, out):
    files = sorted((p for p in directory.iterdir() if p.is_file() and not p.is_symlink()),
                   key=lambda p:p.name)
    refs = [e for p in files for e in entries(p)]
    if not 1<=len(refs)<=768:
        raise ValueError('Expected 1..768 reference headers')
    out.mkdir(exist_ok=True,parents=True)
    rows = []
    for i,r in enumerate(refs,1):
        r['id'] = f'{i:04X}'
        rows.append('{%dU,%dU,%dU,%dU},' % (r['head'],r['table'],r['prefix'] or 0,r['prefix'] is not None))
    (out/'elf_refs.h').write_text('static const Ref refs[]={\n'+'\n'.join(rows)+'\n};\n')
    (out/'elf_refs.json').write_text(json.dumps(refs,indent=2))
    print(len(files),'files,',len(refs),'header and program table candidates')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path,help='Local directory of trusted firmware files only')
    generate(parser.parse_args().directory,Path('build'))
