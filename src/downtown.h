/* SPDX-License-Identifier: Apache-2.0
 * ST018 camera and PS1 world pass. Coordinates in cm, focal length 400 pixels,
 * but for the camera at a jump, which looks back.
 * Never sample display VRAM as a texture. All six pages sit right of x=639. */
#pragma once
typedef struct { int16_t x,y,z; uint16_t uv; } Vertex;
typedef struct { unsigned page; Vertex v[4]; } Panel;
#ifdef NSFU_PACK
// For each panel the palette and the texture page of its picture, as the GPU takes them.
// While the picture is missing, look has dark colours and own the real ones. See pictures.h.
// A panel with a bit in boards stands across the street.
typedef struct { unsigned count; Panel panels[10]; unsigned look[10],own[10],boards,unused[33]; } Sector;
#else
typedef struct { unsigned count; Panel panels[16]; } Sector;
#endif
_Static_assert(sizeof(Sector)==580,"city layout");
#ifdef NSFU_PACK
#define STREET ((Sector *)SATURN_LOW_BASE)
#endif
typedef struct { int x,y,w,s; } Projected;
// NEAREST is for things beside the road, in steps of 12.5 cm. The road itself
// goes on to CLOSEST cm. Its last strip begins at least UNDER cm from the lens.
#ifdef NSFU_PACK
static const View *view=view_of;
#define LENS_Z view->lens
#define EYE view->eye
#define NEAREST 22
#define CLOSEST view->near
#define UNDER bound(CLOSEST,0,200)
#define FINE view->fine
#else
#define LENS_Z 800
#define EYE 300
#define NEAREST 31
#define CLOSEST (NEAREST*25/2+1)
#define UNDER 300
#define FINE 32767
#endif
#ifdef NSFU_PACK
static Ground *const line=NOTES->road+1;
#else
typedef struct { int x,z,h,w,dir,id,flags; } Ground;
static Ground road_samples[25];
static Ground *const line=road_samples+1;
#endif
static int center,horizon,front;
static const int *inv;

// While the player looks back, another program draws the street. It is this source with NSFU_BACK. The road runs
// the other way there, and what is on the right of a car lies on the left of the picture.
#ifdef NSFU_BACK
enum { BACK=1 };
#else
enum { BACK=0 };
#endif
#define FACING(n) (BACK?-(n):(n))

