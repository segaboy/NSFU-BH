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
        unsigned tint=g->z<6600?0x808080:0x676c79;
        face(0x2c000000|RGB(tint),page==2?0x9c:0x8c+2*page,501+page,
            pt(a,horizon+px(above-v[0].y,s0)),pt(b,horizon+px(above-v[1].y,s1)),
            pt(a,horizon+px(above-v[2].y,s0)),pt(b,horizon+px(above-v[3].y,s1)),
            v[0].uv,v[1].uv,v[2].uv,v[3].uv);
    }
}

static void road(Projected a,Projected b,int v0,int v1,int side,unsigned tint) {
    int ax=a.x+side*a.w,bx=b.x+side*b.w;
    if((a.x<0 && b.x<0 && ax<0 && bx<0)||(a.x>=640 && b.x>=640 && ax>=640 && bx>=640)) return;
    // Subdivide both in depth and across the road near the camera.
    int count=a.s>5100?4:1;
    int x=a.x,y=b.x,u=0;
    for(int k=1;k<=count;k++) {
        int f=count==1?4:k, p=a.x+((side*a.w*f)>>2),q=b.x+((side*b.w*f)>>2);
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
    int highlight=a.x+side*((a.w*5)>>3);
    fx(highlight,y+s*2,s*3,s*5,(warm>>1)&0x7f7f7f,1,1);
}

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

static void project(void) {
    const struct Route *path=(const struct Route *)(BASE+JOB->road);
    inv=(const int *)(BASE+JOB->inverse);
    int start=JOB->segment,n=JOB->count,relative=JOB->lateral;
    int steer=bound(JOB->steer>>8,-17,17);
    front=JOB->distance&2047;
#ifdef HOLD_VIEW
    start=0; front=0;
#endif
    center=320-steer;
    horizon=207+JOB->shake*((JOB->frame&1)?1:-1);
    PORT(PVR2_BASE+0x50)=(unsigned)bound(96+steer+((relative*3)>>8),0,192)*4;
    GP0=0x02000000; GP0=0; GP0=rawxy(640,480);
    GP0=0xe1000200;
    int x=-((relative*100)>>8),z=800-((front*100)>>8);
    int dir=0,h=0,j=start;
    for(int i=0;i<17;i++) {
        struct Route r=path[j];
        line[i]=(Ground){x,z,h,r.width,dir,j,r.scenery};
        int next=bound(dir+bound(r.bend,-220,220),-980,980);
        x+=((dir+next)*400)>>10;
        dir=next; z+=800; h+=bound(r.slope,-55,55);
        if(++j==n) j=0;
    }
    // Distant ground behind the visible road ribbon.
    // Let PVR2 show through the gaps in the distant shoreline.
    Projected b=point(line[16].x,line[16].z,line[16].h,line[16].w);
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
                unsigned tint=i<2?0x87888b:i<6?0x737987:0x626978;
                road(a,b,v,u,-1,tint); road(a,b,v,u,1,tint);
            }
            b=a;
        }
        lamp(b,-1,g->flags,g->id); lamp(b,1,g->flags,g->id);
    }
    // Continue the strip behind the driver's current sector when the next
    // sample would otherwise leave the camera's near plane uncovered.
    if(b.y<480) {
        Projected a=point(line->x,390,0,line->w);
        road(a,b,137,0,-1,0x87888b); road(a,b,137,0,1,0x87888b);
    }
    int traffic=JOB->traffic-JOB->distance, rival=JOB->opponent-JOB->distance;
    int lane=-900+JOB->avoidance*75;
    if(traffic>rival) vehicle(traffic,lane,1);
    vehicle(rival,JOB->rival_lane,0);
    if(traffic<=rival) vehicle(traffic,lane,1);
    for(int sign=-1;sign<=1;sign+=2) {
        fx(center+sign*46,horizon+70,115,42,0x3e403d,1,0);
        fx(center+sign*45,horizon+208,28,54,0x320306+bound(JOB->lights,0,5)*0x100101,1,1);
        if(JOB->skid) fx(center+sign*48,horizon+230,16,72,0x171717,2,1);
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
