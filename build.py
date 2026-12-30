"""Build the freestanding diagnostic and the separate QEMU fixture."""
from pathlib import Path
import subprocess
import argparse

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fd-scan', action='store_true')
    mode.add_argument('--elf-scan', action='store_true')
    mode.add_argument('--build-id', action='store_true')
    mode.add_argument('--page-map', action='store_true')
    args = parser.parse_args()
    Path('build').mkdir(exist_ok=True)
    cc = ['clang', '--target=aarch64-none-elf', '-nostdlib', '-fuse-ld=lld']
    flags = """
    -march=armv8-a+crc -mgeneral-regs-only -ffreestanding -fno-stack-protector
    -fno-builtin -Os -Wall -Werror -Wframe-larger-than=8192 -mstrict-align
    -DUEFI_BASE=0xFFC00000 -DUEFI_SIZE=0x400000 -DSECONDS=24
    -Wl,-T,gate.ld,--oformat=binary diag_entry.S diag_map.c -o ../build/gate.bin
    """
    if args.page_map:
        flags = '-DFD_SCAN -DPAGE_MAP ' + flags.replace('build/gate.bin','build/pagemap.bin')
    elif args.build_id:
        flags = '-DFD_SCAN -DELF_SCAN -DBUILD_ID ' + flags.replace('build/gate.bin','build/buildid.bin')
    elif args.elf_scan:
        flags = '-DFD_SCAN -DELF_SCAN ' + flags.replace('build/gate.bin','build/elfscan.bin')
    elif args.fd_scan:
        flags = '-DFD_SCAN ' + flags.replace('build/gate.bin','build/fdscan.bin')
    subprocess.run(cc + flags.split(), cwd='src', check=True)
    subprocess.run(cc + ['-Wl,-Ttext=0x41000000,--oformat=binary',
                         'tests/el1.S', '-o', 'build/el1.bin'], check=True)