#if defined(NSFU_PACK) && defined(NSFU_AUX19)
// The GPU adds its offset to every corner. With this one the leftmost column and the highest row
// are zero. So a corner that lies between the limits takes two comparisons and no mask.
#define LEFTMOST (-185)
#define HIGHEST (-12)
#define OFFSET (0xe5000000|(LEFTMOST&2047)|(HIGHEST&2047)<<11)
__attribute__((noinline,used)) static unsigned moved_pt(int x,int y) {
    return rawxy(bound(x,LEFTMOST,830)-LEFTMOST,bound(y,HIGHEST,498)-HIGHEST);
}
// One shared copy. Inlined clamps took a kilobyte of the 16 KiB program RAM. A frame has 2,000
// corners, and every instruction costs almost 0.2 ms for all of them.
#ifdef __arm__
__attribute__((naked,noinline)) static unsigned pt(int x,int y) {
    __asm__("add r3,r1,%0\n\t"
            "cmp r3,#508\n\t"  // The last rows take the long way, for 511 does not fit into an instruction.
            "addlo r2,r0,%1\n\t"
            "cmplo r2,%2\n\t"
            "orrlo r0,r2,r3,lsl #16\n\t"
            "movlo pc,lr\n\t"
            "b moved_pt" :: "I"(-HIGHEST),"I"(-LEFTMOST),"I"(831-LEFTMOST));
}
#else
#define pt moved_pt
#endif
#else
static inline unsigned pt(int x,int y) {
    return rawxy(bound(x,-185,830),bound(y,-12,498));
}
#endif
#ifdef NSFU_BACK
static int focal;
#else
enum { focal=400 };
#endif
static inline int scale(int z) {
    return (inv[bound((z*41+256)>>9,NEAREST,2047)]*focal)>>5;
}
static inline int px(int cm,int s) { return ((cm*s)>>10)*41>>10; }
// Screen row of a height below the eye. Shared to save program memory.
__attribute__((noinline)) static int row(int cm,int s) { return horizon+px(cm,s); }
static inline Projected point(int x,int z,int h,int w) {
    int s=scale(z);
#ifdef NSFU_TA
    // Interpolate the reciprocal table near the lens. A single 12.5 cm
    // lookup step otherwise moves a foreground stripe six screen pixels.
    if(z>=CLOSEST && z<1800) {
        int q=z*41, k=q>>9, f=q&511;
        s=((inv[k]+(((inv[k+1]-inv[k])*f)>>9))*focal)>>5;
    }
#endif
    return (Projected){center+px(x,s),horizon+px(EYE-h,s),px(w,s),s};
}
// Move the near end of a strip up to the bottom edge of the picture.
__attribute__((noinline)) static int lower_edge(Projected *a,const Projected *b) {
    int mix=((480-b->y)*inv[a->y-b->y])>>8;
    a->w=b->w+(((a->w-b->w)*mix)>>8);
    a->x=b->x+(((a->x-b->x)*mix)>>8);
    a->s=b->s+(((a->s-b->s)*mix)>>8);
    a->y=480;
    return mix;
}
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
// It takes a whole command, for most colours are constants.
__attribute__((noinline)) static void flat(unsigned a,unsigned b,unsigned c,unsigned d,unsigned command) {
    GP0=command; GP0=a; GP0=b; GP0=c; GP0=d;
}
#define FLAT(rgb) (0x28000000|RGB(rgb))
#define quad(a,b,c,d,rgb) flat(a,b,c,d,FLAT(rgb))
#endif
#define UV(u,v) ((unsigned)(u)|((unsigned)(v)<<8))
// The GPU counts palettes in steps of 16 colors, 64 of them in a row of its memory.
static inline void textured(unsigned code,unsigned page,unsigned clut,
        unsigned a,unsigned b,unsigned c,unsigned d,unsigned u,unsigned v,unsigned l,unsigned r) {
    GP0=code;
    GP0=a; GP0=u|(clut<<16); GP0=b; GP0=v|(page<<16);
    GP0=c; GP0=l; GP0=d; GP0=r;
}
static inline void face(unsigned code,unsigned page,unsigned row,
        unsigned a,unsigned b,unsigned c,unsigned d,unsigned u,unsigned v,unsigned l,unsigned r) {
    textured(code,page,row<<6,a,b,c,d,u,v,l,r);
}
// Effects page. Mode 1 adds light, mode 2 subtracts shadows.
static void fx(int x,int y,int w,int h,unsigned color,int mode,int streak) {
    if(w<2 || h<2 || x+w<0 || x-w>=640 || y+h<0 || y-h>=480) return;
    int u=streak?128:0;
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
    // Fan the reflection over the wet road. Start partway into the mask
    // to put the brightest ripples close to the rear fascia.
    int top=streak?w-(w>>1):w, v=streak?20:0;
#else
    int top=w, v=0;
#endif
    face(0x2e000000|RGB(color),0x9a+(mode<<5),504,
         pt(x-top,y-h),pt(x+top,y-h),pt(x-w,y+h),pt(x+w,y+h),
         UV(u,v),UV(u+127,v),UV(u,127),UV(u+127,127));
}

#ifdef NSFU_TA
static inline unsigned roof_uv(int top,int bottom,unsigned a,unsigned b) {
    // Preserve the projected height of a window when the roof is above
    // the GPU's coordinate limit. Signs with rotated UVs retain both axes.
    if(top>=-12 || bottom<=-12 || (a&255)!=(b&255)) return a;
    int height=bottom-top,cut=-12-top;
    if(height>2047) { height>>=5; cut>>=5; }
    int delta=(int)(b>>8)-(int)(a>>8);
    int v=(int)(a>>8)+((delta*cut*inv[bound(height,1,2047)])>>16);
    return (a&255)|((unsigned)v<<8);
}
#endif

