/* Direct BGRX text in a validated 1800x2880 reservation. */
#define FB 0xb8000000ULL
#define LIMIT 0xbab00000ULL
#define WHITE 0xffe5eef9U
#define MUTED 0xff9bb2ccU
#define TEAL 0xff51e2c1U
#define WARN 0xffffb864U
#define BG 0xff0c1728U
enum { CAPACITY=256, PIN=6, BODY=42 };
typedef struct {U lo,hi;const char *name;} Row;
typedef struct {Row table[CAPACITY];I count,splash,conflict,hit,unknown,children;char childName[31];I ebuff,props,seen,lens[9];} Report;
static int push(Report *p,U a,U z,const char *name,int ram,int splash){
 if(!z||a+z<a||p->count>=CAPACITY)return 0;
 if(splash){
  if(a!=FB||a+z!=LIMIT||p->splash)return 0;
  p->splash=1;
 }else if(!ram&&a<LIMIT&&a+z>FB)return 0;
 if(!ram&&overlap(a,z))p->conflict=1;
 if(ram&&a<=LO&&a+z>=HI)p->hit++;
 if(ram&&overlap(a,z)&&!(a<=LO&&a+z>=HI))p->unknown=1;
 I i=p->count++;
 while(i&&p->table[i-1].lo>a){
  p->table[i].lo=p->table[i-1].lo;p->table[i].hi=p->table[i-1].hi;
  p->table[i].name=p->table[i-1].name;i--;
 }
 p->table[i].lo=a;p->table[i].hi=a+z;p->table[i].name=name;return 1;
}
#ifndef FD_SCAN
// View indexes only. The validated address table remains in ascending order.
typedef struct {I pinned[PIN],fixed,pages,body;} View;
static int pinned(const View *v,I index){
 for(I i=0;i<v->fixed;i++)if(v->pinned[i]==index)return 1;
 return 0;
}
static U distance_to(const Row *r,U start,U end){
 if(r->hi<=start)return start-r->hi+2;
 if(r->lo>=end)return r->lo-end+2;
 return r->name[0]=='R'&&r->name[1]=='A'&&r->name[2]=='M'&&!r->name[3]?1:0;
}
static void plan(const Report *p,View *v){
 v->fixed=0;
 for(I j=0;j<PIN&&j<p->count;j++){
  U start=j%2?FB:LO,end=j%2?LIMIT:HI;
  I best=CAPACITY;U score=~0ULL;
  for(I i=0;i<p->count;i++)if(!pinned(v,i)){
   U next=distance_to(&p->table[i],start,end);
   if(next<score){score=next;best=i;}
  }
  if(best<CAPACITY)v->pinned[v->fixed++]=best;
 }
 I rows=p->count-v->fixed;
 v->body=p->ebuff?30:BODY;
 v->pages=rows?(rows+v->body-1)/v->body:1;
}
#endif
#include "fb_text.h"
static U ticks(void){U n;__asm__ volatile("isb; mrs %0,cntvct_el0":"=r"(n));return n;}
// No display access on refusal. Share the same bounded counter loop.
static int wait_second(U t,U hz,I i){
 U budget=200000000;
 while(ticks()-t<(U)(i+1)*hz){
  if(!--budget)return 0;
  __asm__ volatile("yield");
 }
 return 1;
}
#ifdef LAB_GUARD
// Admission only. No scanning or display.
#elif defined(ELF_SCAN)
#include "elf_scan.h"
#elif defined(FD_SCAN)
#include "fd_scan.h"
#else
static void drawrow(I line,const Row *r,I color){
 text(0,line,r->name,color);hex(13,line,r->lo,color);hex(33,line,r->hi,color);
}
static void drawpage(const Report *p,const View *v,I page){
 rect(90,88+14*46,1620,v->body*46,BG);
 I skip=page*v->body,line=14;
 for(I i=0;i<p->count&&line<14+v->body;i++){
  if(pinned(v,i))continue;
  if(skip){skip--;continue;}
  drawrow(line,&p->table[i],line%2?MUTED:WHITE);line++;
 }
 char msg[]="PAGE 1 OF 1    ROWS 000";
 msg[5]+=(char)page;msg[10]+=(char)(v->pages-1);
 msg[20]+=(char)(p->count/100);msg[21]+=(char)(p->count/10%10);msg[22]+=(char)(p->count%10);
 rect(90+30*27,88,26*30,36,BG);text(27,0,msg,WHITE);
}
static void draw_ebuff(const Report *p){
 if(!p->ebuff)return;
 text(0,44,p->props?"EBUFF METADATA ONLY":"EBUFF EMPTY",TEAL);
 text(25,44,"COUNT",MUTED);hex(32,44,p->props,WHITE);
 text(0,45,"PROPERTY             BYTES HEX    NO REG DECLARED",MUTED);
 I row=46;
 // Inline string literals keep the flat image free of absolute pointers.
 #define FIELD(i,key) if(p->seen&(1U<<(i))){text(0,row,key,WHITE);hex(21,row,p->lens[i],TEAL);row++;}
 FIELD(0,"COMPATIBLE")
 FIELD(1,"LABEL")
 FIELD(2,"NAME")
 FIELD(3,"STATUS")
 FIELD(4,"DEVICE-TYPE")
 FIELD(5,"PHANDLE")
 FIELD(6,"LINUX-PHANDLE")
 FIELD(7,"DDR-DEVICE-TYPE")
 FIELD(8,"DDR-MANUFACTURER-ID")
 #undef FIELD
 text(0,55,"FD RAM HITS",MUTED);hex(13,55,p->hit,WHITE);
 text(24,55,p->conflict?"FD OVERLAP":"NO LISTED FD OVERLAP",WARN);
}
static I show(Report *p,U addr,I len,U pc,I model){
 U hz;__asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
 if(hz<1000||hz>1000000000)return 25;
 rect(60,60,1680,2760,BG);
 text(0,0,"LIUQIN   EL1   TOP 6",TEAL);
 text(0,1,"ENTRY",MUTED);hex(13,1,pc,WHITE);
 text(0,2,"X0 DTB",MUTED);hex(13,2,addr,WHITE);hex(33,2,addr+len,WHITE);
 text(0,3,"FD TARGET",MUTED);hex(13,3,LO,WHITE);hex(33,3,HI,WHITE);
 if(p->children){
  text(0,56,"MEM CHILD",WARN);hex(10,56,p->children,WARN);
  text(20,56,p->childName,WHITE);
 }
 I result=p->conflict?21:(p->unknown||p->hit!=1)?22:0;
 text(0,5,result==21?"CONFLICT     RANGE OVERLAPS FD":result==22?"UNKNOWN      INCOMPLETE MEMORY DATA":"COVERED      DT ONLY   NOT PROOF OF SAFETY",WARN);
 text(0,4,model==2?"STOCK LIUQIN CAPE MTP":"LINUX LIUQIN SM8475",TEAL);
 text(0,6,"FB 1800X2880 STRIDE 7200 A8R8G8B8",WHITE);
 text(0,7,"REGION       START HEX           END EXCLUSIVE",TEAL);
 draw_ebuff(p);
 View view;plan(p,&view);
 for(I i=0;i<view.fixed;i++)drawrow(8+i,&p->table[view.pinned[i]],i%2?TEAL:WARN);
 I current=CAPACITY;
 U t=ticks();
 // Keep the original six-page cadence. Hold the final page for the extra time.
 I duration=SECONDS+(result==21?2:result==22?4:0);
 for(I i=0;i<duration;i++){
  I page=i<SECONDS?i*view.pages/SECONDS:view.pages-1;
  if(page!=current){drawpage(p,&view,page);current=page;}
  char msg[3]={'0'+(duration-i)/10,'0'+(duration-i)%10,0};
  rect(90,88+57*46,65,36,BG);
  text(0,57,msg,TEAL);text(3,57,"SEC TO RESET     NO FD COPY",TEAL);
  __asm__ volatile("dsb sy":::"memory");
  if(!wait_second(t,hz,i))return 26;
 }
 return result;
}
#endif
