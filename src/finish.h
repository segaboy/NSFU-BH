/* SPDX-License-Identifier: Apache-2.0
 * The chequered line on the road, where a lap ends, a sprint starts and a
 * sprint ends. The ARM60 paints it on the finished street, from the samples
 * and the camera that the ST018 used. Shadows and lamps then cover it.
 */
#pragma once

/* A cut across the road on the screen. x, h and width in cm, z from the lens. */
typedef struct { int mid, y, edge; } RoadCut;
static RoadCut road_cut(int x,int z,int h,int width) {
    // Between two entries of the table, or the line would jump near the car.
    int q=z*41, k=q>>9;
    int scale=((inverse[k]+(((inverse[k+1]-inverse[k])*(q&511))>>9))*400)>>5;
    return (RoadCut){JOB->camera_x+boost_px(x,scale),JOB->camera_y+boost_px(260-h,scale),boost_px(width,scale)};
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
            RoadCut a=road_cut(x,z,h,r->width);
            if(a.y>crest) return;
            int level=bound(216-(z>>6),90,200);
            for(int row=1;row<3;row++) {
                RoadCut b=road_cut(x+across*row/10,z+80*row,h+rise*row/10,r->width);
                for(int i=-8;i<8;i++) {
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
