/* SPDX-License-Identifier: Apache-2.0
 * The next 16 sectors of the road where the ST018 has just drawn them, for
 * things that the ARM60 paints on the finished street. Units are cm, x from
 * the middle of the picture, h up and z from the lens. Walls at the roadside
 * and the crest of a hill bound what the driver can see of each row.
 * Each row is where a sector starts, the first one that of the player's car.
 * While the player looks back, it is that of the sector before, and the rows
 * go on behind the car. The camera at a jump has a place of its own.
 */
#pragma once
enum { AHEAD=17 };
typedef struct { int x,z,h,left,right,crest; } RoadRow;
static RoadRow ahead[AHEAD];

/* A cut across the road on the screen, with half its width. boost_px turns cm there into pixels with its scale. */
typedef struct { int mid, y, edge, scale; } RoadCut;
#ifdef COURSE_HILLS
#define FOCAL JOB->focal
#else
#define FOCAL 400
#endif
static RoadCut road_cut(int x,int z,int h,int width) {
    // Between two entries of the table, or things would jump near the car.
    int q=z*41, k=q>>9;
    int scale=((inverse[k]+(((inverse[k+1]-inverse[k])*(q&511))>>9))*FOCAL)>>5;
    return (RoadCut){JOB->camera_x+boost_px(x,scale),JOB->camera_y+boost_px(VIEW->eye-h,scale),boost_px(width,scale),scale};
}
static void ahead_update(void) {
#ifdef COURSE_JUMPS
    /* Nothing hides what is below the line of the road in a gap. */
    const int gap=JOB->gap+1-!!looks_back, many=JOB->gaps>1?JOB->gaps-1:0;
#else
    enum { gap=0, many=0 };
#endif
#ifdef COURSE_HILLS
    const int tilt=JOB->tilt;
#else
    enum { tilt=0 };
#endif
    int j=FROM(segment), f=FROM(distance)&2047;
    if(looks_back) f=2048-f;
    int bend=facing(bound(course[j].bend,-220,220)), dir=-((bend*f)>>11);
    RoadRow row={-((facing(FROM(lateral))*100)>>8)-((((2*dir+bend)*400)>>10)*f>>11),
                 VIEW->lens-((f*100)>>8)+((JOB->camera_z*100)>>10),
                 -(((facing(course[j].slope)-tilt)*f)>>11)-JOB->lift,0,640,480};
    for(int i=0;i<AHEAD;i++) {
        const struct Road *r=course+j;
        ahead[i]=row;
        if(row.z>=150) {
            int width=looks_back && j+1<COURSE_COUNT?r[1].width:r->width;
            RoadCut side=road_cut(row.x,row.z,row.h,width+220);
            if(row.z>=600) {
                row.left=bound(side.mid-side.edge,row.left,640);
                row.right=bound(side.mid+side.edge,0,row.right);
            }
            if((unsigned)(j-gap)>=(unsigned)many) row.crest=bound(side.y+1,0,row.crest);
        }
        int next=bound(dir+facing(bound(r->bend,-220,220)),-980,980);
        row.x+=((dir+next)*400)>>10;
        row.z+=800;
        row.h+=facing(r->slope)-tilt;
        dir=next;
        if(!looks_back) { if(++j==COURSE_COUNT) j=0; }
        else if(--j<0) j=COURSE_COUNT-1;
    }
}
