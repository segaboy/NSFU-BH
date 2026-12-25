/* SPDX-License-Identifier: Apache-2.0
 * Roadside detail on the ST018. Everything stands behind the kerb, outside
 * the racing surface, and is drawn with its own stretch of road. Nearer
 * streets then cover it like any other part of the city. Units are cm.
 */
#pragma once

// Fill the black gap beyond the pavement close to the camera. Farther out
// the lit skyline must stay visible past the edge of the hill. The packet
// clamp cannot trim a quad at the bottom edge: it moves a corner by itself.
static void ground_pass(const Ground *prior) {
    Projected b=point(line[5].x,line[5].z,line[5].h,line[5].w),a;
    for(int i=4;i>=-1;i--,b=a) {
        const Ground *g=i<0?prior:line+i,*next=line+i+1;
        // Cut the sector under the camera ahead of the lens.
        int cut=g->z<240?(240-g->z)*41:0;
        a=point(g->x+(((next->x-g->x)*cut)>>15),cut?240:g->z,g->h,
                g->w+(((next->w-g->w)*cut)>>15));
        if(b.y>=480) break;
        if(a.y<=b.y) continue;
        if(a.y>480) lower_edge(&a,&b);
        for(int side=-1;side<=1;side+=2) {
            int p=a.x+side*a.w,q=b.x+side*b.w;
            face(0x2c3c3d42,0x9a,504,pt(p,a.y),pt(q,b.y),
                 pt(p+side*px(1500,a.s),a.y),pt(q+side*px(1500,b.s),b.y),
                 UV(0,192),UV(127,192),UV(0,255),UV(127,255));
        }
    }
}

// Runs of 32 m on alternating sides. Both ends of a run fall on a sector.
static int barrier(int id,int side) {
    return id<(JOB->count&~3) && ((((unsigned)id>>2)*5+(side>0?3:0))&7)<2;
}
// Its height in eighths, f metres into a sector. Both ends of a run slope
// down to the pavement, as they do on a real street.
static int barrier_height(int id,int side,int f) {
    if(!barrier(id,side)) return 0;
    return (id&3)==0?f:(id&3)==3?8-f:8;
}
// A concrete barrier follows the kerb from row to row, so a street that
// narrows can never leave it standing on the asphalt. The heights at its near
// and far end are in eighths.
static void barrier_strip(int x,int z,int ay,int by,int as,int bs,int side,int v0,int v1,int high) {
    int ah=(as*3*(high&15))>>13,bh=(bs*3*(high>>4))>>13,aw=(as>>9)*side,bw=(bs>>9)*side;
    face(0x2cffffff,0x8a,500,pt(x,ay-ah),pt(z,by-bh),pt(x,ay),pt(z,by),
         UV(40,v0),UV(40,v1),UV(100,v0),UV(100,v1));
    quad(pt(x,ay-ah),pt(z,by-bh),pt(x+aw,ay-ah),pt(z+bw,by-bh),0x8d9096);
}

// A post or cabinet: the face toward the driver, the road side and the top.
static void block(const Ground *g,int side,int in,int size,int high,unsigned command) {
    int x=side*(g->w+in);
    CityRay a=city_ray(g,x,0),b=city_ray(g,x+side*size,0),c=city_ray(g,x,size);
    if((unsigned)a.x>=640) return;
    int up=EYE-g->h-high,down=row(EYE-g->h-16,a.s);
    int t=row(up,a.s),r=row(up,c.s);
    flat(pt(a.x,t),pt(c.x,r),pt(a.x,down),pt(c.x,row(EYE-g->h-16,c.s)),command);
    flat(pt(a.x,t),pt(b.x,t),pt(a.x,down),pt(b.x,down),0x28000000|((command>>1)&0x7f7f7f));
}
static void roadside(const Ground *g,int street) {
    if(g->z<300 || street==1) return;
    for(int side=-1;side<=1;side+=2) {
        int hand=FACING(side);
        unsigned n=((unsigned)g->id*5+(hand>0?3:0))&15;
        if(barrier(g->id,hand)) {
            if(g->id&3) block(g,side,0,45,85,FLAT(0x74777c));
            block(g,side,-2,9,70,FLAT(0xffa030));
        } else if(n==8) block(g,side,60,70,125,FLAT(0x3f6858));
        else if(n&1) block(g,side,30,14,95,FLAT(0xb4b8c0));
    }
}
