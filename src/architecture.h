/* SPDX-License-Identifier: Apache-2.0
 * ST018 street architecture. Input is in centimetres in the sector frame.
 * Resolve depth before perspective division, including the return wall and
 * the two recessed glass corners. Emit PS1 packets in back-to-front order.
 */
#pragma once
typedef struct { int x,s; } CityRay;
static inline CityRay city_ray(const Ground *g,int x,int z) {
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

static unsigned storey_uv(unsigned top,unsigned base,int k) {
    if(k==4) return base;
    int a=(int)(top>>8),b=(int)(base>>8);
    return (top&255)|((unsigned)(a+(((b-a)*k)>>2))<<8);
}
static unsigned halfway(unsigned a,unsigned b) { return (a&b)+(((a^b)&0xfefe)>>1); }
typedef struct { int x,top,base; unsigned over,under; } WallEdge;
// Light from the street falls off with height. The PS1 backend has no
// Gouraud fill, so a near wall is drawn as four storeys of its own texture.
// An upper tier stands above the light (lamp is -1). A larger number is
// the one colour of a wall that is drawn at once.
static void wall(const WallEdge *a,const WallEdge *b,unsigned tex,unsigned clut,int lamp) {
    static const unsigned level[8]={0x454856,0x5a5c68,0x7c7a80,0xaea49e,
                                    0x505260,0x74706f,0xaa9c8e,0xe6ccac};
    if(a->x==b->x) return;
    int step=lamp>7?4:1;
    for(int k=0;k<4;k+=step) {
        int y0=a->top+(((a->base-a->top)*k)>>2),z0=a->top+(((a->base-a->top)*(k+step))>>2);
        int y1=b->top+(((b->base-b->top)*k)>>2),z1=b->top+(((b->base-b->top)*(k+step))>>2);
        if(z0<=0 && z1<=0) continue;
        unsigned l=storey_uv(a->over,a->under,k+step),r=storey_uv(b->over,b->under,k+step);
        unsigned light=step==4?(unsigned)lamp:level[lamp<0?0:k+lamp];
        face(0x2c000000|RGB(light),tex,clut,pt(a->x,y0),pt(b->x,y1),pt(a->x,z0),pt(b->x,z1),
             roof_uv(y0,z0,storey_uv(a->over,a->under,k),l),roof_uv(y1,z1,storey_uv(b->over,b->under,k),r),l,r);
    }
}
static void urban_city(const Ground *g,int budget) {
    const Sector *sector=((const Sector *)SATURN_LOW_BASE)+g->id;
    int count=bound((int)sector->count,0,budget);
    for(int i=count-1;i>=0;--i) {
        const Panel *p=&sector->panels[i];
        // A texture window command that also names the page. In the older format only a page.
        unsigned window=p->page,page=window;
        if((int)window<0) page=(window>>20)&15;
        else window=0xe2000000;
        if(page>=3) continue;
        const Vertex *v=p->v;
        if(g->z+v[0].z-((v[0].x*g->dir)>>10)<240 &&
           g->z+v[1].z-((v[1].x*g->dir)>>10)<240) continue;
        CityRay a=city_ray(g,v[0].x,v[0].z), b=city_ray(g,v[1].x,v[1].z);
        if((a.x<0 && b.x<0)||(a.x>=640 && b.x>=640)) continue;
        int above=EYE-g->h;
        int floor0=row(above-v[2].y,a.s),floor1=row(above-v[3].y,b.s);
        if(floor0<0 && floor1<0) continue;
        int t=row(above-v[0].y,a.s),r=row(above-v[1].y,b.s);
        unsigned tex=page==2?0x9c:0x8c+2*page,clut=501+page;
        unsigned tint=g->z<4700?0x908d92:g->z<8400?0x81848f:0x71788a;
        GP0=window;
        int style=v[2].z+30000;
        int block=(unsigned)style<8;
        // Previous converted garages use the same two 8.90 m wall edges
        // but lack inset and side-return metadata. Project them here.
        int old=!block && v[0].z==-445 && v[1].z==445 && v[0].y>=500;
        int side=v[0].x>0?1:-1;
        if(old) { block=1; style=(v[0].uv>>4)&7; }
        int shop=block && (old?v[2].y<=0:v[0].x!=v[2].x) && g->z<5800;
        unsigned l=v[2].uv,u=v[3].uv;
        int base0=floor0,base1=floor1;
        if(shop) {
            int height=v[0].y-v[2].y;
            l=fascia_uv(v[0].uv,l,height);
            u=fascia_uv(v[1].uv,u,height);
            base0=row(above-360,a.s);
            base1=row(above-360,b.s);
        }
        int lamp=(int)tint;
#ifdef NSFU_AUX19
        // Signs whose texture is turned on its side keep the single quad.
        if(block && g->z<8400 && (v[0].uv&255)==(l&255) && (v[1].uv&255)==(u&255))
            lamp=v[2].y>300?-1:(g->flags>>(side>0))&1?4:0;
#endif
        WallEdge near={a.x,t,base0,v[0].uv,l},far={b.x,r,base1,v[1].uv,u};
        if(mag(a.s-b.s)*5>a.s+b.s) {
            // The GPU knows no perspective. Its picture bends along a wall
            // that comes close, so such a wall has a corner halfway.
            CityRay m=city_ray(g,(v[0].x+v[1].x)>>1,(v[0].z+v[1].z)>>1);
            WallEdge mid={m.x,row(above-((v[0].y+v[1].y)>>1),m.s),
                          row(above-(shop?360:(v[2].y+v[3].y)>>1),m.s),
                          halfway(near.over,far.over),halfway(l,u)};
            wall(&near,&mid,tex,clut,lamp);
            near=mid;
        }
        wall(&near,&far,tex,clut,lamp);
        if(!block) continue;
        int back=old?v[0].x+side*480:v[3].z;
        if(back!=v[0].x && g->z<9800) {
            CityRay end=city_ray(g,back,v[0].z);
            int top=row(above-v[0].y,end.s);
            int base=row(above-v[2].y,end.s);
            // Only the approaching corner faces the camera. Its picture ends where
            // the one of the street wall begins, so writing reads the same way on both.
            if((v[0].x>0?end.x>a.x:end.x<a.x) && a.x>=0 && a.x<640) {
                ++JOB->returns;
                face(0x2c60483e,tex,clut,pt(a.x,t),pt(end.x,top),pt(a.x,floor0),pt(end.x,base),
                     roof_uv(t,floor0,v[1].uv,v[3].uv),roof_uv(top,base,v[0].uv,v[2].uv),
                     v[3].uv,v[2].uv);
            }
        }
        if((t>0 || r>0) && g->z<8200) {
            int h0=1+(a.s>>10),h1=1+(b.s>>10);
            quad(pt(a.x,t-h0),pt(b.x,r-h1),pt(a.x,t),pt(b.x,r),0x596480);
        }
        if(!shop || mag(b.x-a.x)<4) continue;
        int offset=old?side*95:0;
        CityRay c=city_ray(g,v[2].x+offset,v[0].z),d=city_ray(g,v[3].x+offset,v[1].z);
        int cy=row(above-360,c.s),dy=row(above-360,d.s);
        int cf=row(above-v[2].y,c.s),df=row(above-v[3].y,d.s);
        // Glass runs behind the street wall. A side pier, underside and
        // luminous lip close the gap. Identical materials share a finish.
        face(0x2cb89b94,tex,clut,pt(c.x,cy),pt(d.x,dy),pt(c.x,cf),pt(d.x,df),
             l,u,v[2].uv,v[3].uv);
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
