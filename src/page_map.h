/* Baseline only. Four corner centers are (90,470)..(1710,2006).
   A row contains 32 folded page tags and a CRC32 over their LE16 bytes. */
static void tile(I x,I y,I bits){
 for(I k=0;k<16;k++)
  if(bits&(1U<<k))rect(118+x*46+11*(k%4),503+y*46+11*(k/4),11,11,WHITE);
}
static void baseline(const I *pages){
 for(I j=0;j<4;j++)rect(68+(j&1)*1620,448+(j>>1)*1536,44,44,WHITE);
 for(I r=0;r<32;r++){
  I check=~0U,full=~0U;
  for(I c=0;c<32;c++){
   I x=pages[32*r+c],tag=(x^(x>>16))&65535;
   __asm__ volatile("crc32h %w0,%w0,%w1":"+r"(check):"r"(tag));
   __asm__ volatile("crc32w %w0,%w0,%w1":"+r"(full):"r"(x));
   tile(c,r,tag);
  }
  tile(32,r,~check);tile(33,r,(~check)>>16);
  hex((r%4)*13,44+r/4,~full,WHITE);
 }
}
__attribute__((noinline)) static I scan_fd(void){
 U hz;__asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
 if(hz<1000||hz>1000000000)return 25;
 I previous[PAGES],flags=0;
 rect(60,60,1680,2760,BG);
 text(0,0,"LIUQIN PAGE MAP V1   FFC00000   READ ONLY",TEAL);
 text(0,1,"PASS ZERO      FF        CHANGED   PT        ELF",MUTED);
 text(0,43,"BASE CRC32 PER 128 KIB ROW   HEX",TEAL);
 text(0,53,"BASE GRID   32 BY 32 PAGES AND ROW CHECKS",WHITE);
 text(0,54,"CHANGE VS PREVIOUS PASS   NOT PROOF OF FREE RAM",WARN);
 U t=ticks();
 for(I i=0;i<SECONDS;i++){
  if(!(i%4)&&i/4<ROUNDS){
   I n=i/4,row=2+n;
   Stats s={0};
   for(I p=0;p<PAGES;p++){
    if(!(p%16)&&ticks()-t>=(U)(i+3)*hz)return 26;
    page_stats(p,n,previous,&s);
   }
   if(!n)baseline(previous);
   char pass[2]={'1'+n,0};
   text(0,row,pass,TEAL);hex(5,row,s.zero,WHITE);hex(15,row,s.ff,WHITE);
   if(n)hex(25,row,s.changed,s.changed?WARN:WHITE);
   else text(25,row,"BASE",MUTED);
   hex(35,row,s.pt,WHITE);hex(45,row,s.elf,WHITE);
   if(s.changed)flags|=1;
   if(s.pt)flags|=2;
  }
  char msg[3]={'0'+(SECONDS-i)/10,'0'+(SECONDS-i)%10,0};
  rect(90,88+56*46,1620,46,BG);
  text(0,56,msg,TEAL);text(3,56,"SEC TO RESET",TEAL);
  __asm__ volatile("dsb sy":::"memory");
  if(!wait_second(t,hz,i))return 26;
 }
 return 96+flags;
}
