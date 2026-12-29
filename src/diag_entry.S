.section .head,"ax"
.global _Head
_Head:
 b entry
 .word 0
 .quad 0,65536,10,0,0,0
 .ascii "ARMd"
 .word 0
entry:
 msr daifset,#15
 mrs x9,CurrentEL
 cmp x9,#4
 b.ne reset
 adr x9,vectors
 tst x9,#2047
 b.ne reset
 msr vbar_el1,x9
 isb
 mrs x9,sctlr_el1
 tbnz x9,#0,reset
 tbnz x9,#2,reset
 orr x10,x1,x2
 orr x10,x10,x3
 cbnz x10,reset
 adr x2,_Head
 ldr x9,=0xa8000000
 cmp x2,x9
 b.eq valid
 add x9,x9,#0x80,lsl #12
 cmp x2,x9
 b.ne reset
valid:
 adr x3,_ScratchEnd
 ldr x9,=0xa9000000
 cmp x3,x9
 b.hi reset
 mov sp,x3
 mov x1,x0
 bl timed_check
 mov w22,w0
reset:
 dsb sy
 mov x0,#9
 movk x0,#0x8400,lsl #16
 smc #0
1: wfi
 b 1b
.ltorg
.balign 2048
vectors:
.rept 16
 b reset
 .space 124
.endr
