/* All offsets are file-relative hypotheses. Never follow DT pointers. */
typedef struct { I head,table; unsigned short arch; B bits,len,id[32]; } Library;
#include "../build/buildids.h"
#if LIBRARY_INDEX_VERSION != 2
#error Regenerate buildids.h with buildid_index.py
#endif
enum { ABSENT, OK, PARTIAL, INVALID };
static void smallhex(I col,I row,I x);

static void inspect_notes(Hit *h,U at,U size,I left){
 if(h->note==INVALID||h->note==PARTIAL)return;
 if(at>left||size>left-at||size>65536||(at&3)){h->note=PARTIAL;return;}
 I p=h->off+(I)at,end=p+(I)size,budget=64;
 while(p<end){
  if(end-p<12||!budget--){h->note=PARTIAL;return;}
  I ns=load32(p),ds=load32(p+4),kind=load32(p+8);p+=12;
  if(ns>end-p||ds>end-p){h->note=INVALID;return;}
  I name=(ns+3)&~3U,desc=(ds+3)&~3U;
  if(name+desc>end-p){h->note=INVALID;return;}
  if(kind==3&&ns==4&&load32(p)==0x00554e47){
   if(ds<4||ds>32||h->note==OK){h->note=INVALID;return;}
   for(I i=0;i<desc;i+=4){
    I word=load32(p+name+i);
    for(I j=0;j<4&&i+j<ds;j++)h->bid[i+j]=(B)(word>>(8*j));
   }
   h->note_len=ds;h->note=OK;
  }
  p+=name+desc;
 }
}

static void inspect_dyn(Hit *h,U at,U size,I left,I is64){
 I step=is64?16:8;
 if(h->dyn!=ABSENT){h->dyn=INVALID;return;}
 if(at>left||size>left-at||(at&3)){h->dyn=PARTIAL;return;}
 if(!size||size%step){h->dyn=INVALID;return;}
 I p=h->off+(I)at,end=p+(I)size,budget=256;
 for(;p<end&&budget;p+=step,budget--){
  I tag=load32(p);
  if(is64&&load32(p+4))continue;
  if(!tag){h->dyn=OK;return;}
  if(tag==1)h->needed++;
  if(tag==14)h->soname=1;
  if(tag==0x6ffffffbU&&(load32(p+step/2)&0x08000000U))h->pie=1;
 }
 h->dyn=budget?INVALID:PARTIAL;
}

static void match_ref(Hit *h,I head,I table,I have_table){
 if(h->type!=3||!have_table||h->state=='B')return;
 for(I i=0;i<sizeof(libraries)/sizeof(libraries[0]);i++){
  const Library *r=&libraries[i];
  if(r->arch!=h->machine||r->bits!=h->bits)continue;
  I layout=r->head==head&&r->table==table;
  I exact=h->note==OK&&r->len==h->note_len;
  for(I j=0;exact&&j<r->len;j++)if(r->id[j]!=h->bid[j])exact=0;
  I level=exact?(layout?3:2):(layout?1:0);
  if(!level)continue;
  if(level>h->level){h->level=level;h->matches=0;h->id=i+1;}
  if(level==h->level)h->matches++;
 }
}

static char mark(I state){
 return state==OK?'Y':state==PARTIAL?'T':state==INVALID?'X':'-';
}
static void draw_library(const Hit *h,I row){
 hex(0,row,h->off,WHITE);
 char flags[12]={h->state,' ',mark(h->note),' ',mark(h->dyn),' ',
                 h->dyn==OK&&h->soname?'Y':'-',' ',h->dyn==OK&&h->pie?'Y':'-',0};
 text(9,row,flags,TEAL);
 if(h->dyn==OK)smallhex(19,row,h->needed);
 smallhex(24,row,h->machine);smallhex(29,row,h->num);
 smallhex(34,row,h->level);smallhex(39,row,h->id);smallhex(44,row,h->matches);
}
static void library_panel(void){
 text(0,0,"LIUQIN GNU BUILD ID    READ ONLY    NO COPY",TEAL);
 text(0,1,"BASE FFC00000    END 100000000 EXCLUSIVE",WHITE);
 text(0,2,"LIB COUNT",MUTED);hex(12,2,sizeof(libraries)/sizeof(libraries[0]),WHITE);
 text(0,8,"OFFSET   S N D O P NEED ARCH PH   LVL  REF  TIES",TEAL);
 text(0,35,"N GNU ID    D DYNAMIC    O SONAME    P PIE",WHITE);
 text(0,36,"Y FOUND   T PARTIAL   X INVALID   - NOT SEEN",WHITE);
 text(0,37,"NEED DT-NEEDED COUNT    PH PROGRAM HEADER COUNT",WHITE);
 text(0,39,"1 LAYOUT CRC   2 ID ONLY   3 ID AND LAYOUT",TEAL);
 text(0,40,"REF FIRST ID   TIES COUNT   HEX EXCEPT TIMER",MUTED);
 text(0,41,"FILE OFFSETS ONLY   NO POINTER FOLLOWED",MUTED);
 text(0,43,"MATCH DOES NOT PROVE ORIGIN OR FREE RAM",WARN);
}
