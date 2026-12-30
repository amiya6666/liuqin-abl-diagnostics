"""Derive a separate PalimaPkg/LabRam target from the local Early target."""
from pathlib import Path
import sys

def change(s,old,new):
    if s.count(old)!=1:
        raise ValueError('Unexpected baseline: '+old)
    return s.replace(old,new)

def prepare(root):
    p=root/'Platforms/PalimaPkg'
    src=p/'Early'
    out=p/'LabRam'
    lib=p/'Device/xiaomi-liuqin/Library/PlatformMemoryMapLib'
    files={}
    for f in [*src.glob('*.*'),*src.glob('AArch64/*.*')]:
        if f.suffix not in ('.c','.h','.S','.inf','.inc','.dsc','.fdf'):
            continue
        key=f.relative_to(src).as_posix().replace('Early.','LabRam.')
        files[key]=f.read_text().replace('PalimaPkg/Early/','PalimaPkg/LabRam/').replace(
            '/Early.inc','/LabRam.inc').replace('/Early.fdf','/LabRam.fdf')
    s=change(files['LabRam.dsc'],'Build/Early','Build/LabRam')
    files['LabRam.dsc']=change(s,'PalimaPkg/Device/$(TARGET_DEVICE)/Library/PlatformMemoryMapLib/',
                                'PalimaPkg/LabRam/')
    s=change(files['Q.inc'],'PcdPrePiStackBase|0xF9C00000','PcdPrePiStackBase|0xFF800000')
    files['Q.inc']=change(s,'PcdCpuVectorBaseAddress|0xA7600000','PcdCpuVectorBaseAddress|0xF9C00000')
    s=change(files['PrePi.c'],'0xa7600800','(FixedPcdGet64(PcdCpuVectorBaseAddress)+0x800)')
    s=change(s,'  ARM_MEMORY_REGION_DESCRIPTOR_EX UefiStack;','  ARM_MEMORY_REGION_DESCRIPTOR_EX PrivatePage;')
    s=change(s,'  Status = LocateMemoryMapAreaByName("UEFI Stack", &UefiStack);',
             '  Status = LocateMemoryMapAreaByName("Private Vectors", &PrivatePage);')
    s=s[:s.index('  StacksBase     = UefiStack.Address;')]+'''  StacksBase = FixedPcdGet32(PcdPrePiStackBase);
  StacksSize = FixedPcdGet32(PcdPrePiStackSize);
  UINTN LiveSp;
  __asm__ volatile("mov %0, sp" : "=r"(LiveSp));
  if (PrivatePage.Address != FixedPcdGet64(PcdCpuVectorBaseAddress) ||
      PrivatePage.Length != 4096 || PrivatePage.Address != 0xF9C00000ULL ||
      UefiMemoryBase != 0xFA000000ULL || UefiMemorySize != 0x05C00000ULL ||
      StacksBase != 0xFF800000ULL || StacksSize != 0x400000 ||
      StacksBase + StacksSize != UefiMemoryBase + UefiMemorySize ||
      LiveSp < StacksBase || LiveSp >= StacksBase + StacksSize ||
      UefiFd.Address != StacksBase + StacksSize || UefiFd.Length != 0x400000)
    FailReset();

'''+s[s.index('  // If ensure the FD'):]
    files['PrePi.c']=s
    files['PlatformMemoryMapLib.inf']=(lib/'PlatformMemoryMapLib.inf').read_text()
    s=(lib/'PlatformMemoryMapLib.c').read_text()
    s=change(s,'"CPU Vectors",       0xA7600000','"Stock Vectors",     0xA7600000')
    s=change(s,'"PrePi Stack", 0xF9C00000, 0x00400000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN },',
             '''"Private Vectors", 0xF9C00000, 0x1000, AddMem, SYS_MEM, SYS_MEM_CAP, Reserv, WRITE_BACK },
    { "Unused", 0xF9C01000, 0x003FF000, AddMem, SYS_MEM, SYS_MEM_CAP, Reserv, WRITE_BACK_XN },''')
    # Drop both high banks (including the serial-output alternate). Keep HYP reserved.
    a=s.index('#if USE_MEMORY_FOR_SERIAL_OUTPUT')
    h=s.index('    { "HYP Reserved"',a)
    end=s.index('    /* Other memory regions',h)
    files['PlatformMemoryMapLib.c']=s[:a]+s[h:s.index('\n',h)]+'\n'+s[end:]
    if 'PcdCpuVectorBaseAddress' not in files['PeiUniCore.inf']:
        raise ValueError('Missing vector PCD')
    for key,data in files.items():
        dest=out/key
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists() or dest.read_text()!=data:
            dest.write_text(data)
    print(out)

if __name__=='__main__':
    prepare(Path(sys.argv[1]))
