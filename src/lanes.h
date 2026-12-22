/* SPDX-License-Identifier: Apache-2.0
 * The four lanes of a drag strip, counted from the left. Sideways distances
 * are Q8 metres from the middle of the road. scripts/strip.py measures
 * the street and writes these tables:
 *
 * drag_lanes    the middle of every lane at the start of every sector
 * drag_closures {from, to, lanes, trap} in metres. Bit 0 is the first lane. It
 *               has no way out in the last trap metres before it is closed
 * drag_walls    {from, to, gaps} in metres. Bit 0 lies between the first two
 */
#pragma once
enum { DRAG_SIGHT=240*256, DRAG_PASS=64*256 };

static int drag_center(int lane,int distance) {
    int k=bound(distance>>11,0,COURSE_COUNT-1);
    const short *a=drag_lanes[k], *b=drag_lanes[k+1<COURSE_COUNT?k+1:k];
    return a[lane]+(((b[lane]-a[lane])*(distance&2047))>>11);
}
static int drag_lane(int x,int distance) {
    int lane=0;
    while(lane<3 && 2*x>=drag_center(lane,distance)+drag_center(lane+1,distance)) ++lane;
    return lane;
}
static int drag_shut(int lane,int distance) {
    for(unsigned j=0;j<sizeof(drag_closures)/sizeof(*drag_closures);j++) {
        const short *z=drag_closures[j];
        if(distance>=z[0]*256 && distance<z[1]*256 && (z[2]>>lane&1)) return 1;
    }
    return 0;
}
/* How far a lane goes on, or the way that is left to get out of it. */
static int drag_open(int lane,int distance,int out) {
    int best=DRAG_SIGHT;
    for(unsigned j=0;j<sizeof(drag_closures)/sizeof(*drag_closures);j++) {
        const short *z=drag_closures[j];
        if(distance>=z[1]*256 || !(z[2]>>lane&1)) continue;
        best=bound((z[0]-(out?z[3]:0))*256-distance,0,best);
    }
    return best;
}
/* A wall beside a car, up to some distance ahead, between a lane and the next. */
static int drag_wall(int lane,int distance,int ahead) {
    for(unsigned j=0;j<sizeof(drag_walls)/sizeof(*drag_walls);j++) {
        const short *z=drag_walls[j];
        if(distance+ahead>=z[0]*256 && distance<z[1]*256 && (z[2]>>lane&1)) return 1;
    }
    return 0;
}
