/* Narrow ABL handoff verifier for liuqin. No allocation, no MMIO. */
typedef unsigned long long U;
typedef unsigned int I;
typedef unsigned char B;
#ifdef LAB_GUARD
#define LO 0xf9c00000ULL
#else
#define LO 0xffc00000ULL
#endif
#define HI 0x100000000ULL
static I word(const B*p){return (I)p[0]<<24|(I)p[1]<<16|(I)p[2]<<8|p[3];}
static U wide(const B*p){return (U)word(p)<<32|word(p+4);}
static int eqbounded(const B*p,const char*s,I n){for(I i=0;i<n;i++)if(p[i]!=s[i])return 0;return 1;}
static int eq(const B*p,const char*s){while(*s && *p==*s){p++;s++;}return !*s && !*p;}
static int overlap(U a,U n){return !n||a+n<a||(a<HI && a+n>LO);}
#include "diag_view.h"
enum {OTHER,ROOT,MEM,RSV,CHOSEN,REGION,DISPLAY,MEMDESC};
// Structure errors 40..51 use 25..36 seconds except 26/28 moved to 37/38. Keep legacy 9 for END_NODE underflow.
enum { TOO_DEEP=40, UNTERMINATED, BAD_PAD, ROOT_NAME, SECOND_ROOT,
       DUP_RSV, DUP_CHOSEN, REGION_CHILD, UNSAFE_DESC, OUTSIDE_PROP,
       OUTSIDE_TOKEN, LATE_ROOT_PROP };
