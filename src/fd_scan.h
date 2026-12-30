/* Offline research probe. Never dereference anything found in the window.
   Only natural 64-bit reads. The exclusive limit is a 64-bit constant. */
enum { PAGES = 1024, WORDS = 512, ROUNDS = 5 };
_Static_assert(HI-LO == (U)PAGES*WORDS*8, "FD span");

typedef struct {
 I zero,ff,changed,pt,fv,efi,pe,elf,dtb,arm;
} Stats;

// This routine has no store to the source. Keep it separate for disassembly.
__attribute__((noinline)) static U read_fd(U address){
 U x;
 __asm__ volatile("ldr %0,[%1]":"=r"(x):"r"(address):"memory");
 return x;
}

static void signatures(Stats *s,I w){
 s->fv += w==0x4856465fU;   // _FVH
 s->pe += w==0x00004550U;   // PE + two NULs
 s->elf += w==0x464c457fU;
 s->dtb += w==0xedfe0dd0U;
 s->arm += w==0x644d5241U;
}

static void page_stats(I index,I round,I *previous,Stats *s){
 U any=0,all=~0ULL,last=0;
 I crc=0,run=0,plausible=0;
 for(I j=0;j<WORDS;j++){
  U x=read_fd(LO+((U)index*WORDS+j)*8);
  any|=x;all&=x;
  __asm__ volatile("crc32x %w0,%w0,%1":"+r"(crc):"r"(x));
  signatures(s,(I)x);signatures(s,(I)(x>>32));
  // EFI system, boot and runtime service signatures, little endian.
  s->efi += x==0x5453595320494249ULL||x==0x56524553544f4f42ULL||
            x==0x56524553544e5552ULL;
  // Conservative hint for dense 4 KiB AArch64 descriptor arrays.
  // Require a run of distinct, consecutive output frames with equal attributes.
  U pa=x&0x0000fffffffff000ULL;
  if((x&3)==3&&pa&&pa<0x1000000000ULL){
   run=(run&&x==last+4096)?run+1:1;
   if(run>=8)plausible=1;
  }else run=0;
  last=x;
 }
 s->zero+=!any;s->ff+=all==~0ULL;s->pt+=plausible;
 if(round&&previous[index]!=crc)s->changed++;
 previous[index]=crc;
}

#ifdef PAGE_MAP
#include "page_map.h"
#else
static void line(I row,const char *name,I count){
 text(0,row,name,MUTED);hex(28,row,count,WHITE);
}
__attribute__((noinline)) static I scan_fd(void){
 U hz;__asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
 if(hz<1000||hz>1000000000)return 25;
 I previous[PAGES];
 rect(60,60,1680,2760,BG);
 text(0,0,"LIUQIN EL1   FD READ ONLY   NO COPY",TEAL);
 text(0,2,"FFC00000 TO 100000000 EXCLUSIVE",WHITE);
 text(0,3,"1024 PAGES OF 4096 BYTES   COUNTS IN HEX",MUTED);
 text(0,4,"EBUFF EMPTY   ONE RAM HIT   NO LISTED CONFLICT",TEAL);
 text(0,6,"PASS   ZERO       ALL FF     CHANGED    PT HINT",WHITE);
 text(0,14,"SIGNATURE HITS SUMMED ACROSS PASSES",TEAL);
 text(0,24,"CHANGED COMPARES TO PREVIOUS PASS",MUTED);
 text(0,25,"NO MATCH DOES NOT PROVE FREE MEMORY",WARN);
 text(0,26,"NO WRITE PERMISSION TEST",WARN);
 I fv=0,efi=0,pe=0,elf=0,dtb=0,arm=0,flags=0;
 U t=ticks();
 for(I i=0;i<SECONDS;i++){
  if(i%4==0&&i/4<ROUNDS){
   I round=i/4,row=7+round;
   Stats s={0,0,0,0,0,0,0,0,0,0};
   for(I p=0;p<PAGES;p++){
    if(!(p%16)&&ticks()-t>=(U)(i+3)*hz)return 26;
    page_stats(p,round,previous,&s);
   }
   char pass[2]={'1'+round,0};
   text(0,row,pass,TEAL);hex(7,row,s.zero,WHITE);hex(18,row,s.ff,WHITE);
   if(round)hex(29,row,s.changed,s.changed?WARN:WHITE);
   else text(29,row,"BASE",MUTED);
   hex(40,row,s.pt,s.pt?WARN:WHITE);
   fv+=s.fv;efi+=s.efi;pe+=s.pe;elf+=s.elf;dtb+=s.dtb;arm+=s.arm;
   rect(90,88+15*46,1620,8*46,BG);
   line(15,"UEFI FV MAGIC",fv);line(16,"EFI TABLE MAGIC",efi);
   line(17,"PE MAGIC",pe);line(18,"ELF MAGIC",elf);
   line(19,"FDT MAGIC",dtb);line(20,"ARM64 IMAGE MAGIC",arm);
   if(s.zero!=PAGES)flags|=1;
   if(s.changed)flags|=2;
   if(s.pt)flags|=4;
   if(fv||efi||pe||elf||dtb||arm)flags|=8;
   text(0,22,(flags&2)?"CHANGE DETECTED":round+1<ROUNDS?"SAMPLING":
        flags?"STATIC NONZERO SAMPLE":"ALL FIVE READS ZERO",WARN);
  }
  char msg[3]={'0'+(SECONDS-i)/10,'0'+(SECONDS-i)%10,0};
  rect(90,88+28*46,1620,46,BG);
  text(0,28,msg,TEAL);text(3,28,"SEC TO RESET",TEAL);
  __asm__ volatile("dsb sy":::"memory");
  if(!wait_second(t,hz,i))return 26;
 }
 return 64+flags;
}

#endif
