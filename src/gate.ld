ENTRY(_Head)
 SECTIONS { . = 0; .head : { *(.head) } .text : { *(.text*) *(.rodata*) }
 .pad : { . = ALIGN(4096); BYTE(0); . += 16383; _ScratchEnd = .; _Payload = .; }
  /DISCARD/ : { *(.comment) *(.eh_frame*) } }