// Only record names and lengths. Never follow a phandle or an address.
static I metadata_index(const B*k){
 if(eq(k,"compatible"))return 0;
 if(eq(k,"label"))return 1;
 if(eq(k,"name"))return 2;
 if(eq(k,"status"))return 3;
 if(eq(k,"device_type"))return 4;
 if(eq(k,"phandle"))return 5;
 if(eq(k,"linux,phandle"))return 6;
 if(eq(k,"ddr_device_type"))return 7;
 if(eq(k,"ddr_manufacturer_id"))return 8;
 return 9;
}
static I check(const B*b,U addr,U pc){
 Report report;report.count=report.splash=report.conflict=report.hit=report.unknown=0;
 report.children=0;report.childName[0]=0;
 report.ebuff=report.props=report.seen=0;
 I unsafe=0,childSeen[32],ebDepth=0,regHint=0;
 int splash=0;
 if(addr<0xa9000000ULL || addr>0xb8000000ULL-40 || (addr&7))return 1;
 I n=word(b+4);
 if(word(b)!=0xd00dfeed)return 2;
 if(n<56 || n>2097152 || addr+n>0xb8000000ULL)return 8;
 if(word(b+20)!=17)return 18;
 I a=word(b+8),s=word(b+12),r=word(b+16),ns=word(b+32),na=word(b+36);
 if(r<40||r%8||r>a||a%4||a>s||s>n||na>s-a||ns>n-s)return 3;
 for(;;r+=16){
  if(a-r<16)return 4;
  U x=wide(b+r),z=wide(b+r+8);
  if(!x&&!z)break;
  if(report.count>=CAPACITY)return 30;
  if(!push(&report,x,z,"MEMRESERVE",0,0))return 5;
 }
 I end=a+na,depth=0,path[32],flags=0,reg=0,budget=500000;
 U start=0,stop=0;
 I model=0,compat=0,rootChild=0;
 static const char stockModel[]="Liuqin based on Qualcomm Technologies, Inc SM8475";
 static const char stockCompat[]="qcom,cape-mtp\0qcom,cape\0qcom,mtp";
 static const char linuxModel[]="Xiaomi Pad 6 Pro";
 static const char linuxCompat[]="xiaomi,liuqin\0qcom,sm8475";
 #define EXACT(str) (len==sizeof(str)&&eqbounded(v,str,sizeof(str)))
 while(end-a>=4 && budget--){
  I op=word(b+a);a+=4;
  if(op==4)continue;
  if(op==9){
   if(!model||model!=compat)return 14;
   if(depth||a!=end||(flags&511)!=511)return 6;
   if(!report.splash||(flags&0x3f800)!=0x3f800)return 23;
   if((flags&1536)==1536&&start<stop&&report.count>=CAPACITY)return 30;
   if((flags&1536) && ((flags&1536)!=1536||start>=stop||!push(&report,start,stop-start,"INITRD",0,0)))return 7;
   if(!(flags&1536))report.unknown=1;
   // Complete the display checks even if drawing is inhibited.
   if(unsafe)return UNSAFE_DESC;
   // A memory node is not necessarily an address-translating bus.
   // These are hints for a hypothetical 2+2 encoding, never permissions.
   if(regHint)return regHint;
#ifdef LAB_GUARD
   if(model!=2 || pc!=0xa8080000ULL || addr!=0xb7dfd000ULL ||
      addr+n>0xb7ffe000ULL || start!=0xb7ffe000ULL || stop!=0xb7ffe033ULL ||
      report.children!=1 || !report.ebuff || report.props || report.unknown ||
      report.hit!=1 || report.conflict)return 60;
   I coverage=0;
   for(I i=0;i<report.count;i++){
    const Row *row=&report.table[i];
    if(row->lo<FB && row->hi>0xa8080000ULL){
     if(eq((const B*)row->name,"RAM")){
      if(row->lo>pc || row->hi<LIMIT || ++coverage!=1)return 60;
     }else if(!eq((const B*)row->name,"INITRD"))return 60;
    }
   }
   return coverage==1?0:60;
#elif defined(FD_SCAN)
   if(model!=2||pc!=0xa8080000ULL||addr!=0xb7dfd000ULL||
      start!=0xb7ffe000ULL||stop!=0xb7ffe033ULL||report.count!=50||
      report.children!=1||!report.ebuff||report.props||report.unknown||
      report.hit!=1||report.conflict)return 60;
   for(I i=0;i<report.count;i++){
    const Row *row=&report.table[i];
    if(row->lo==0xf1400000ULL&&row->hi==HI&&row->name[0]=='R'&&
       row->name[1]=='A'&&row->name[2]=='M'&&!row->name[3])return scan_fd();
   }
   return 60;
#else
   return show(&report,addr,n,pc,model);
#endif
  }
  if(op==1){
   if(depth==1&&(!model||model!=compat))return 14;
   if(depth==32)return TOO_DEEP;
   const B*name=b+a;
   while(a<end&&b[a])a++;
   if(a==end)return UNTERMINATED;
   a=(a+4)&~3U;if(a>end)return BAD_PAD;
   I kind=OTHER;
   if(depth)childSeen[depth-1]=1;
   childSeen[depth]=0;
   if(!depth){if(flags)return SECOND_ROOT;if(*name)return ROOT_NAME;kind=ROOT;flags=1;}
   else if(depth==1){
    rootChild=1;
    if(eq(name,"reserved-memory")){if(flags&16)return DUP_RSV;flags|=16;kind=RSV;}
    else if(eq(name,"chosen")){if(flags&32)return DUP_CHOSEN;flags|=32;kind=CHOSEN;}
    else if(eq(name,"memory")||(*name=='m'&&name[1]=='e'&&name[2]=='m'&&name[3]=='o'&&name[4]=='r'&&name[5]=='y'&&name[6]=='@'))kind=MEM;
   }else if(path[depth-1]==CHOSEN&&eq(name,"framebuffer@b8000000")){
    if(flags&2048)return 24;
    flags|=2048;kind=DISPLAY;
   }else if(path[depth-1]==RSV)kind=REGION;
   else if(path[depth-1]==REGION)return REGION_CHILD;
   else if(path[depth-1]==MEM||path[depth-1]==MEMDESC){
    if(!*name)return 12;
    kind=MEMDESC;
#ifndef FD_SCAN
    report.unknown=1;
#endif
    if(path[depth-1]==MEM&&eq(name,"ebuff")){
     if(report.ebuff)unsafe=1;
     report.ebuff=1;ebDepth=depth+1;
    }else if(ebDepth)unsafe=1;
    if(!report.children){
     I i=0;
     for(;i<30&&name[i];i++){
      B c=name[i];
      report.childName[i]=(c>='a'&&c<='z')?c-32:
        ((c>='A'&&c<='Z')||(c>='0'&&c<='9'))?c:'-';
     }
     report.childName[i]=0;
    }
    report.children++;
    for(const B *p=name;*p;p++)if(*p=='@')unsafe=1;
   }
   if(kind==REGION||kind==MEM){reg=0;splash=kind==REGION&&eq(name,"splash_region@b8000000");}
   path[depth++]=kind;continue;
  }
  if(!depth)return op==2?9:op==3?OUTSIDE_PROP:OUTSIDE_TOKEN;
  I kind=path[depth-1];
  if(op==2){
   if(kind==REGION && reg!=1)return splash?27:10;
   if(kind==MEM && reg!=3)return 11;
   if(depth==ebDepth)ebDepth=0;
   depth--;continue;
  }
  if(op!=3||end-a<8)return 12;
  I len=word(b+a),off=word(b+a+4);a+=8;
  if(len>end-a||off>=ns)return 12;
  const B*k=b+s+off,*v=b+a;
  I j=0;while(j<ns-off&&j<128&&k[j])j++;
  if(j==ns-off||j==128)return 12;
  a=(a+len+3)&~3U;if(a>end)return 12;
  I bit=0;
  if(depth==1&&rootChild)return LATE_ROOT_PROP;
  if((kind==MEM||kind==MEMDESC)&&childSeen[depth-1])return 12;
  if(kind==MEMDESC){
   // Do not merge descendant properties into RAM ranges or parent state.
   if(!j)return 12;
   I idx=metadata_index(k);
   if(ebDepth==depth&&eq(k,"reg")){
    if(regHint||!len||len%16||len>16*256){unsafe=1;continue;}
    regHint=52;
    for(I pos=0;pos<len;pos+=16){
     U x=wide(v+pos),z=wide(v+pos+8);
     if(!z||x+z<x){unsafe=1;break;}
     if(overlap(x,z))regHint=53;
    }
   }else if(idx>=9||(idx<5?(!len||v[len-1]):len!=4))unsafe=1;
   else if(ebDepth==depth){
    if(report.seen&(1U<<idx))unsafe=1;
    report.seen|=1U<<idx;report.lens[idx]=len;report.props++;
   }
   continue;
  }
  if(kind==DISPLAY){
   if(eq(k,"compatible")){if(len!=19||!eqbounded(v,"simple-framebuffer",19))return 24;bit=4096;}
   if(eq(k,"reg")){if(len!=16||wide(v)!=FB||wide(v+8)!=LIMIT-FB)return 24;bit=8192;}
   if(eq(k,"width")){if(len!=4||word(v)!=1800)return 24;bit=16384;}
   if(eq(k,"height")){if(len!=4||word(v)!=2880)return 24;bit=32768;}
   if(eq(k,"stride")){if(len!=4||word(v)!=7200)return 24;bit=65536;}
   if(eq(k,"format")){if(len!=9||!eqbounded(v,"a8r8g8b8",9))return 24;bit=131072;}
   if(eq(k,"status"))return 24;
  }else if((kind==ROOT||kind==RSV)&&(eq(k,"#address-cells")||eq(k,"#size-cells"))){
   if(len!=4||word(v)!=2)return 13;
   bit=(kind==ROOT?2:64)*(eq(k,"#size-cells")?2:1);
  }else if(kind==ROOT&&eq(k,"compatible")){
   if(compat)return 19;
   compat=EXACT(linuxCompat)?1:EXACT(stockCompat)?2:0;
   if(!compat)return 14;
   bit=8;
  }else if(kind==ROOT&&eq(k,"model")){
   if(model)return 19;
   model=EXACT(linuxModel)?1:EXACT(stockModel)?2:0;
   if(!model)return 14;
  }else if(kind==RSV&&eq(k,"ranges")){if(len)return 13;bit=256;}
  else if(kind==CHOSEN&&(eq(k,"linux,initrd-start")||eq(k,"linux,initrd-end"))){
   if(len!=4&&len!=8)return 7;
   U value=len==8?wide(v):word(v);
   if(eq(k,"linux,initrd-start")){start=value;bit=512;}else{stop=value;bit=1024;}
  }else if(kind==CHOSEN&&eq(k,"linux,usable-memory-range"))return 15;
  else if(kind==MEM&&eq(k,"device_type")){
   if(len!=7||!eqbounded(v,"memory",7)||(reg&2))return 11;
   reg|=2;
  }else if((kind==MEM||(kind==REGION&&splash))&&eq(k,"status"))return splash?27:29;
  else if(kind==REGION&&eq(k,"size"))return splash?27:28;
  else if((kind==REGION||kind==MEM)&&eq(k,"reg")){
   if((reg&1)||!len||len%16)return splash?27:16;
   reg|=1;
   for(I i=0;i<len;i+=16){
    U x=wide(v+i),z=wide(v+i+8);
    if(kind==MEM&&!z){report.unknown=1;continue;}
    if(report.count>=CAPACITY)return 30;
    if(!push(&report,x,z,kind==MEM?"RAM":splash?"SPLASH":x==0xf8700000?"RMTFS":x==0xa7000000?"RAMOOPS":"RESERVED",kind==MEM,splash))return (splash || (kind==REGION && z && x+z>=x && x<LIMIT && x+z>FB))?27:17;
   }
  }
  if(bit&flags)return 19;
  flags|=bit;
 }
 return 12;
}



