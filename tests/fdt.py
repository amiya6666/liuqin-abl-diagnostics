import struct

def pack(*args):
    return struct.pack('>%dI'%len(args),*args)

def encode(tree):
    # For QEMU virt's generated tree, which has no memory reservations.
    block, names, offsets = bytearray(), bytearray(), {}
    children = {}
    for path in tree:
        if path!='/':
            children.setdefault(path.rsplit('/',1)[0] or '/',[]).append(path)
    def emit(path):
        block.extend(pack(1)+path.split('/')[-1].encode()+b'\0')
        block.extend(bytes(-len(block)%4))
        for name,value in tree[path].items():
            if name not in offsets:
                offsets[name]=len(names)
                names.extend(name.encode()+b'\0')
            block.extend(pack(3,len(value),offsets[name])+value+bytes(-len(value)%4))
        for child in children.get(path,[]): emit(child)
        block.extend(pack(2))
    emit('/')
    block.extend(pack(9))
    total=56+len(block)+len(names)
    return pack(0xd00dfeed,total,56,56+len(block),40,17,16,0,len(names),len(block))+bytes(16)+block+names
