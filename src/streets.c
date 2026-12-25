/* SPDX-License-Identifier: Apache-2.0
 * The ST018 transforms a moving 3-D road strip, projects the scenery and
 * writes opaque triangles directly to the PS1 GPU. No host drawing calls.
 */
#define BASE ST018_DRAM_BASE
#include "board.h"
struct Route { int16_t bend,slope,width; uint16_t scenery; };
#ifdef NSFU_CITY
#include "downtown.h"
#else
typedef struct { int x,y,w,s,id,flags; } Slice;
static Slice line[32];
static int front, horizon;
static const int *inv;

static void sky(int scroll) {
#ifdef NATIVE_480
    // Follow the steering angle by panning an RGB565 backdrop in Dreamcast VRAM.
    PORT(PVR2_BASE+0x50)=(unsigned)bound(96-scroll,0,192)*4;
    GP0=0x02000000; GP0=0; GP0=rawxy(640,480);
#else
    for(int j=0;j<16;j++) {
        unsigned color=0x060c24u+j*0x030306u;
        rect(0,j*7,320,7,color);
    }
    rect(0,112,320,128,0x151427);
    for(unsigned j=0;j<77;j++) {
        unsigned seed=(j+913u)*2654435761u;
        rect(((seed>>11)+scroll)&511,(seed>>20)&63,1,1,0x979ad2);
    }
    int moon=247+(scroll>>2);
    for(int y=-9;y<=9;y++) {
        int r=9-((y*y*13)>>7);
        rect(moon-r,40+y,r+r+1,1,0xffecac);
    }
    for(int layer=0;layer<2;layer++) {
        for(unsigned i=0;i<38;i++) {
            unsigned n=(i*33289u+layer*943u)*203619u;
            int x=((i*14+(scroll*(1<<layer)))&511)-32;
            int w=10+((n>>24)&7), height=10+((n>>13)&(layer?31:47));
            int y=100-height;
            rect(x,y,w,height+7,layer?0x10152c:0x292541);
            if(n&4) { rect(x+3,y-6,1,7,0x202238); rect(x+3,y-6,1,1,0xff3364); }
            for(int row=y+3;row<92;row+=4) {
                unsigned k=(n>>(row&15));
                if(k&1) rect(x+2,row,3+(k&4),1,layer?0x497fb0:0x755986);
                if(k&8) rect(x+w-4,row,2,1,0xf1ae86);
            }
        }
    }
#endif
}

#ifdef NATIVE_480
static void asphalt(Slice a, Slice b, int side) {
    // The texture page at x=640 never intersects the displayed 640x480 rectangle.
    // Split the strip at its centre to stay inside the GPU triangle extent.
    int p=bound(a.x,-100,420), q=bound(b.x,-100,420);
    int x=bound(a.x+side*a.w,-90,410), z=bound(b.x+side*b.w,-90,410);
    unsigned shade=JOB->mode ? 0x808080 : ((a.id&1)?0x41486e:0x3b4264);
    GP0=0x2c000000|RGB(shade);
    GP0=xy(p,a.y); GP0=0x3f00;
    GP0=xy(q,b.y); GP0=0x010a0000;
    GP0=xy(x,a.y); GP0=0x3f3f;
    GP0=xy(z,b.y); GP0=0x003f;
}
#endif

static void road(int side,Slice a,Slice b) {
    int x=a.x+side*a.w, z=b.x+side*b.w;
    int u=1+(a.s>>2), v=1+(b.s>>2);
    quad(xy(x,a.y),xy(z,b.y),xy(x+side*u,a.y),xy(z+side*v,b.y),
         (a.id&1)?0xe85d83:0xbdd6e2);
    int l=a.x+side*(a.w>>1), m=b.x+side*(b.w>>1);
    if(a.id&1) quad(xy(l,a.y),xy(m,b.y),xy(l+u/2+1,a.y),xy(m+v/2+1,b.y),0x90a7cc);
    if(a.s>=3) {
        int p=a.x+side*((a.w*7)>>3), q=b.x+side*((b.w*7)>>3);
        quad(xy(p,a.y),xy(q,b.y),xy(p+u,a.y),xy(q+v,b.y),
             (a.id&2)?0x434569:0x323955);
    }
    quad(xy(x+side*u,a.y),xy(z+side*v,b.y),xy(x+side*u,a.y-a.s),xy(z+side*v,b.y-b.s),
         (a.id&1)?0x444058:0x292e47);
    quad(xy(x+side*u,a.y-a.s),xy(z+side*v,b.y-b.s),xy(x+side*u,a.y-a.s-2),xy(z+side*v,b.y-b.s-2),
         side>0?0x3cadce:0xfe5b96);
}