#ifdef NSFU_PACK
static void store_light(int x,int y,int s,int style);
#include "architecture.h"
#define city urban_city
#else
static void city(const Ground *g,int budget) {
    const Sector *sector=((const Sector *)SATURN_LOW_BASE)+g->id;
    int count=bound((int)sector->count,0,budget);
    for(int i=count-1;i>=0;i--) {
        const Panel *p=&sector->panels[i];
        unsigned page=p->page;
        if(page>=3) continue;
        // Top and bottom pairs share x/z. Preserve each vertex's supplied UV.
        const Vertex *v=p->v;
        int z0=g->z+v[0].z-((v[0].x*g->dir)>>10);
        int z1=g->z+v[1].z-((v[1].x*g->dir)>>10);
        if(z0<240 && z1<240) continue;
        int s0=scale(z0),s1=scale(z1);
        int a=center+px(g->x+v[0].x+((v[0].z*g->dir)>>10),s0);
        int b=center+px(g->x+v[1].x+((v[1].z*g->dir)>>10),s1);
        if((a<0 && b<0) || (a>=640 && b>=640) || a==b) continue;
        int above=300-g->h;
#ifdef NSFU_TA
        unsigned tint=g->z<4700?0x8f8b8c:g->z<8400?0x81838c:0x6c707e;
        int top0=horizon+px(above-v[0].y,s0),top1=horizon+px(above-v[1].y,s1);
        int base0=horizon+px(above-v[2].y,s0),base1=horizon+px(above-v[3].y,s1);
        if(base0<0 && base1<0) continue;
        face(0x2c000000|RGB(tint),page==2?0x9c:0x8c+2*page,501+page,
            pt(a,top0),pt(b,top1),pt(a,base0),pt(b,base1),
            roof_uv(top0,base0,v[0].uv,v[2].uv),roof_uv(top1,base1,v[1].uv,v[3].uv),
            v[2].uv,v[3].uv);
#else
        unsigned tint=g->z<6600?0x808080:0x676c79;
        face(0x2c000000|RGB(tint),page==2?0x9c:0x8c+2*page,501+page,
            pt(a,horizon+px(above-v[0].y,s0)),pt(b,horizon+px(above-v[1].y,s1)),
            pt(a,horizon+px(above-v[2].y,s0)),pt(b,horizon+px(above-v[3].y,s1)),
            v[0].uv,v[1].uv,v[2].uv,v[3].uv);
#endif
    }
}

#endif
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
#include "roadside.h"
#endif
#ifdef PICTURES_BASE
#include "pictures.h"
#endif
#ifdef NSFU_PACK
// 1 is the mouth of a side street, 2 has a rail behind the pavement. Decide
// from the course alone. A choice by view angle made rails come and go.
// Wide sections can accept a side street for two eight metre samples.
static int street_at(const struct Route *path,int id) {
    if(id<0) id+=JOB->count;
#ifdef NSFU_AUX19
    if(JOB->mode==2) return 2;
#endif
    int group=id & ~1;
    if(group && (group & 31)==8 && path[group].width>=930 && mag(path[group].bend)<95) return 1;
    return path[id].width<1020?2:0;
}
#endif
#ifdef NSFU_PACK
// Bit 0 when the rail continues toward the driver, bit 1 when it does ahead.
static int ramp(int full,int f) { return full==3?8:full==2?f:full?8-f:0; }
#endif
// The street word also holds the heights of the rail and of the barrier at
// both ends, in eighths.
static void road(Projected a,Projected b,int v0,int v1,int side,unsigned tint,int street) {
    int ax=a.x+side*a.w,bx=b.x+side*b.w;
    if((a.x<0 && b.x<0 && ax<0 && bx<0)||(a.x>=640 && b.x>=640 && ax>=640 && bx>=640)) return;
    // Subdivide both in depth and across the road near the camera.
#ifdef NSFU_TA
    // Keep each tile under the GPU clip span without splitting small strips.
    // The lane dash runs down the middle of the texture. Two triangles bend
    // it into a zigzag unless they meet there.
    int step=a.w>FINE?1:a.w>820?2:a.w>40?4:8;
#else
    int step=a.s>5100?2:8;
#endif
    int x=a.x,y=b.x,u=0;
#ifdef NSFU_TA
    // Give the paired centre stripes their own narrow perspective strip.
    // Otherwise an entire lane-width triangle controls their magnification.
    if(a.s>8600 && x>=-48 && x<=687) {
        int p=x+side*((a.w+32)>>6),q=y+side*((b.w+32)>>6);
        face(0x2c000000|RGB(tint),0x8a,500,pt(x,a.y),pt(y,b.y),pt(p,a.y),pt(q,b.y),
             UV(0,v0),UV(0,v1),UV(4,v0),UV(4,v1));
        x=p; y=q; u=4;
    }
#endif
    for(int f=step;f<=8;f+=step) {
        int p=a.x+((side*a.w*f)>>3),q=b.x+((side*b.w*f)>>3);
        int t=(255*f)>>3;
        if((x<640 || p<640 || y<640 || q<640) && (x>=0 || y>=0 || p>=0 || q>=0))
            face(0x2c000000|RGB(tint),0x8a,500,pt(x,a.y),pt(y,b.y),pt(p,a.y),pt(q,b.y),
                 UV(u,v0),UV(u,v1),UV(t,v0),UV(t,v1));
        x=p; y=q; u=t;
    }
    if((ax<-100 && bx<-100) || (ax>740 && bx>740)) return;
#ifdef NSFU_PACK
    int rail=(street>>4)&255,wall=street>>12;
    street&=15;
    // At openings in the curb, widen the asphalt and stop the sidewalk.
    // Normal sidewalk depth is 2.2 m with a 16 cm raised curb.
    int aw=(a.s*9)>>10,bw=(b.s*9)>>10;
    int ah=1+((a.s*5)>>13),bh=1+((b.s*5)>>13);
    if(street==1) {
        face(0x2c615d60,0x8a,500,pt(ax,a.y),pt(bx,b.y),
             pt(ax+side*aw*4,a.y),pt(bx+side*bw*4,b.y),
             UV(52,v0),UV(52,v1),UV(233,v0),UV(233,v1));
        return;
    }
    face(0x2c817977,0x9a,504,pt(ax,a.y-ah),pt(bx,b.y-bh),
         pt(ax+side*aw,a.y-ah),pt(bx+side*bw,b.y-bh),
         UV(0,192),UV(127,192),UV(0,255),UV(127,255));
    quad(pt(ax,a.y-ah),pt(bx,b.y-bh),pt(ax,a.y),pt(bx,b.y),0x4b5160);
    if(rail) {
        int far=bx+side*bw,near=ax+side*aw;
        face(0x2c988c83,0x9a,504,pt(near,a.y-ah-((ah*(rail&15)*5)>>3)),pt(far,b.y-bh-((bh*(rail>>4)*5)>>3)),
             pt(near,a.y-ah),pt(far,b.y-bh),UV(0,128),UV(127,128),UV(0,191),UV(127,191));
    }
#ifdef NSFU_AUX19
    if(wall) barrier_strip(ax,bx,a.y-ah,b.y-bh,a.s,b.s,side,v0,v1,wall);
#else
    (void)wall;
#endif
    ++JOB->sidewalks;
#else
    (void)street;
    int aw=1+(a.s>>7),bw=1+(b.s>>7);
    face(0x2c595352,0x9a,504,pt(ax,a.y),pt(bx,b.y),pt(ax+side*aw,a.y),pt(bx+side*bw,b.y),
         UV(0,192),UV(127,192),UV(0,255),UV(127,255));
    int ah=1+((a.s*3)>>10), bh=1+((b.s*3)>>10);
    face(0x2c888080,0x9a,504,pt(ax,a.y-ah),pt(bx,b.y-bh),pt(ax,a.y),pt(bx,b.y),
         UV(0,128),UV(127,128),UV(0,191),UV(127,191));
#endif
}

