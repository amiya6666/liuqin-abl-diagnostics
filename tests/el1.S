// Test fixture only, QEMU virt with EL2 and PSCI via SMC.
.text
.global _start
_start:
 mov x4,#0x80000000
 msr hcr_el2,x4
 mov x4,#3
 msr cnthctl_el2,x4
 msr cntvoff_el2,xzr
 msr cptr_el2,xzr
 ldr x4,=0x30d00800
 msr sctlr_el1,x4
 mov x4,#0x3c5
 msr spsr_el2,x4
 mov x4,#0xa8000000
 msr elr_el2,x4
 ldr x0,=0xb7dfd000
 mov x1,xzr
 mov x2,xzr
 mov x3,xzr
 eret
