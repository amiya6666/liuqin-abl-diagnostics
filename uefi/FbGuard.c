/* AArch64 DXE RAM-only experiment. No file, block, variable, or panel calls.
   No firmware logging. Refuse a missing or ambiguous reserved descriptor. */
typedef unsigned long long U;
typedef unsigned int I;
typedef struct { I type,pad; U pa,va,pages,attr; } Desc;
typedef struct { U header[3],skip[4]; U (*map)(U*,Desc*,U*,U*,I*); } Boot;
typedef struct { U header[3],skip[10]; void (*reset)(I,U,U,void*); } Runtime;
typedef struct { U header[3],skip[8]; Runtime *rt; Boot *bs; } System;
#define BASE 0xb8000000ULL
#define END (BASE + 7200ULL * 2880)
#define ERROR ((1ULL<<63)|3)
static int valid(unsigned char *data,U n,U step){
 if(step<sizeof(Desc)||step>1024||(step&7)||!n||n%step)return 0;
 int match=0;
 for(U p=0;p<n;p+=step){
  Desc*d=(Desc*)(data+p);
  if(!d->pages || d->pages>((~0ULL-d->pa)>>12))return 0;
  U end=d->pa+(d->pages<<12);
  if(end<=BASE || d->pa>=END)continue;
  int exact=d->pa==BASE && end==BASE+0x2b00000;
  int coalesced=d->pa==0xa8000000 && end==0xe8800000 && d->attr==0x100f;
  if(d->type!=0 || (!exact&&!coalesced) ||
     (d->attr & (0x2000ULL|0x20000ULL|0x8000000000000000ULL)))return 0;
  match++;
 }
 return match==1;
}
static U scratch[4096];
static U now(void){U v;__asm__ volatile("isb; mrs %0,cntvct_el0":"=r"(v));return v;}
__attribute__((noreturn)) static void reset(void){
 __asm__ volatile("dsb sy; mov x0,#9; movk x0,#0x8400,lsl #16; smc #0":::"x0","x1","x2","x3","memory");
 for(;;)__asm__ volatile("wfi");
}
static int mapped(void){
 U el,p;
 __asm__ volatile("mrs %0,CurrentEL":"=r"(el));
 for(U a=(BASE+136*7200+772*4)&~4095ULL;a<BASE+400*7200;a+=4096){
  if(el==4)__asm__ volatile("at s1e1w,%1; isb; mrs %0,par_el1":"=r"(p):"r"(a):"memory");
  else if(el==8)__asm__ volatile("at s1e2w,%1; isb; mrs %0,par_el1":"=r"(p):"r"(a):"memory");
  else return 0;
  if((p&1)||((p&0x0000fffffffff000ULL)!=a))return 0;
 }
 return 1;
}
/* Fixed-mode diagnostic GOP. No controller initialization or disk I/O.
   Only BufferToVideo and VideoFill inside the test strip are implemented. */