#ifdef LAB_GUARD
I admit(const B*b,U pc){
 if(check(b,(U)b,pc))return 1;
 // Only the exact synthetic fixture has known ownership in this lab.
 extern const B fixture_start[],fixture_end[];
 U size=(U)fixture_end-(U)fixture_start;
 if(word(b+4)!=size)return 2;
 for(U i=0;i<size;i++)if(b[i]!=fixture_start[i])return 3;
 return 0;
}
#else
// Before the stack is safe and on any vector, assembly goes directly to reset.
// Only a normal parser return may ask for an additional bounded wait.
_Static_assert(SECONDS == 24, "timing profile");
I timed_check(const B*b,U addr,U pc){
 I rc=check(b,addr,pc);
 if(rc==0||rc==21||rc==22||rc==25||rc==26)return rc;
 // General parse failures use their code as seconds except for
 // 16 (reserved for display), 28, 29 and 30. No delay on timer faults.
 I delay=rc;
 if(rc==23||rc==24||rc==27)delay=16;
 else if(rc==16)delay=21;
 else if(rc==28)delay=22;
 else if(rc==29)delay=23;
 else if(rc==30)delay=20;
 if(rc>=TOO_DEEP&&rc<=LATE_ROOT_PROP){
  delay=25+(rc-TOO_DEEP);
  if(rc==UNTERMINATED)delay=37;
  if(rc==ROOT_NAME)delay=38;
 }
 else if(rc==52||rc==53)delay=39+(rc-52);
 else if(delay>=SECONDS)return rc;
 U hz;__asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
 if(hz<1000||hz>1000000000)return 25;
 U start=ticks();
 for(I i=0;i<delay;i++)if(!wait_second(start,hz,i))return 26;
 return rc;
}
#endif