static void city(Slice a,int side) {
    int s=a.s, x=a.x+side*(a.w+1+(s>>2));
    if(x < -3*s || x>320+3*s) return;
    int bits=side<0 ? a.flags : a.flags>>1;
    unsigned neon=side<0?0xff659b:0x55c7ef;
    if(bits&4) {
        unsigned h=(a.id*317u+side*199u);
        int height=(a.flags>>(side<0?4:9))&31;
        int w=s*5, y=a.y-(height?bound(height*3,5,28):8+(int)(h&7))*s;
        int l=side<0?x-w:x;
        rect(l,y,w,a.y-y,0x191a35);
        rect(l,y,w,1+(s>>2),neon);
        for(int j=y+2*s;j<a.y-2*s;j+=2*s) {
            rect(l+s,j,3*s,s,((j>>3)&1)?0x373b6a:0x293660);
            rect(l+s,j,2*s,1,neon);
        }
        rect(l,a.y-3*s,w,s,side<0?0xab2e77:0x22699e);
        rect(l+s,a.y-3*s,3*s,1+(s>>2),0xffdcab);
    }
    if(bits&1) {
        int t=a.y-((a.flags&(side<0?16384:32768))?9:6)*s, lamp=x-side*s;
        rect(x,t,1+(s>>3),a.y-t,0x69749e);
        rect(side<0?x:lamp,t,s,1+(s>>3),0xc3ecff);
        GP0=0xe1000020;
        glow(lamp-s,t-(s>>1),s*2,1+s,0x302037);
        glow(lamp-(s>>1),t-(s>>2),s,1+(s>>1),0x8f5845+JOB->street*0x0e0c02);
        rect(lamp-(s>>2),t,1+(s>>1),1+(s>>3),0xfffbc9);
        glow(lamp-(s>>1),a.y,s,2*s,0x211934);
        GP0=0xe1000000;
    }
}

static void vehicle(int gap,int lane,unsigned color) {
    // Camera trails the player by 8 m. Drop cars behind its near plane.
    int z=gap+2048;
    if(z<1152 || z>54000) return;
    int k=bound((gap+front)>>11,0,28), f=bound(gap+front-k*2048,0,2048);
    int s=(inv[z>>5]*200)>>13; // pixels per metre
    int x=line[k].x+(((line[k+1].x-line[k].x)*f)>>11)+((lane*s)>>8);
    int y=line[k].y+(((line[k+1].y-line[k].y)*f)>>11);
    if(x+s<0 || x-s>319) return;
    rect(x-s,y-s,2*s,s,0x0a0d19);
    rect(x-s,y-s,2*s,(s*3>>2)+1,color);
    rect(x-(s*3>>2),y-(s*5>>2),s*3>>1,s>>1,0x131831);
    rect(x-s,y-s+1,1+(s>>1),1+(s>>2),0xff333d);
    rect(x+(s>>1),y-s+1,1+(s>>1),1+(s>>2),0xff333d);
    rect(x-(s>>2),y-(s>>1),1+(s>>1),1+(s>>3),0xffe4bd);
}