#include <Uefi.h>
#include <Protocol/GraphicsOutput.h>
typedef EFI_GRAPHICS_OUTPUT_PROTOCOL GOP;
typedef EFI_GRAPHICS_OUTPUT_MODE_INFORMATION Info;
typedef EFI_GRAPHICS_OUTPUT_BLT_PIXEL Pixel;
static EFI_BOOT_SERVICES *bs;
static EFI_GUID guid=EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
static Info info={0,1800,2880,PixelBlueGreenRedReserved8BitPerColor,{0,0,0,0},1800};
static EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE mode={1,0,&info,sizeof(info),BASE,END-BASE};
static GOP gop;
static EFI_STATUS EFIAPI query(GOP *g,UINT32 m,UINTN *size,Info **copy){
 if(g!=&gop||m||!size||!copy)return EFI_INVALID_PARAMETER;
 EFI_STATUS r=bs->AllocatePool(EfiBootServicesData,sizeof(info),(void**)copy);
 if(EFI_ERROR(r))return r;
 *size=sizeof(info);
 for(UINTN i=0;i<sizeof(info);i++)((volatile UINT8*)*copy)[i]=((UINT8*)&info)[i];
 return EFI_SUCCESS;
}
static EFI_STATUS EFIAPI fixed(GOP*g,UINT32 m){
 return g==&gop&&!m?EFI_SUCCESS:EFI_UNSUPPORTED;
}
static EFI_STATUS EFIAPI blt(GOP*g,Pixel *buf,EFI_GRAPHICS_OUTPUT_BLT_OPERATION op,
 UINTN sx,UINTN sy,UINTN x,UINTN y,UINTN w,UINTN h,UINTN delta){
 if(g!=&gop||!buf||!w||!h||x<772||x>=1028||y<136||y>=160||w>1028-x||h>160-y)return EFI_INVALID_PARAMETER;
 if(op!=EfiBltVideoFill && op!=EfiBltBufferToVideo)return EFI_UNSUPPORTED;
 if(sx||sy||(delta&&delta!=w*4))return EFI_UNSUPPORTED;
 for(UINTN j=0;j<h;j++)for(UINTN i=0;i<w;i++){
  Pixel p=buf[op==EfiBltVideoFill?0:j*w+i];
  ((volatile UINT32*)BASE)[(y+j)*1800+x+i]=0xff000000U|((UINT32)p.Red<<16)|((UINT32)p.Green<<8)|p.Blue;
 }
 return EFI_SUCCESS;
}
static GOP gop={query,fixed,blt,&mode};
static void publish(EFI_SYSTEM_TABLE*st){
 bs=st->BootServices;
 EFI_HANDLE handle=NULL;
 if(EFI_ERROR(bs->InstallProtocolInterface(&handle,&guid,EFI_NATIVE_INTERFACE,&gop)))reset();
 GOP *found=NULL;
 if(EFI_ERROR(bs->HandleProtocol(handle,&guid,(void**)&found))||found!=&gop)reset();
 Info *copy=NULL;UINTN n=0;
 if(found->QueryMode(found,0,&n,&copy)||!copy||n!=sizeof(info)||copy->PixelsPerScanLine!=1800||bs->FreePool(copy))reset();
 Pixel pixel={0,0,0,0};
 if(found->Blt(found,&pixel,EfiBltVideoFill,0,0,771,136,1,1,0)!=EFI_INVALID_PARAMETER||
 found->Blt(found,&pixel,EfiBltVideoFill,0,0,772,136,~(UINTN)0,1,0)!=EFI_INVALID_PARAMETER||
 found->Blt(found,&pixel,EfiBltVideoFill,0,0,1027,159,2,1,0)!=EFI_INVALID_PARAMETER||
 found->Blt(found,&pixel,EfiBltVideoToBltBuffer,0,0,772,136,1,1,0)!=EFI_UNSUPPORTED)reset();
}
static void show(I k){
 Pixel bg={0x63,0x46,0x19,0},fg={0xbb,0xcf,0x38,0};
 if(gop.Blt(&gop,&bg,EfiBltVideoFill,0,0,772,136,256,24,0)||
    gop.Blt(&gop,&fg,EfiBltVideoFill,0,0,772+(k%8)*32,136,32,24,0))reset();
}

typedef unsigned char B;
#define FB BASE
#include "../src/fb_text.h"

// Text rows 4..6 only, below the original GOP heartbeat strip.
static void banner(I seconds){
 rect(90,272,1620,128,0xff0c1728U);
 text(0,4,"LIUQIN UEFI DXE    OFFLINE TEST",0xff51e2c1U);
 text(0,5,"FB",0xffe5eef9U);hex(4,5,BASE,0xffe5eef9U);
 text(14,5,"1800X2880  STRIDE 7200  BGRX",0xffe5eef9U);
 char msg[3]={'0'+seconds/10,'0'+seconds%10,0};
 text(0,6,msg,0xffffb864U);text(3,6,"SEC TO RESET",0xff51e2c1U);
}
static void sync_rows(I first,I end){
 U ctr;
 __asm__ volatile("mrs %0,ctr_el0":"=r"(ctr));
 U step=4ULL<<((ctr>>16)&15);
 if(step<16||step>2048)reset();
 for(U a=(BASE+first*7200)&~(step-1);a<BASE+end*7200;a+=step)
  __asm__ volatile("dc cvac,%0"::"r"(a):"memory");
 __asm__ volatile("dsb sy":::"memory");
}
U entry(void*image,System*s){
 (void)image;
 if(!s||s->header[0]!=0x5453595320494249ULL||!s->bs||!s->bs->map)reset();
 U n=sizeof(scratch),key=0,step=0,f=0;I ver=0;
 if(s->bs->map(&n,(Desc*)scratch,&key,&step,&ver)||n>sizeof(scratch)||ver!=1||
    !valid((unsigned char*)scratch,n,step)||!mapped())reset();
 __asm__ volatile("mrs %0,cntfrq_el0":"=r"(f));
 if(f<1000||f>1000000000)reset();
 publish((EFI_SYSTEM_TABLE*)s);
 U t=now();
 for(I i=0;i<96;i++){
  show(i);
  sync_rows(136,160);
  if(!(i%4)){banner(24-i/4);sync_rows(272,400);}
  __asm__ volatile("dsb sy":::"memory");
  U budget=200000000;
  while(now()-t<f*(i+1)/4){
   if(!--budget)reset();
   __asm__ volatile("yield");
  }
 }
 reset();
}
