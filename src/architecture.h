/* SPDX-License-Identifier: Apache-2.0
 * ST018 street architecture. Input is in centimetres in the sector frame.
 * Resolve depth before perspective division, including the return wall and
 * the two recessed glass corners. Emit PS1 packets in back-to-front order.
 */
#pragma once
typedef struct { int x,s; } CityRay;
static inline CityRay city_ray(const Ground *g,int x,int z) {
    x=FACING(x); z=FACING(z);
    int depth=g->z+z-((x*g->dir)>>10);
    int s=scale(depth);
    return (CityRay){center+px(g->x+x+((z*g->dir)>>10),s),s};
}

static inline unsigned fascia_uv(unsigned top,unsigned bottom,int height) {
    int delta=(int)(top>>8)-(int)(bottom>>8);
    // The bottom 4.4 m covers the glazed floor below a 3.6 m header.
    int v=(int)(bottom>>8)+((delta*110*inv[bound(height>>2,111,2047)])>>16);
    return (bottom&255)|((unsigned)v<<8);
}

static unsigned halfway(unsigned a,unsigned b) { return (a&b)+(((a^b)&0xfefe)>>1); }
// Both columns lie beyond the same side of the screen.
static int outside(int a,int b) { return ((a&b)|~((a-640)|(b-640)))<0; }
// One end of a wall on the screen: column, scale, upper and lower row, and the
// place of both in the picture.
typedef struct { int x,s,y[2]; unsigned uv[2]; } WallEdge;
typedef struct { int y; unsigned at,uv; } WallPoint;
static void wall_point(WallPoint *p,const WallEdge *e,int k) {  // k quarters of the way down
    int y=e->y[k>>2];
    unsigned uv=e->uv[k>>2];
    if(k&3) {
        y+=((e->y[1]-y)*k)>>2;
        uv=halfway(uv,e->uv[1]);
        if(k&1) uv=halfway(uv,e->uv[k>>1]);
    }
    p->y=y;
    p->at=pt(e->x,y);
    p->uv=uv;
}
#define LIT(rgb) (0x2c000000|RGB(rgb))
// Light from the street falls off with height. The PS1 backend has no
// Gouraud fill, so a near wall is drawn as four storeys of its own texture.
// An upper tier stands above the light (lamp is -1). A larger number is
// the drawing command with the one colour of the whole wall.
static void wall(const WallEdge *a,const WallEdge *b,unsigned look,int lamp) {
    static const unsigned level[8]={LIT(0x454856),LIT(0x5a5c68),LIT(0x7c7a80),LIT(0xaea49e),
                                    LIT(0x505260),LIT(0x74706f),LIT(0xaa9c8e),LIT(0xe6ccac)};
    WallEdge cut[2];
    if(a->s<b->s) { const WallEdge *far=a; a=b; b=far; }
    // The GPU knows no perspective. Its picture bends along a wall that comes
    // close. So this draws the far half alone, then half of the rest, and so on.
    for(int turn=0;a->x!=b->x && !outside(a->x,b->x);turn^=1) {
        const WallEdge *c=a;
        int sum=a->s+b->s;
        if((a->s-b->s)*5>sum) {
            int part=(a->s>>6)*inv[sum>>6]>>6;
            WallEdge *mid=&cut[turn];
            mid->x=a->x+((b->x-a->x)*part>>10);
            mid->s=a->s+((b->s-a->s)*part>>10);
            for(int i=0;i<2;i++) {
                mid->y[i]=a->y[i]+((b->y[i]-a->y[i])*part>>10);
                mid->uv[i]=halfway(a->uv[i],b->uv[i]);
            }
            c=mid;
        }
        // It draws a panel as two triangles. Where they meet, the picture bends
        // by up to a quarter of what one end is taller on the screen than the other.
        // So a wall of one colour is cut into strips when it comes close.
        int taller=mag(c->y[1]-c->y[0]-b->y[1]+b->y[0]);
        int step=lamp<8 || taller>47?1:taller>15?2:4;
        WallPoint p[4],*up=p,*low=p+2;
        wall_point(up,c,0);
        wall_point(up+1,b,0);
        for(int k=step;k<=4;k+=step) {
            wall_point(low,c,k);
            wall_point(low+1,b,k);
            if(low->y>0 || low[1].y>0)
                textured(lamp>7?(unsigned)lamp:level[lamp<0?0:lamp+k-1],look,look>>16,up->at,up[1].at,low->at,low[1].at,
                         roof_uv(up->y,low->y,up->uv,low->uv),roof_uv(up[1].y,low[1].y,up[1].uv,low[1].uv),low->uv,low[1].uv);
            WallPoint *last=up; up=low; low=last;
        }
        if(c==a) return;
        b=c;
    }
}
// The four corners of a panel. The even ones are on the end that a car comes to first, and the camera too.
#define CORNER(k) v[(k)^BACK]
static void urban_city(const Ground *g,int budget) {
    const Sector *sector=STREET+g->id;
    int count=bound((int)sector->count,0,budget);
    for(int i=count-1;i>=0;--i) {
        const Panel *p=&sector->panels[i];
        const Vertex *v=p->v;
        if(g->z+FACING(v[0].z)-((FACING(v[0].x)*g->dir)>>10)<240 &&
           g->z+FACING(v[1].z)-((FACING(v[1].x)*g->dir)>>10)<240) continue;
        // The back of a board across the street has the same picture, not a mirrored one.
        int first=BACK && !(sector->boards>>i&1);
        CityRay a=city_ray(g,v[first].x,v[first].z), b=city_ray(g,v[first^1].x,v[first^1].z);
        if(outside(a.x,b.x)) continue;
        int above=EYE-g->h;
        int floor0=row(above-CORNER(2).y,a.s),floor1=row(above-CORNER(3).y,b.s);
        if(floor0<0 && floor1<0) continue;
        int t=row(above-CORNER(0).y,a.s),r=row(above-CORNER(1).y,b.s);
        unsigned look=sector->look[i];
        int lamp=g->z<4700?LIT(0x908d92):g->z<8400?LIT(0x81848f):LIT(0x71788a);
        GP0=p->page;  // The texture window of this picture.
        int style=v[2].z+30000;
        int block=(unsigned)style<8;
        // Previous converted garages use the same two 8.90 m wall edges
        // but lack inset and side-return metadata. Project them here.
        int old=!block && v[0].z==-445 && v[1].z==445 && v[0].y>=500;
        int side=v[0].x>0?1:-1;
        if(old) { block=1; style=(v[0].uv>>4)&7; }
        int shop=block && (old?v[2].y<=0:v[0].x!=v[2].x) && g->z<5800;
        unsigned l=CORNER(2).uv,u=CORNER(3).uv;
        int base0=floor0,base1=floor1;
        if(shop) {
            int height=CORNER(0).y-CORNER(2).y;
            l=fascia_uv(CORNER(0).uv,l,height);
            u=fascia_uv(CORNER(1).uv,u,height);
            base0=row(above-360,a.s);
            base1=row(above-360,b.s);
        }
#ifdef NSFU_AUX19
        // Signs whose texture is turned on its side keep the single quad.
        if(block && g->z<8400 && (CORNER(0).uv&255)==(l&255) && (CORNER(1).uv&255)==(u&255))
            lamp=v[2].y>300?-1:(g->flags>>(side>0))&1?4:0;
#endif
        WallEdge near={a.x,a.s,{t,base0},{CORNER(0).uv,l}},far={b.x,b.s,{r,base1},{CORNER(1).uv,u}};
        wall(&near,&far,look,lamp);
        if(!block) continue;
        int back=old?v[0].x+side*480:v[3].z;
        if(back!=v[0].x && g->z<9800) {
            CityRay end=city_ray(g,back,CORNER(0).z);
            int top=row(above-CORNER(0).y,end.s);
            int base=row(above-CORNER(2).y,end.s);
            // Only the approaching corner faces the camera. Its picture ends where
            // the one of the street wall begins, so writing reads the same way on both.
            if((FACING(v[0].x)>0?end.x>a.x:end.x<a.x) && a.x>=0 && a.x<640) {
                ++JOB->returns;
                near=(WallEdge){a.x,a.s,{t,floor0},{CORNER(1).uv,CORNER(3).uv}};
                far=(WallEdge){end.x,end.s,{top,base},{CORNER(0).uv,CORNER(2).uv}};
                wall(&near,&far,look,0x2c60483e);
            }
        }
        if((t>0 || r>0) && g->z<8200) {
            int h0=1+(a.s>>10),h1=1+(b.s>>10);
            quad(pt(a.x,t-h0),pt(b.x,r-h1),pt(a.x,t),pt(b.x,r),0x596480);
        }
        if(!shop || mag(b.x-a.x)<4) continue;
        int offset=old?side*95:0;
        CityRay c=city_ray(g,CORNER(2).x+offset,CORNER(0).z),d=city_ray(g,CORNER(3).x+offset,CORNER(1).z);
        int cy=row(above-360,c.s),dy=row(above-360,d.s);
        int cf=row(above-CORNER(2).y,c.s),df=row(above-CORNER(3).y,d.s);
        // Glass runs behind the street wall. A side pier, underside and
        // luminous lip close the gap. Identical materials share a finish.
        near=(WallEdge){c.x,c.s,{cy,cf},{l,CORNER(2).uv}};
        far=(WallEdge){d.x,d.s,{dy,df},{u,CORNER(3).uv}};
        wall(&near,&far,look,0x2cb89b94);
        quad(pt(a.x,base0),pt(c.x,cy),pt(a.x,floor0),pt(c.x,cf),0x1a2130);
        quad(pt(b.x,base1),pt(d.x,dy),pt(b.x,floor1),pt(d.x,df),0x273044);
        quad(pt(a.x,base0),pt(b.x,base1),pt(c.x,cy),pt(d.x,dy),0x333646);
        static const unsigned trim[8]={0xe1ac6a,0x91cef2,0x5b6680,0xf66e48,
                                       0x89c6f8,0xf5c57d,0x707f96,0x53d7cf};
        int h0=1+(a.s>>11),h1=1+(b.s>>11);
        quad(pt(a.x,base0-h0),pt(b.x,base1-h1),pt(a.x,base0),pt(b.x,base1),trim[style]);
        // The light lands on the wet road, in front of any rail. The streak
        // starts nearer than the shop, where the road looks wider.
        CityRay wet=city_ray(g,side*(g->w*5>>2),0);
        store_light(wet.x,(floor0+floor1)/2,wet.s>>8,style);
    }
    GP0=0xe2000000;
}
