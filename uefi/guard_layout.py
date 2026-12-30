"""Create LabGuard separately from the local LabRam target."""
from pathlib import Path
import shutil
import sys
from private_layout import change

def prepare(root):
    parent=root/'Platforms/PalimaPkg'
    src=parent/'LabRam'
    out=parent/'LabGuard'
    out.mkdir(exist_ok=True)
    for f in src.rglob('*'):
        if not f.is_file() or f.suffix not in ('.c','.h','.S','.inf','.inc','.dsc','.fdf'):
            continue
        key=f.relative_to(src).as_posix().replace('LabRam','LabGuard')
        data=f.read_text().replace('LabRam','LabGuard')
        if key=='PlatformMemoryMapLib.c':
            data=change(data,'0xFA000000, 0x05C00000, AddMem','0xFA000000, 0x057FF000, AddMem')
            data=change(data,'    { "UEFI FD",','''    { "Stack Guard", 0xFF7FF000, 0x1000, HobOnlyNoCacheSetting, MEM_RES, SYS_MEM_CAP, Reserv, WRITE_BACK_XN },
    { "Live Stack", 0xFF800000, 0x00400000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK_XN },
    { "UEFI FD",''')
        if key=='PrePi.c':
            data=change(data,'0x05C00000ULL','0x057FF000ULL')
            data=change(data,'StacksBase + StacksSize != UefiMemoryBase + UefiMemorySize',
                        'StacksBase - 4096 != UefiMemoryBase + UefiMemorySize')
            data=change(data,'(VOID *)StacksBase // The top of the UEFI Memory is reserved for the stacks',
                        '(VOID *)(StacksBase - 4096) // Stop before the unmapped guard')
            data=change(data,'  CheckEarly(4,Status);','''  CheckEarly(4,Status);
  UINT64 Sctlr, Vbar, Par;
  __asm__ volatile("mrs %0,sctlr_el1; mrs %1,vbar_el1":"=r"(Sctlr),"=r"(Vbar));
  if (!(Sctlr & 1) || Vbar != PrivatePage.Address) FailReset();
  for (UINTN Page=StacksBase-4096; Page<StacksBase+StacksSize; Page+=4096) {
    __asm__ volatile("at s1e1w,%1; isb; mrs %0,par_el1":"=r"(Par):"r"(Page):"memory");
    if (Page < StacksBase) {
      if (!(Par & 1)) FailReset();
    } else if ((Par & 1) || (Par & 0x0000fffffffff000ULL) != Page) FailReset();
  }
  // Distinct NOPs for temporary simulator-only fault injection.
  __asm__ volatile("nop; nop; nop; nop; nop":::"memory");''')
        if key=='LabGuard.inc':
            data=change(data,'ArmPkg/Library/ArmExceptionLib/ArmExceptionLib.inf',
                        'PalimaPkg/LabGuard/Exceptions/ArmExceptionLib.inf')
        dest=out/key
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(data)
    lib=root/'Silicon/Arm/MU_TIANO/ArmPkg/Library/ArmExceptionLib'
    local=out/'Exceptions'
    shutil.copytree(lib,local,dirs_exist_ok=True)
    f=local/'ArmExceptionLib.c'
    # In this reset-only lab, keep the stackless vectors installed by PrePi.
    data=f.read_text()
    a=data.index('  RETURN_STATUS  Status;',data.index('InitializeCpuExceptionHandlers ('))
    b=data.index('\n}',a)
    f.write_text(data[:a]+'''  UINT64 Vbar;
  (VOID)CopyExceptionHandlers;
  (VOID)gArmRelocateVectorTable;
  __asm__ volatile("mrs %0,vbar_el1" : "=r"(Vbar));
  if (Vbar != 0xf9c00000ULL) {
    __asm__ volatile("dsb sy; mov x0,#9; movk x0,#0x8400,lsl #16; smc #0":::"x0","x1","x2","x3","memory");
    for (;;) __asm__ volatile("wfi");
  }
  return RETURN_SUCCESS;'''+data[b:])
if __name__=='__main__':
    prepare(Path(sys.argv[1]))
