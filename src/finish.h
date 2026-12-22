/* SPDX-License-Identifier: Apache-2.0
 * The chequered line on the road and the gate above it, where a lap ends, a
 * sprint starts and a sprint ends. The ARM60 paints them on the finished
 * street, from the samples and the camera that the ST018 used. Shadows and
 * lamps then cover the line.
 */
#pragma once

/* A cut across the road on the screen. x, h and width in cm, z from the lens. */
typedef struct { int mid, y, edge, scale; } RoadCut;
static RoadCut road_cut(int x,int z,int h,int width) {
    // Between two entries of the table, or the line would jump near the car.
    int q=z*41, k=q>>9;
    int scale=((inverse[k]+(((inverse[k+1]-inverse[k])*(q&511))>>9))*400)>>5;
    return (RoadCut){JOB->camera_x+boost_px(x,scale),JOB->camera_y+boost_px(260-h,scale),boost_px(width,scale),scale};
}
/* An upright bar, cut to the part of the picture that is not hidden. */
static void gate_bar(int x0,int y0,int x1,int y1,int left,int right,unsigned rgb) {
    x0=bound(x0,left,right); x1=bound(x1,left,right);
    y0=bound(y0,0,480); y1=bound(y1,0,480);
    if(x1>x0 && y1>y0) h_line(x0,y0,x1-x0,y1-y0,rgb);
}
/* The line lies flat on the asphalt and shows only from close by. So two posts
 * behind the kerbs carry a lit chequered board, 5 m above the road. */
static void finish_gate(int x,int z,int h,int width,int left,int right,int crest) {
    RoadCut foot=road_cut(x,z,h,width+90), low=road_cut(x,z,h+500,width+90), top=road_cut(x,z,h+620,width+90);
    int l=foot.mid-foot.edge, r=foot.mid+foot.edge, middle=(low.y+top.y)>>1;
    int post=1+boost_px(30,foot.scale), lip=1+boost_px(8,foot.scale);
    if(low.y<=0 || r<=left || l>=right) return;
    if(z>1600 && l>=left && r<=right) near_patch(foot.mid,0,middle,foot.edge+4*post,4+boost_px(260,foot.scale),0x28344c,1);
    for(int side=0;side<2;side++) {
        int p=side?r:l-post;
        gate_bar(p,top.y,p+post,bound(foot.y,0,crest),left,right,0x8a929c);
        gate_bar(p,top.y,p+1+(post>>2),bound(foot.y,0,crest),left,right,0x474d58);
    }
    gate_bar(l,top.y,r,low.y,left,right,0x0e1218);
    for(int i=-8;i<8;i++) {
        int p=foot.mid+((foot.edge*i)>>3), q=foot.mid+((foot.edge*(i+1))>>3);
        gate_bar(p,i&1?middle:top.y,q,i&1?low.y:middle,left,right,0xe4ecf4);
    }
    gate_bar(l,low.y,r,low.y+lip,left,right,0xffcb45);
}
static void finish_draw(void) {
    int j=JOB->segment, f=JOB->distance&2047;
    int ahead=j?COURSE_COUNT-j:0;
#ifdef COURSE_FINISH
    if(j && j<=COURSE_FINISH) ahead=COURSE_FINISH-j;
#endif
    if(ahead>15) return;
    int z=670-((f*100)>>8)+((JOB->camera_z*100)>>10);
    int bend=bound(course[j].bend,-220,220), dir=-((bend*f)>>11);
    int x=-((JOB->lateral*100)>>8)-((((2*dir+bend)*400)>>10)*f>>11);
    int h=-((bound(course[j].slope,-55,55)*f)>>11);
    // Walls and the crest of a hill between the car and the line hide it.
    int left=0, right=640, crest=480;
    for(;;ahead--) {
        const struct Road *r=course+j;
        int next=bound(dir+bound(r->bend,-220,220),-980,980);
        int across=((dir+next)*400)>>10, rise=bound(r->slope,-55,55);
        if(!ahead) {
            if(z<300) return;
            // The grid stands below the gate. It would only cover the start lights.
            if(j || JOB->distance>=2048 || !JOB->phase) finish_gate(x,z,h,r->width,left,right,crest);
            RoadCut a=road_cut(x,z,h,r->width);
            if(a.y>crest) return;
            int level=bound(216-(z>>6),90,200);
            for(int row=1;row<5;row++) {
                RoadCut b=road_cut(x+across*row/10,z+80*row,h+rise*row/10,r->width);
                if(b.y<a.y) for(int i=-8;i<8;i++) {
                    int p=a.mid+((a.edge*i)>>3), q=a.mid+((a.edge*(i+1))>>3);
                    if(q<left || p>right) continue;
                    quad(rawxy(b.mid+((b.edge*i)>>3),b.y),rawxy(b.mid+((b.edge*(i+1))>>3),b.y),
                         rawxy(p,a.y),rawxy(q,a.y),(i^row)&1?0x0e1218:level*0x010101);
                }
                a=b;
            }
            return;
        }
        if(z>=600) {
            RoadCut side=road_cut(x,z,h,r->width+220);
            left=bound(side.mid-side.edge,left,640);
            right=bound(side.mid+side.edge,0,right);
            crest=bound(side.y+1,0,crest);
        }
        x+=across; dir=next; z+=800; h+=rise;
        if(++j==COURSE_COUNT) j=0;
    }
}