#ifdef NSFU_TA
// Queue wet-road highlights until all asphalt strips have been drawn.
// Short streaks start close to their source and fan out toward the camera.
#ifdef NSFU_PACK
static Highlight *const wet=NOTES->wet;
#else
typedef struct { int16_t x,y,s,tint; } Highlight;
static Highlight wet[20];
#endif
static int streaks;
#ifdef NSFU_PACK
static struct { int y,z; } lip; // The last crest: its row in the picture, and how far it is from the lens.
#define RAMP_HIDES(depth,row) ((depth)>lip.z && (row)>lip.y)
/* A hill hides the lamps behind its crest, and does not reflect them either. */
static __attribute__((noinline)) void crest(int y,int z) {
    lip.y=y; lip.z=z;
    for(Highlight *p=wet+streaks;p!=wet;) if((--p)->y>y) p->s=0;
}
#else
#define RAMP_HIDES(z,y) 0
#endif
#ifdef NSFU_PACK
static void store_light(int x,int y,int s,int style) {
    // Falloff texture fans away from the facade over the near lane.
    if(streaks<16 && s>=5 && (unsigned)(x+14)<668) {
        wet[streaks++]=(Highlight){x,y+2*s,s,2+style};
        ++JOB->wet_lights;
    }
}
static void crossing(Projected a,Projected b) {
    // Reflective inset ladder marking at the mouth of the cross street.
    for(int k=-7;k<8;k++) {
        int x=a.x+((a.w*k)>>3),z=b.x+((b.w*k)>>3);
        if((x<-60 && z<-60) || (x>640 && z>640)) continue;
        GP0=0x28000000|RGB(0x797c85);
        GP0=pt(x,a.y); GP0=pt(x+(a.w>>4),a.y);
        GP0=pt(z,b.y); GP0=pt(z+(b.w>>4),b.y);
    }
    ++JOB->intersections;
}
#endif
static void reflections(void) {
    for(int i=0;i<streaks;i++) {
        const Highlight *p=wet+i;
        int x=p->x,y=p->y,s=p->s,w=s*2,tail=y+6*s,flat=w;
        // Cool and warm lamps, then the eight signs.
        static const unsigned glow[]={0x56677c,0x805830,
            0x623a16,0x135492,0x293663,0x801d1c,0x206b93,0x775022,0x4c1f56,0x14706a};
        unsigned color=glow[p->tint];
        if(LENS_Z<0) {
            // So low, a pool of light lies flatter. A lamp that goes by fades within its last eight metres, because
            // the GPU takes no corner that is far outside of the picture.
            flat=(s*3)>>2;
            color=((color>>2)&0x3f3f3f)*bound((112-s)>>4,0,4);
        }
        if(p->tint>=2) tail=y+9*s;
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
        // A pool under the lamp head, over the road, kerb and pavement.
        else fx(x,y,s*6,flat,color,1,0);
#endif
        face(0x2e000000|RGB(color),0xba,504,
             pt(x-w,y-s),pt(x+w,y-s),pt(x-w-s,tail),pt(x+w+s,tail),
             UV(128,0),UV(255,0),UV(128,127),UV(255,127));
    }
}
#endif

