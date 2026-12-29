"""Build the freestanding diagnostic and the separate QEMU fixture."""
from pathlib import Path
import subprocess
import argparse

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--fd-scan', action='store_true')
    scan = parser.parse_args().fd_scan
    Path('build').mkdir(exist_ok=True)
    cc = ['clang', '--target=aarch64-none-elf', '-nostdlib', '-fuse-ld=lld']
    flags = """
    -march=armv8-a+crc -mgeneral-regs-only -ffreestanding -fno-stack-protector
    -fno-builtin -Os -Wall -Werror -Wframe-larger-than=8192 -mstrict-align
    -DUEFI_BASE=0xFFC00000 -DUEFI_SIZE=0x400000 -DSECONDS=24
    -Wl,-T,gate.ld,--oformat=binary diag_entry.S diag_map.c -o ../build/gate.bin
    """
    if scan:
        flags = '-DFD_SCAN ' + flags.replace('build/gate.bin','build/fdscan.bin')
    subprocess.run(cc + flags.split(), cwd='src', check=True)
    subprocess.run(cc + ['-Wl,-Ttext=0x41000000,--oformat=binary',
                         'tests/el1.S', '-o', 'build/el1.bin'], check=True)
