/* Bounded ELF metadata inspection. No reads via entry points, virtual addresses
   or physical addresses from ELF. All file offsets are relative to a hit. */
#ifndef BUILD_ID
typedef struct {I head,table,prefix,has_prefix;} Ref;
#include "../build/elf_refs.h"
#endif
enum { SPAN=4194304, MAX_HITS=24, MAX_PH=128 };
_Static_assert(HI-LO==SPAN,"FD window");
typedef struct {I off,bits,machine,type,num,id,level,matches;char state;
#ifdef BUILD_ID
 I note,dyn,needed,soname,pie,note_len;B bid[32];
#endif
} Hit;

__attribute__((noinline)) static I load32(I off){
 if(off>SPAN-4||(off&3))return 0;
 I v;
 __asm__ volatile("ldr %w0,[%1]":"=r"(v):"r"(LO+(U)off):"memory");
 return v;
}
static I crcword(I crc,I x){
 __asm__ volatile("crc32w %w0,%w0,%w1":"+r"(crc):"r"(x));
 return crc;
}
static U pair(const I *p,I wide64){return p[0]|(wide64?(U)p[1]<<32:0);}
#ifdef BUILD_ID
#include "dynamic.h"
#else
static void match_ref(Hit *h,I head,I table,I have_table){
 I prefix=~0U,full=h->off<=SPAN-4096;
 if(have_table&&full)
  for(I j=0;j<4096;j+=4)prefix=crcword(prefix,load32(h->off+j));
 for(I i=0;i<sizeof(refs)/sizeof(refs[0]);i++){
  const Ref *r=&refs[i];
  if(r->head!=head)continue;
  I level=1;
  if(have_table&&table==r->table)
   level=(full&&r->has_prefix&&~prefix==r->prefix)?3:2;
  if(level>h->level){h->level=level;h->matches=0;h->id=i+1;}
  if(level==h->level)h->matches++;
 }
}

#endif
static void inspect(Hit *h,I off){
#ifdef BUILD_ID
 h->note=h->dyn=h->needed=h->soname=h->pie=h->note_len=0;
#endif
 I left=SPAN-off,w[16],crc=~0U;
 h->off=off;h->bits=h->machine=h->type=h->num=h->id=h->level=h->matches=0;
 h->state='T';
 if(left<16)return;
 for(I j=0;j<4;j++)w[j]=load32(off+4*j);
 I cl=w[1]&255;
 if(w[0]!=0x464c457fU||(cl!=1&&cl!=2)||(w[1]&0xffff00)!=0x010100){
  h->state='X';return;
 }
 I is64=cl==2,sz=is64?64:52,step=is64?56:32;
 h->bits=is64?64:32;
 if(left<sz)return;
 for(I j=4;j<sz/4;j++)w[j]=load32(off+4*j);
 I ix=is64?13:10;
 I type=w[4]&65535,arch=w[4]>>16,n=w[ix+1]&65535;
 U ph=pair(w+(is64?8:7),is64);
 if(w[5]!=1||(w[ix]&65535)!=sz||(type>4&&type<0xfe00)||
    (n&&((w[ix]>>16)!=step||ph<sz))||(!n&&ph)){
  h->state='X';return;
 }
 h->type=type;h->machine=arch;h->num=n;
 for(I j=0;j<sz/4;j++)crc=crcword(crc,w[j]);
 h->state='H';
 if(!n||n>MAX_PH||ph%4||ph>left||n*step>left-ph){
  match_ref(h,~crc,0,0);return;
 }
 I tc=~0U,bad=0,cut=0,loads=0;
 for(I k=0;k<n;k++){
  I q[14];
  for(I j=0;j<step/4;j++){
   q[j]=load32(off+(I)ph+k*step+4*j);
   tc=crcword(tc,q[j]);
  }
#ifdef BUILD_ID
  if(q[0]==4||q[0]==2){
   U at=pair(q+(is64?2:1),is64),bytes=pair(q+(is64?8:4),is64);
   if(q[0]==4)inspect_notes(h,at,bytes,left);
   else inspect_dyn(h,at,bytes,left,is64);
  }
#endif
  if(q[0]!=1)continue;
  loads++;
  U pos=pair(q+(is64?2:1),is64),va=pair(q+(is64?4:2),is64);
  U fs=pair(q+(is64?8:4),is64),ms=pair(q+(is64?10:5),is64);
  U align=pair(q+(is64?12:7),is64);
  if(fs>ms||fs>~0ULL-pos||ms>~0ULL-va||
     (align>1&&((align&(align-1))||((pos^va)&(align-1)))))bad=1;
  if(fs&&(pos>left||fs>left-pos))cut=1;
 }
 h->state=bad?'B':!loads?'P':cut?'C':'L';
 match_ref(h,~crc,~tc,1);
}