static void lamp(Projected a,int side,int flags,int id) {
    int s=a.s>>8,x=a.x+side*a.w,y=a.y;
    if(s<2 || x < -s*5 || x>640+s*5) return;
    int h=y-7*s,tip=x-side*2*s,thick=1+(s>>3);
    int active=(flags>>(FACING(side)>0))&1;
    if(!active && (id&3)!=1) return;
    unsigned warm=(id&4)?0xffb864:0xb4d6ff;
    quad(pt(x,y),pt(x+thick,y),pt(x,h),pt(x+thick,h),0x404447);
    quad(pt(x,h+s),pt(x,h+s+thick),pt(tip,h),pt(tip,h+thick),0x646567);
    int size=s+(s>>2)+JOB->street;
    fx(tip,h,size*2,size+2,warm,1,0);
    if(s>=7) fx(tip,h,size,size>>1,0xffeeb9,1,0);
    quad(pt(tip-s/2,h),pt(tip+s/2,h),pt(tip-s/2,h+thick),pt(tip+s/2,h+thick),0xfffbe3);
#ifdef NSFU_TA
    if(s>=5 && streaks<20 && tip>-3*s && tip<640+3*s && (LENS_Z>=0 || s<=96))
        wet[streaks++]=(Highlight){tip,y,s,(id>>2)&1};
#else
    int highlight=a.x+side*((a.w*5)>>3);
    fx(highlight,y+s*2,s*3,s*5,(warm>>1)&0x7f7f7f,1,1);
#endif
}

#ifdef NSFU_PACK
#include "pursuit.h"
#else
static void vehicle(int gap,int lane,int traffic) {
    int z=800+((gap*100)>>8);
    if(z<460 || z>15500) return;
    int k=bound((gap+front)>>11,0,18), f=bound(gap+front-k*2048,0,2048);
    Ground *g=line+k;
    Projected a=point(g->x+(((g[1].x-g->x)*f)>>11)+((lane*100)>>8),z,
                      g->h+(((g[1].h-g->h)*f)>>11),0);
    int x=a.x,y=a.y,w=(a.s>>8)+1,h=(a.s*3>>9)+1;
    if(x+w<0 || x-w>=640) return;
    int v=traffic?192:128;
    fx(x,y,w*2,h>>1,0x404040,2,0);
    face(0x2d000000,0x9a,504,pt(x-w,y-h),pt(x+w,y-h),pt(x-w,y),pt(x+w,y),
         UV(128,v),UV(255,v),UV(128,v+63),UV(255,v+63));
    for(int side=-1;side<=1;side+=2){
        int lamp=x+side*(w*3>>2);
        fx(lamp,y-h/3,w,h/2,0x4e0502,1,0);
        fx(lamp,y+h/2,w>>1,h,0x2c0701,1,1);
    }
}

#endif

#if defined(NSFU_TA) && !(defined(NSFU_PACK) && defined(NSFU_AUX19))
// The ARM60 draws these on v19, see foreground.h.
// Both edges are in screen space. The lamp beam moves with the nose while
// a reflection trails the rear axle. The shadow uses a broad crop of the
// falloff mask to avoid isolated points under the tires.
static void patch(int x,int drift,int y,int w,int h,unsigned color,int kind) {
    int u=kind==0?34:kind>=2?128:0;
    int v=kind==0?37:0;
    int r=kind==0?93:u+127, bottom=bound(y+h,0,480);
    face(0x2e000000|RGB(color),kind==0||kind==3?0xda:0xba,504,
         rawxy(x-w,y-h),rawxy(x+w,y-h),rawxy(x+drift-w,bottom),rawxy(x+drift+w,bottom),
         UV(u,v),UV(r,v),UV(u,127-v),UV(r,127-v));
}
#endif