static void project(void) {
    const struct Route *path=(const struct Route *)(BASE+JOB->road);
    inv=(const int *)(BASE+JOB->inverse);
    int n=JOB->count, start=JOB->segment, relative=JOB->lateral;
    int steer=JOB->steer>>8;
    front=JOB->distance&2047;
#ifdef HOLD_VIEW
    start=0; front=0;
#endif
    int j=start, direction=0, x=0, rise=0;
    int shake=JOB->shake*((JOB->frame&1)?1:-1);
    horizon=88+shake;
    sky((-steer*2)-((relative*5)>>8));
    for(int i=0;i<31;i++) {
        struct Route r=path[j];
        int z=2048-front+i*2048;
        int iz=inv[bound(z>>5,28,2047)];
        int s=bound((iz*200+4096)>>13,1,60);
        int shift=(((x-relative)*iz)>>12)*25>>6;
        int y=horizon+((((910-rise)*iz)>>12)*25>>6);
        line[i]=(Slice){bound(160+shift-steer,-400,720),bound(y,60,420),
            bound((r.width*s*655)>>16,2,490),s,j,r.scenery};
        if(line[i].w+mag(line[i].x)>960) line[i].w=960-mag(line[i].x);
        direction=bound(direction+bound(r.bend,-220,220),-960,960);
        x+=direction*2;
        rise+=bound((r.slope*655)>>8,-130,130);
        if(++j==n) j=0;
    }
    // Add a sample before the current segment to cover the complete near field.
    for(int i=29;i>=-1;i--) {
        Slice a=i<0?line[0]:line[i], b=line[i+1];
        if(i<0) { a.y=300; a.w=480; a.s=60; a.x=160-((relative*60)>>8)-steer; }
        if(a.y<=b.y && i>=0) { if(a.y<b.y) a.y=b.y; }
        if(a.y!=b.y) {
#ifdef NATIVE_480
            asphalt(a,b,-1); asphalt(a,b,1);
#else
            quad(xy(a.x-a.w,a.y),xy(b.x-b.w,b.y),xy(a.x+a.w,a.y),xy(b.x+b.w,b.y),
                 (a.id&1)?0x292d46:0x272a42);
#endif
            for(int sign=-1;sign<=1;sign+=2) road(sign,a,b);
            if(a.id==0 && i>=0)
                rect(a.x-a.w,a.y,2*a.w,1+(a.s>>2),0xf4eec4);
            else if(a.id&1)
                quad(xy(a.x,a.y),xy(b.x,b.y),xy(a.x+1+(a.s>>3),a.y),xy(b.x+1+(b.s>>3),b.y),0xdab690);
        }
        if(i>=0) { city(a,-1); city(a,1); }
    }
    int gap=JOB->opponent-JOB->distance;
    vehicle(JOB->traffic-JOB->distance,-900+JOB->avoidance*75,0x68acc2);
    vehicle(gap,JOB->rival_lane,0xf88430);
    if(JOB->wake) {
        for(int side=-1;side<=1;side+=2) {
            int off=(JOB->frame*13)&63;
            for(int i=0;i<JOB->wake;++i) {
                int len=JOB->wake*5, y=118+((i*37+off)&95);
                int x=160+side*(80+((i*27+off)&63));
                tri(xy(x,y),xy(x+side*len,y+len/3),xy(x+side*len,y+len/3+1),0x5b698e);
            }
        }
    }
    if(JOB->wind) {
        int dx=JOB->wind-4;
        for(int j=0;j<33;j++) {
            int x=(j*103+JOB->frame*dx)&511, y=(j*47+JOB->frame*7)&255;
            tri(xy(x,y),xy(x+dx,y+5),xy(x+dx+1,y+5),0x626c8a);
        }
    }
    JOB->horizon=horizon;
}
#endif
__attribute__((section(".boot"),noreturn))
void boot(void) {
    for(;;) {
        int seq=JOB->request;
        if(seq==JOB->reply) { IDLE(); continue; }
        FENCE();
#ifdef NSFU_PACK
        // The other direction needs the other program. swap.c starts it, and it finds the same request.
        if(JOB->back!=BACK) {
            register unsigned from __asm__("r0")=BASE+STREETS+(BACK?0:STREETS_BYTES);
            __asm__ volatile("mov r1,#0x4000\n\tsub pc,r1,%0"::"i"(0x4000-STREETS_SWAP),"r"(from):"r1");
            __builtin_unreachable();
        }
#endif
        project();
#ifdef NSFU_AUX19
        // Return the incident light plus a contribution from the highlights
        // actually queued on this road. The fixture has only a lamp band.
        volatile uint8_t *const bridge=(volatile uint8_t *)0x10000;
#ifdef NSFU_PACK
        *bridge=(uint8_t)(*bridge+2*streaks);
#else
        *bridge=(uint8_t)(*bridge+2*JOB->street);
#endif
#endif
        FENCE();
        JOB->reply=seq;
    }
}
