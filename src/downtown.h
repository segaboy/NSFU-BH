/* SPDX-License-Identifier: Apache-2.0
 * ST018 camera and PS1 world pass. Coordinates in cm, focal length 400 pixels.
 * Never sample display VRAM as a texture. All six pages sit right of x=639. */
#pragma once
typedef struct { int16_t x,y,z; uint16_t uv; } Vertex;
typedef struct { unsigned page; Vertex v[4]; } Panel;
typedef struct { unsigned count; Panel panels[16]; } Sector;
_Static_assert(sizeof(Sector)==580,"city layout");
typedef struct { int x,z,h,w,dir,id,flags; } Ground;
typedef struct { int x,y,w,s; } Projected;
static Ground line[24];
static int center,horizon,front;
static const int *inv;

static inline unsigned pt(int x,int y) {
    return rawxy(bound(x,-185,830),bound(y,-12,498));
}
static inline int scale(int z) {
    return (inv[bound((z*41+256)>>9,31,2047)]*400)>>5;
}
static inline int px(int cm,int s) { return ((cm*s)>>10)*41>>10; }
static inline Projected point(int x,int z,int h,int w) {
    int s=scale(z);
#ifdef NSFU_TA
    // Interpolate the reciprocal table near the lens. A single 12.5 cm
    // lookup step otherwise moves a foreground stripe six screen pixels.
    if(z>=390 && z<1800) {
        int q=z*41, k=q>>9, f=q&511;
        s=((inv[k]+(((inv[k+1]-inv[k])*f)>>9))*400)>>5;
    }
#endif
    return (Projected){center+px(x,s),horizon+px(300-h,s),px(w,s),s};
}
#define UV(u,v) ((unsigned)(u)|((unsigned)(v)<<8))
#define CLUT(n) ((unsigned)(n)<<22)
static inline void face(unsigned code,unsigned page,unsigned clut,
        unsigned a,unsigned b,unsigned c,unsigned d,unsigned u,unsigned v,unsigned l,unsigned r) {
    GP0=code;
    GP0=a; GP0=u|CLUT(clut); GP0=b; GP0=v|(page<<16);
    GP0=c; GP0=l; GP0=d; GP0=r;
}
// Effects page. Mode 1 adds light, mode 2 subtracts shadows.
static void fx(int x,int y,int w,int h,unsigned color,int mode,int streak) {
    if(w<2 || h<2 || x+w<0 || x-w>=640 || y+h<0 || y-h>=480) return;
    int u=streak?128:0;
    face(0x2e000000|RGB(color),0x9a+(mode<<5),504,
         pt(x-w,y-h),pt(x+w,y-h),pt(x-w,y+h),pt(x+w,y+h),
         UV(u,0),UV(u+127,0),UV(u,127),UV(u+127,127));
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

static void road(Projected a,Projected b,int v0,int v1,int side,unsigned tint) {
    int ax=a.x+side*a.w,bx=b.x+side*b.w;
    if((a.x<0 && b.x<0 && ax<0 && bx<0)||(a.x>=640 && b.x>=640 && ax>=640 && bx>=640)) return;
    // Subdivide both in depth and across the road near the camera.
#ifdef NSFU_TA
    // Keep each tile under the GPU clip span without splitting small strips.
    int count=a.w>820?4:a.w>410?2:1;
#else
    int count=a.s>5100?4:1;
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
    for(int k=1;k<=count;k++) {
#ifdef NSFU_TA
        int f=count==1?4:count==2?k*2:k;
        int p=a.x+((side*a.w*f)>>2),q=b.x+((side*b.w*f)>>2);
#else
        int f=count==1?4:k, p=a.x+((side*a.w*f)>>2),q=b.x+((side*b.w*f)>>2);
#endif
        int t=(255*f)>>2;
        if((x<640 || p<640 || y<640 || q<640) && (x>=0 || y>=0 || p>=0 || q>=0))
            face(0x2c000000|RGB(tint),0x8a,500,pt(x,a.y),pt(y,b.y),pt(p,a.y),pt(q,b.y),
                 UV(u,v0),UV(u,v1),UV(t,v0),UV(t,v1));
        x=p; y=q; u=t;
    }
    if((ax<-100 && bx<-100) || (ax>740 && bx>740)) return;
    int aw=1+(a.s>>7),bw=1+(b.s>>7);
    face(0x2c595352,0x9a,504,pt(ax,a.y),pt(bx,b.y),pt(ax+side*aw,a.y),pt(bx+side*bw,b.y),
         UV(0,192),UV(127,192),UV(0,255),UV(127,255));
    int ah=1+((a.s*3)>>10), bh=1+((b.s*3)>>10);
    face(0x2c888080,0x9a,504,pt(ax,a.y-ah),pt(bx,b.y-bh),pt(ax,a.y),pt(bx,b.y),
         UV(0,128),UV(127,128),UV(0,191),UV(127,191));
}

#ifdef NSFU_TA
// Queue wet-road highlights until all asphalt strips have been drawn.
// Short streaks start close to their source and fan out toward the camera.
typedef struct { int16_t x,y,s,tint; } Highlight;
static Highlight wet[20];
static int streaks;
static void reflections(void) {
    for(int i=0;i<streaks;i++) {
        const Highlight *p=wet+i;
        int x=p->x,y=p->y,s=p->s,w=s*2,tail=y+6*s;
        unsigned color=p->tint?0x805830:0x56677c;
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
    int active=(flags>>(side>0))&1;
    if(!active && (id&3)!=1) return;
    unsigned warm=(id&4)?0xffb864:0xb4d6ff;
    quad(pt(x,y),pt(x+thick,y),pt(x,h),pt(x+thick,h),0x404447);
    quad(pt(x,h+s),pt(x,h+s+thick),pt(tip,h),pt(tip,h+thick),0x646567);
    int size=s+(s>>2)+JOB->street;
    fx(tip,h,size*2,size+2,warm,1,0);
    if(s>=7) fx(tip,h,size,size>>1,0xffeeb9,1,0);
    quad(pt(tip-s/2,h),pt(tip+s/2,h),pt(tip-s/2,h+thick),pt(tip+s/2,h+thick),0xfffbe3);
#ifdef NSFU_TA
    if(s>=5 && streaks<20 && tip>-3*s && tip<640+3*s)
        wet[streaks++]=(Highlight){tip,y,s,id&4};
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

#ifdef NSFU_TA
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
    inv=(const int *)(BASE+JOB->inverse);
    int start=JOB->segment,n=JOB->count,relative=JOB->lateral;
    int steer=bound(JOB->steer>>8,-17,17);
    front=JOB->distance&2047;
#ifdef HOLD_VIEW
    start=0; front=0;
#endif
#ifdef NSFU_PACK
    steer=JOB->body_yaw>>8;
    center=JOB->camera_x;
    horizon=JOB->camera_y;
#else
    center=320-steer;
    horizon=207+JOB->shake*((JOB->frame&1)?1:-1);
#endif
    PORT(PVR2_BASE+0x50)=(unsigned)bound(96+steer+((relative*3)>>8),0,192)*4;
    GP0=0x02000000; GP0=0; GP0=rawxy(640,480);
    GP0=0xe1000200;
    int x=-((relative*100)>>8),z=800-((front*100)>>8);
#ifdef NSFU_PACK
    z+=(JOB->camera_z*100)>>10;
#endif
    int dir=0,h=0,j=start;
#ifdef NSFU_TA
    streaks=0;
    // Camera follows the same fraction of a bend and grade as the car.
    // At a sector change the former second sample becomes the first.
    int bend=bound(path[j].bend,-220,220);
    dir=-((bend*front)>>11);
    x-=((((2*dir+bend)*400)>>10)*front)>>11;
    h=-((bound(path[j].slope,-55,55)*front)>>11);
    const struct Route *last=&path[j?j-1:n-1];
    int pd=dir-bound(last->bend,-220,220);
    Ground prior={x-(((pd+dir)*400)>>10),z-800,h-bound(last->slope,-55,55),last->width,pd,0,0};
#endif
    for(int i=0;i<17;i++) {
        struct Route r=path[j];
        line[i]=(Ground){x,z,h,r.width,dir,j,r.scenery};
        int next=bound(dir+bound(r.bend,-220,220),-980,980);
        x+=((dir+next)*400)>>10;
        dir=next; z+=800; h+=bound(r.slope,-55,55);
        if(++j==n) j=0;
    }
    // Let PVR2 show through the gaps in the distant shoreline.
    Projected b=point(line[16].x,line[16].z,line[16].h,line[16].w);
#ifdef NSFU_TA
    for(int i=15;i>=-1;i--) {
        const Ground *g=i<0?&prior:line+i;
        const Ground *next=line+(i+1);
        if(i>=0) city(g,i<6?10:i<10?6:3);
        // Subdivide to 1 m under the camera, then 2 m, 4 m and 8 m.
        // Texture phase belongs to the track, including the preceding sector.
        int step=i<1?1:i<3?2:i<5?4:8;
        for(int f=8-step;f>=0;f-=step) {
            int near=g->z+100*f;
            if(b.y>=480 || near<300) break;
            Projected a=point(g->x+(((next->x-g->x)*f)>>3),near,
                g->h+(((next->h-g->h)*f)>>3),g->w+(((next->w-g->w)*f)>>3));
            if(a.y>b.y) {
                int v=255-((255*f)>>3),u=255-((255*(f+step))>>3);
                if(a.y>480) {
                    // Clip position and texture phase together at the lower edge.
                    int mix=((480-b.y)*inv[a.y-b.y])>>8;
                    a.w=b.w+(((a.w-b.w)*mix)>>8);
                    a.x=b.x+(((a.x-b.x)*mix)>>8);
                    v=u+(((v-u)*mix)>>8);
                    a.y=480;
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
                unsigned tint=i<2?0x87888b:i<6?0x737987:0x626978;
                road(a,b,v,u,-1,tint); road(a,b,v,u,1,tint);
            }
            b=a;
        }
#ifdef NSFU_TA
        if(i<0 || b.y>=480) break;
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
        road(a,b,137,0,-1,0x87888b); road(a,b,137,0,1,0x87888b);
    }
#endif
#ifdef NSFU_PACK
    JOB->visible=0;
    for(int i=0;i<4;i++) {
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
#ifdef NSFU_TA
    int rear=center-((steer*7)>>2);
    patch(rear+steer,-steer,horizon+165,81,23,0x464344,0);
#endif
    for(int sign=-1;sign<=1;sign+=2) {
#ifdef NSFU_TA
        int wheel=rear+sign*48, tilt=(sign*steer)>>2;
        patch(wheel,0,horizon+168+tilt,27,13,0x2a2728,0);
        patch(center+sign*46+steer*4,-steer*3,horizon+70,115,42,0x3e403d,1);
        patch(wheel,-steer*2,horizon+208+tilt,28,54,
              0x320306+bound(JOB->lights,0,5)*0x100101,2);
        if(JOB->skid) patch(wheel,-steer*2,horizon+230+tilt,16,72,0x171717,3);
#else
        fx(center+sign*46,horizon+70,115,42,0x3e403d,1,0);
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
    GP0=0xe1000000;
    JOB->horizon=horizon;
}
