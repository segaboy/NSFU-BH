/* SPDX-License-Identifier: Apache-2.0
 * The chequered line on the road and the gate above it, where a lap ends, a
 * sprint starts and a sprint ends. Shadows and lamps then cover the line.
 */
#pragma once
/* An upright bar, cut to the part of the picture that is not hidden. */
static void gate_bar(int x0,int y0,int x1,int y1,int left,int right,unsigned rgb) {
    x0=bound(x0,left,right); x1=bound(x1,left,right);
    y0=bound(y0,0,480); y1=bound(y1,0,480);
    if(x1>x0 && y1>y0) h_line(x0,y0,x1-x0,y1-y0,rgb);
}
#ifdef COURSE_HILLS
/* A crest hides the cars behind it. The PVR2 has them in front of the street, and what is black there lets that through. So a
 * black sheet hangs in the picture from the crest down, nearer than they are, and leaves them out. This goes first to the TA,
 * with the rows of the road for all that is drawn on it later. */
static void ridge_draw(void) {
    /* Rows of the picture and depths as floats, from the tables of the ST018 for the other cars. */
    const volatile unsigned *rows=(const volatile unsigned *)(PVR2_VRAM_BASE+0x464000), *depths=(const volatile unsigned *)(PVR2_VRAM_BASE+0x440004);
    /* The player's own car stands in front of them all. From the bumper nobody sees it. */
    const int near=JOB->view==VIEW_BUMPER?150:bound(VIEW->lens+250,150,2000);
    int top=480, y=480, crest=0;
    ahead_update();
    for(int i=0;i<AHEAD;i++) {
        const RoadRow *r=ahead+i;
        if(r->z<150) continue;
        const int below=road_cut(r->x,r->z,r->h,0).y;
        if(crest && below>y+1) {
            const unsigned edge=rows[8*bound(y,0,479)], far=depths[2*bound(crest,near,16383)];
            block_send(0x84840002,0xc0000000,0x20800000,0);
            for(int k=0;k<4;k++) {
                PORT(PVR2_FIFO_BASE)=k<3?0xe0000000:0xf0000000;
                PORT(PVR2_FIFO_BASE+4)=k&1?0x44200000:0; /* 640. and 480. */
                PORT(PVR2_FIFO_BASE+8)=k&2?0x43f00000:edge;
                PORT(PVR2_FIFO_BASE+12)=far;
                PORT(PVR2_FIFO_BASE+16)=0;
                PORT(PVR2_FIFO_BASE+20)=0;
                PORT(PVR2_FIFO_BASE+24)=0xff000000;
                PORT(PVR2_FIFO_BASE+28)=0;
            }
        }
        /* Only what rises above all that is nearer can hide something. */
        crest=below<top?r->z:0;
        if(crest) top=below;
        y=below;
    }
}
#endif
#ifdef COURSE_JUMPS
/* Where the road goes on behind a gap one sees the end of the ground that carries it. Below it is dark, or there is water: the
 * lights that lie in the wet road go on there. ridge_draw() has looked where the road is. */
static void gap_draw(void) {
    static const struct { int deep; unsigned rgb; } band[]={{24,0x7c8490},{150,0x3c434c},{300,0x282d34},{480,0x171a1f}};
    if(JOB->gap<0 || !JOB->gaps) return;
    int n=looks_back?FROM(segment)+1-JOB->gap:JOB->gap+JOB->gaps-FROM(segment);
    if(n<0) n+=COURSE_COUNT;
    if(n<1 || n>=AHEAD) return;
    const RoadRow *r=ahead+n;
    const int width=course[section((FROM(segment)+(looks_back?-n:n))*2048)].width+170;
    if(r->z<150) return;
    int top=road_cut(r->x,r->z,r->h,width).y;
    for(unsigned i=0;i<4;i++) {
        const RoadCut c=road_cut(r->x,r->z,r->h-band[i].deep,width);
        const int low=c.y<r->crest?c.y:r->crest;
        gate_bar(c.mid-c.edge,top,c.mid+c.edge,low,r->left,r->right,band[i].rgb);
        top=c.y;
    }
}
#endif
/* The line lies flat on the asphalt and shows only from close by. So two posts
 * behind the kerbs carry a lit chequered board, 5 m above the road. */
static void finish_gate(const RoadRow *row,int width) {
    RoadCut foot=road_cut(row->x,row->z,row->h,width+90);
    int left=row->left, right=row->right, base=bound(foot.y,0,row->crest);
    int low=road_cut(row->x,row->z,row->h+500,0).y, top=road_cut(row->x,row->z,row->h+620,0).y;
    int l=foot.mid-foot.edge, r=foot.mid+foot.edge, middle=(low+top)>>1;
    int post=1+boost_px(30,foot.scale), lip=1+boost_px(8,foot.scale);
    if(low<=0 || r<=left || l>=right) return;
    if(row->z>1600 && l>=left && r<=right) near_patch(foot.mid,0,middle,foot.edge+4*post,4+boost_px(260,foot.scale),0x28344c,1);
    for(int side=0;side<2;side++) {
        int p=side?r:l-post;
        gate_bar(p,top,p+post,base,left,right,0x8a929c);
        gate_bar(p,top,p+1+(post>>2),base,left,right,0x474d58);
    }
    gate_bar(l,top,r,low,left,right,0x0e1218);
    for(int i=-8;i<8;i++) {
        int p=foot.mid+((foot.edge*i)>>3), q=foot.mid+((foot.edge*(i+1))>>3);
        gate_bar(p,i&1?middle:top,q,i&1?low:middle,left,right,0xe4ecf4);
    }
    gate_bar(l,low,r,low+lip,left,right,0xffcb45);
}
static void finish_draw(void) {
    int j=FROM(segment), n=j?COURSE_COUNT-j:0;
#ifdef COURSE_FINISH
    if(j && j<=COURSE_FINISH) n=COURSE_FINISH-j;
#endif
    // The line is the start of a sector and lies on its first metres. Behind the car these are on this side of it.
    int line=j+n, step=looks_back?-1:1;
    if(looks_back) { n=j+1; line=0; }
    if(n>15) return;
#ifndef COURSE_HILLS
    ahead_update(); /* Else ridge_draw() has done that. */
#endif
    const RoadRow *r=ahead+n, *next=r+step;
    int width=course[line<COURSE_COUNT?line:0].width;
    if(r->z<300) return;
    // The grid stands below the gate. It would only cover the start lights.
    if(j || FROM(distance)>=2048 || !JOB->phase) finish_gate(r,width);
    RoadCut a=road_cut(r->x,r->z,r->h,width);
    if(a.y>r->crest) return;
    int level=bound(216-(r->z>>6),90,200);
    for(int row=1;row<5;row++) {
        int z=r->z+step*80*row;
        if(z<300) break;
        RoadCut b=road_cut(r->x+(next->x-r->x)*row/10,z,r->h+(next->h-r->h)*row/10,width);
        if((a.y-b.y)*step>0) for(int i=-8;i<8;i++) {
            int p=a.mid+((a.edge*i)>>3), q=a.mid+((a.edge*(i+1))>>3);
            if(q<r->left || p>r->right) continue;
            quad(rawxy(b.mid+((b.edge*i)>>3),b.y),rawxy(b.mid+((b.edge*(i+1))>>3),b.y),
                 rawxy(p,a.y),rawxy(q,a.y),(i^row)&1?0x0e1218:level*0x010101);
        }
        a=b;
    }
}
