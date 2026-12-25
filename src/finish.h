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
    int j=JOB->segment, n=j?COURSE_COUNT-j:0;
#ifdef COURSE_FINISH
    if(j && j<=COURSE_FINISH) n=COURSE_FINISH-j;
#endif
    // The line is the start of a sector and lies on its first metres. Behind the car these are on this side of it.
    int line=j+n, step=looks_back?-1:1;
    if(looks_back) { n=j+1; line=0; }
    if(n>15) return;
    ahead_update();
    const RoadRow *r=ahead+n, *next=r+step;
    int width=course[line<COURSE_COUNT?line:0].width;
    if(r->z<300) return;
    // The grid stands below the gate. It would only cover the start lights.
    if(j || JOB->distance>=2048 || !JOB->phase) finish_gate(r,width);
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