static void smallhex(I col,I row,I x){
 char buf[5];buf[4]=0;
 for(I i=4;i;i--){buf[i-1]="0123456789ABCDEF"[x&15];x>>=4;}
 text(col,row,buf,WHITE);
}
static void draw_hit(const Hit *h,I row){
#ifdef BUILD_ID
 draw_library(h,row);
#else
 hex(0,row,h->off,WHITE);
 char state[2]={h->state,0};text(9,row,state,TEAL);
 text(12,row,h->bits==64?"64":h->bits==32?"32":"--",WHITE);
 smallhex(16,row,h->machine);smallhex(22,row,h->type);smallhex(28,row,h->num);
 smallhex(34,row,h->level);smallhex(40,row,h->id);smallhex(46,row,h->matches);
#endif
}

__attribute__((noinline)) static I scan_fd(void){
 U hz;__asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
 if(hz<1000||hz>1000000000)return 25;
 Hit hits[MAX_HITS];
 rect(60,60,1680,2760,BG);
#ifdef BUILD_ID
 library_panel();
#else
 text(0,0,"LIUQIN ELF   READ ONLY   NO FD COPY",TEAL);
 text(0,1,"BASE FFC00000    END 100000000 EXCLUSIVE",WHITE);
 text(0,2,"REF COUNT",MUTED);hex(12,2,sizeof(refs)/sizeof(refs[0]),WHITE);
 text(0,8,"OFFSET   S  BIT ARCH  TYPE  PHNUM LVL   REF   COUNT",TEAL);
 text(0,35,"X INVALID   T SHORT   H HEADER ONLY",WHITE);
 text(0,36,"P PH NO LOAD   B LOAD ISSUE   C LOAD CUT",WHITE);
 text(0,37,"L LOAD CHECKS PASS   NOT A FILE VALIDATION",WHITE);
 text(0,39,"1 HEADER  2 PLUS PHDR  3 PLUS FIRST 4K",TEAL);
 text(0,40,"REF FIRST ID   COUNT TIES   CRC32 ONLY",MUTED);
 text(0,41,"HEX EXCEPT BIT AND TIMER   MAX 24 ROWS",MUTED);
 text(0,43,"MATCH DOES NOT PROVE ORIGIN OR FREE RAM",WARN);
#endif
 U t=ticks();I prev=0,changed=0,final=0;
 for(I i=0;i<SECONDS;i++){
  if(i==0||i==6||i==12){
   I pass=i/6,count=0,sum=~0U;
   for(I off=0;off<SPAN;off+=4){
    if(!(off&65535)&&ticks()-t>=(i+5)*hz)return 26;
    I v=load32(off);sum=crcword(sum,v);
    if(v==0x464c457fU){
     if(count<MAX_HITS)inspect(&hits[count],off);
     count++;
    }
   }
   if(pass&&sum!=prev)changed=1;
   prev=sum;
   text(0,4+pass,"MAGIC HITS",MUTED);hex(12,4+pass,count,WHITE);
   text(23,4+pass,!pass?"BASE":changed?"CHANGE SEEN":"NO CHANGE SEEN",TEAL);
   rect(90,88+9*46,1620,26*46,BG);
   final=0;
   for(I j=0;j<count&&j<MAX_HITS;j++){
    draw_hit(&hits[j],9+j);
    if(hits[j].state=='L')final|=1;
    if(hits[j].level>=2)final|=2;
   }
   if(count>MAX_HITS){text(0,34,"TRUNCATED LIST",WARN);final|=4;}
  }
  char msg[3]={'0'+(SECONDS-i)/10,'0'+(SECONDS-i)%10,0};
  rect(90,88+45*46,1620,46,BG);
  text(0,45,msg,TEAL);text(3,45,"SEC TO RESET",TEAL);
  __asm__ volatile("dsb sy":::"memory");
  if(!wait_second(t,hz,i))return 26;
 }
 return 80+final+8*changed;
}