static void project(void) {
    const struct Route *path=(const struct Route *)(BASE+JOB->road);
#ifdef NSFU_PACK
    view=VIEW;
#endif
    inv=(const int *)(BASE+JOB->inverse);
#ifdef NSFU_PACK
    if(!BACK && JOB->room) {
        // The picture of the showroom lies in the place of the sky, 640 pixels wide instead of 1024. The ARM60
        // draws on it.
        PORT(PVR2_BASE+0x50)=0;
        PORT(PVR2_BASE+0x5c)=(1u<<20)|(479u<<10)|319;
#ifdef SATURN_VDP2_BASE
        *(volatile uint16_t *)SATURN_VDP2_BASE=0;
#endif
        GP0=0x02000000; GP0=0; GP0=rawxy(640,480);
        JOB->visible=0;
        return;
    }
    PORT(PVR2_BASE+0x5c)=(193u<<20)|(479u<<10)|319;
#endif
    int start=FROM(segment),n=JOB->count,relative=FACING(FROM(lateral));
    front=FROM(distance)&2047;
#ifdef HOLD_VIEW
    start=0; front=0;
#endif
#ifdef NSFU_PACK
    center=JOB->camera_x;
    horizon=JOB->camera_y;
#ifdef NSFU_BACK
    focal=JOB->focal;
#endif
    // motion.h has worked out where the sky and the towers are.
    PORT(PVR2_BASE+0x50)=(unsigned)JOB->sky;
#else
    int steer=bound(JOB->steer>>8,-17,17);
    center=320-steer;
    horizon=207+JOB->shake*((JOB->frame&1)?1:-1);
    PORT(PVR2_BASE+0x50)=(unsigned)bound(96+steer+((relative*3)>>8),0,192)*4;
#endif
#ifdef SATURN_VDP2_BASE
    volatile uint16_t *sky=(volatile uint16_t *)SATURN_VDP2_BASE;
#ifdef NSFU_PACK
    sky[1]=(uint16_t)JOB->towers;
    sky[2]=(uint16_t)JOB->roofs;
#else
    // Pan the tower plane faster than the sky.
    sky[1]=(192+steer*3+((relative*7)>>8))&1023;
    sky[2]=bound(207-horizon,-8,8)&255;
#endif
    sky[0]=1;
#endif
#ifdef PICTURES_BASE
    pictures(start,n);
#endif
    GP0=0x02000000; GP0=0; GP0=rawxy(640,480);
#if defined(NSFU_PACK) && defined(SATURN_VDP2_BASE)
    // Below the towers lies the dark ground. It hides the clouds.
    const unsigned ground=(unsigned)JOB->ground;
    GP0=0x02100808; GP0=ground; GP0=((480u<<16)|640)-ground;
#endif
    GP0=0xe1000200;
    GP0=JOB->mark;
#ifdef OFFSET
    GP0=OFFSET;
#endif
    // Behind the car the first sample is the end of its own sector.
    if(BACK) front=2048-front;
    int x=-((relative*100)>>8),z=LENS_Z-((front*100)>>8);
#ifdef NSFU_PACK
    z+=(JOB->camera_z*100)>>10;
#endif
    int dir=0,h=0,j=start;
#ifdef NSFU_TA
    streaks=0;
#ifdef NSFU_PACK
    lip.z=16383;
#endif
    // Camera follows the same fraction of a bend and grade as the car.
    // At a sector change the former second sample becomes the first.
    int bend=FACING(bound(path[j].bend,-220,220));
    dir=-((bend*front)>>11);
    x-=((((2*dir+bend)*400)>>10)*front)>>11;
    const int tilt=JOB->tilt; // So much of every slope the camera takes along.
    h=-(((FACING(path[j].slope)-tilt)*front)>>11)-JOB->lift;
#ifdef NSFU_BACK
    if(++j==n) j=0;
    const struct Route *last=&path[j];
    int before=j+1==n?0:j+1,wide=path[before].width;
#else
    int before=j?j-1:n-1;
    const struct Route *last=&path[before];
    int wide=last->width;
#endif
    int pd=dir-FACING(bound(last->bend,-220,220));
    // Barriers and kerbs read the sector number, so it needs its own.
    line[-1]=(Ground){x-(((pd+dir)*400)>>10),z-800,h+tilt-FACING(last->slope),wide,pd,before,0};
#endif
    // Every sample is the start of the sector with its number.
    for(int i=0;i<17;i++) {
        struct Route r=path[j];
        line[i]=(Ground){x,z,h,r.width,dir,j,r.scenery};
#ifdef NSFU_BACK
        if(--j<0) j=n-1;
        r=path[j];
#else
        if(++j==n) j=0;
#endif
        int next=bound(dir+FACING(bound(r.bend,-220,220)),-980,980);
        x+=((dir+next)*400)>>10;
        dir=next; z+=800; h+=FACING(r.slope)-tilt;
    }
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
    ground_pass();
#endif
    // Let PVR2 show through the gaps in the distant shoreline.
    Projected b=point(line[16].x,line[16].z,line[16].h,line[16].w);
#ifdef NSFU_TA
#ifdef NSFU_PACK
    int ahead=street_at(path,line[16].id-BACK),here=street_at(path,line[15+BACK].id);
    const int gaps=JOB->gaps;
#else
    enum { gaps=0 };
#endif
    for(int i=15;i>=-1;i--) {
        const Ground *g=line+i;
        const Ground *next=line+(i+1);
        const Ground *own=BACK?next:g; // Where the sector between them starts.
        int street=0;
#ifdef NSFU_PACK
        if(i>=0 && i<=15-(JOB->skyline_cut>>1)) city(own,i<6?10:i<10?6:3);
        // Lower the rail to the pavement where it starts and ends.
        int to=ahead,from=street_at(path,g->id-!BACK);
        street=ahead=here; here=from;
        int full=(from==2?1:0)|(to==2?2:0);
        if(street!=2) full=0;
#else
        if(i>=0) city(g,i<6?10:i<10?6:3);
#endif
        // Subdivide to 1 m under the camera, then 2 m, 4 m and 8 m. The lens at the bumper
        // may have the car's own sector behind it.
        // Texture phase belongs to the track, including the preceding sector.
        int away=i-(LENS_Z<0), step=away<1?1:away<3?2:away<5?4:8;
        // The end of a ramp hides what lies below it behind, and there is no road in a gap.
#ifdef NSFU_PACK
        const int gone=(unsigned)(own->id-JOB->gap)<(unsigned)gaps;
#else
        enum { gone=0 };
#endif
        for(int f=8-step;f>=0;f-=step) {
            int near=g->z+100*f;
            if((b.y>=480 && !gaps) || near<UNDER) break;
            Projected a=point(g->x+(((next->x-g->x)*f)>>3),near,
                g->h+(((next->h-g->h)*f)>>3),g->w+(((next->w-g->w)*f)>>3));
#ifdef NSFU_PACK
            if(a.y<b.y) crest(a.y,near);
#endif
            if(a.y>b.y && b.y<480 && !gone) {
                int v=255-((255*f)>>3),u=255-((255*(f+step))>>3);
                if(BACK) { v=255-v; u=255-u; }
                if(a.y>480) {
                    // Clip position and texture phase together at the lower edge.
                    int mix=lower_edge(&a,&b);
                    v=u+(((v-u)*mix)>>8);
                }
#else
    for(int i=15;i>=0;i--) {
        const Ground *g=line+i;
        city(g,i<6?15:i<10?8:3);
        int steps=i<2?4:i<4?2:1;
        for(int t=steps-1;t>=0;t--) {
            int f=steps==4?t:steps==2?t*2:0;
            int near=g->z+200*f;
            Projected a=point(g->x+(((g[1].x-g->x)*f)>>2),near,
                g->h+(((g[1].h-g->h)*f)>>2),g->w+(((g[1].w-g->w)*f)>>2));
            if(a.y>b.y && b.y<480) {
                int v=255-((255*f)>>2),u=v-(steps==4?63:steps==2?127:255);
#endif
#ifndef NSFU_TA
                int away=i;
#endif
                unsigned tint=away<2?0x87888b:away<6?0x737987:0x626978;
#ifdef NSFU_PACK
                if(away<4) tint+=(JOB->beam*0x020201);
#else
#ifndef NSFU_TA
                int street=0;
#endif
#endif
#ifdef NSFU_PACK
                street=(street&3)|(ramp(full,f)|ramp(full,f+step)<<4)<<4;
#endif
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
                for(int side=-1;side<=1;side+=2) {
                    int wall=street==1?0:barrier_height(own->id,FACING(side),BACK?8-f:f)|
                        barrier_height(own->id,FACING(side),BACK?8-f-step:f+step)<<4;
                    road(a,b,v,u,side,tint,street|wall<<12);
                }
#else
                road(a,b,v,u,-1,tint,street); road(a,b,v,u,1,tint,street);
#endif
#ifdef NSFU_PACK
                if((street&3)==1 && !(own->id&1) && i<6 && f==0) {
                    // Two metres from the start of the sector.
#ifdef NSFU_BACK
                    crossing(point(own->x+((g->x-own->x)>>2),own->z-200,own->h,own->w),point(own->x,own->z,own->h,own->w));
#else
                    Projected back=point(g->x+((next->x-g->x)>>2),g->z+200,g->h,g->w);
                    crossing(a,back);
#endif
                }
#endif
            }
            b=a;
        }
#ifdef NSFU_TA
        if(i<0 || (b.y>=480 && !gaps)) break;
        if(gone) continue;
#endif
#if defined(NSFU_PACK) && defined(NSFU_AUX19)
        roadside(g,BACK?from:street);
#endif
        lamp(b,-1,g->flags,g->id); lamp(b,1,g->flags,g->id);
    }
#ifdef NSFU_TA
    reflections();
#else
    // Continue the strip behind the driver's current sector when the next
    // sample would otherwise leave the camera's near plane uncovered.
    if(b.y<480) {
        Projected a=point(line->x,390,0,line->w);
        road(a,b,137,0,-1,0x87888b,0); road(a,b,137,0,1,0x87888b,0);
    }
#endif
#ifdef NSFU_PACK
    JOB->visible=0;
    for(int i=0;i<6;i++) {
        JOB->submitted[i]=0;
        vehicle3d(i);
    }
#else
    int traffic=JOB->traffic-JOB->distance, rival=JOB->opponent-JOB->distance;
    int lane=-900+JOB->avoidance*75;
    if(traffic>rival) vehicle(traffic,lane,1);
    vehicle(rival,JOB->rival_lane,0);
    if(traffic<=rival) vehicle(traffic,lane,1);
#endif
#if !defined(NSFU_PACK) || !defined(NSFU_AUX19)
#ifdef NSFU_PACK
    int steer=JOB->body_yaw>>8;
#endif
#ifdef NSFU_TA
    int rear=center-((steer*7)>>2);
#ifdef NSFU_PACK
    int floor=horizon+30-(JOB->camera_z>>5);
    int brightness=0x353337+JOB->beam*0x030306;
#else
    int floor=horizon,brightness=0x3e403d;
#endif
    patch(rear+steer,-steer,floor+165,81,23,0x464344,0);
#endif
    for(int sign=-1;sign<=1;sign+=2) {
#ifdef NSFU_TA
        int wheel=rear+sign*48, tilt=(sign*steer)>>2;
        patch(wheel,0,floor+168+tilt,27,13,0x2a2728,0);
        patch(center+sign*46+steer*4,-steer*3,horizon+70,115,42,brightness,1);
        patch(wheel,-steer*2,floor+208+tilt,28,54,
              0x320306+bound(JOB->lights,0,5)*0x100101,2);
        if(JOB->skid) patch(wheel,-steer*2,floor+230+tilt,16,72,0x171717,3);
#else
        fx(center+sign*46,horizon+70,115,42,brightness,1,0);
        fx(center+sign*45,horizon+208,28,54,0x320306+bound(JOB->lights,0,5)*0x100101,1,1);
        if(JOB->skid) fx(center+sign*48,horizon+230,16,72,0x171717,2,1);
#endif
        if(JOB->wake) {
            for(int i=0;i<JOB->wake;i++) {
                int shift=(JOB->frame*13+i*37)&127;
                int xx=320+sign*(210+shift),yy=horizon+shift;
                tri(pt(xx,yy),pt(xx+sign*54,yy+24),pt(xx+sign*54,yy+25),0x8195a2);
            }
        }
    }
    if(JOB->wind) {
        int dx=JOB->wind-4;
        for(int k=0;k<21;k++) {
            int xx=(k*191+JOB->frame*dx)&1023, yy=(k*71+JOB->frame*9)&511;
            tri(pt(xx,yy),pt(xx+dx,yy+6),pt(xx+dx+1,yy+6),0x586571);
        }
    }
#endif
    GP0=0xe1000000;
#ifdef OFFSET
    GP0=0xe5000000;
#endif
#ifndef NSFU_PACK
    JOB->horizon=horizon;
#endif
}
