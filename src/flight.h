/* SPDX-License-Identifier: Apache-2.0
 * Cars on hills. The road carries a car until it falls away faster than the car can follow. From there on the car has its speed
 * and its weight and nothing else, until it meets the road again. So every crest throws a car up that is fast enough for it. In a
 * gap there is no road to come down on, and who is too slow does not reach the other side.
 *
 * Heights count from the road, which goes straight across a gap. They are Q12 centimetres, and speeds up and down are Q12
 * centimetres per step of 1/60 s.
 */
#pragma once
typedef struct {
    int rise;            /* How fast it goes up. */
    int air;             /* How far it is above the road. */
    int hit;             /* How fast it came down on the road, in Q8 m/s. */
    int flew;            /* It has left the road and has not come down yet. */
    int state;           /* What the last step said. */
} Flight;
enum { FLY_ROAD, FLY_AIR, FLY_LANDED, FLY_LOST };
enum {
    FLY_WEIGHT=1116,     /* 9.81 m/s2. */
    FLY_DROOP=10*4096,   /* So far the springs push the wheels down after the road. */
    FLY_LOW=-150*4096,   /* From so far below the edges of a gap nobody comes up again. */
    FLY_SILL=-30*4096,   /* So much of the far edge the wheels climb. */
    FLY_EDGE=160         /* Where the slope changes by so much at once, the road has an edge. */
};
/* How fast the road takes a car up. A slope is the centimetres in 8 m, a speed Q8 m/s. */
static inline int fly_climb(int slope,int speed) { return (((slope*speed)>>5)*273)>>8; }

#ifdef COURSE_HILLS
/* The road as the wheels feel it. The table has one slope for each sector. From the middle of a sector to the middle of the next
 * one it bends evenly, unless it ends there. */
static int fly_slope(int distance) {
    const int at=distance+1024, j=section(at), w=at&2047;
    const int a=course[j?j-1:COURSE_COUNT-1].slope, b=course[j].slope;
    return a-b>FLY_EDGE?w<1024?a:b:a+(((b-a)*w)>>11);
}
#ifdef COURSE_JUMPS
enum { JUMP_RAMP, JUMP_EDGE, JUMP_LAND, JUMP_COLUMNS }; /* The columns of course_jumps: where a ramp begins, where it ends, and where
                                            * there is road again. */
/* The gap that the sector is in, or -1. */
static int fly_gap(int sector) {
    for(int n=0;n<COURSE_JUMPS;n++) if(sector>=course_jumps[n][JUMP_EDGE] && sector<course_jumps[n][JUMP_LAND]) return n;
    return -1;
}
/* Where the road goes on behind the gap that lies between two places. When there is none, the start of the sector of the first. */
static int fly_beyond(int from,int to) {
    const int start=from&~2047, here=section(from);
    for(int n=0;n<COURSE_JUMPS;n++) {
        const int edge=start+(course_jumps[n][JUMP_EDGE]-here)*2048, land=start+(course_jumps[n][JUMP_LAND]-here)*2048;
        if(edge<=to && land>from) return land;
    }
    return start;
}
/* How far it is to the next ramp with a gap behind it, in Q8 metres, or more than 256 m. */
static int jumps_ahead(int distance) {
    const int here=section(distance);
    int next=1<<17;
    for(int n=0;n<COURSE_JUMPS;n++) {
        const int way=((course_jumps[n][JUMP_RAMP]-here)*2048)-(distance&2047);
        if(way>=0 && way<next) next=way;
    }
    return next;
}
/* A place for a car of the traffic that is neither on a ramp nor right behind it. */
static int jumps_clear(int distance) {
    const int here=section(distance);
    for(int n=0;n<COURSE_JUMPS;n++)
        if(here>=course_jumps[n][JUMP_RAMP]-12 && here<course_jumps[n][JUMP_LAND]+6) return distance+(course_jumps[n][JUMP_LAND]+6-here)*2048;
    return distance;
}
#else
static inline int fly_gap(int sector) { return (void)sector, -1; }
static inline int fly_beyond(int from,int to) { return (void)to, from&~2047; }
#endif
static Flight flights[7];                  /* Of the cars in pack.h. */
/* One step of a car that has come to this place. */
static int fly_step(Flight *f,int distance,int speed) {
    const int climb=fly_climb(fly_slope(distance),speed);
    f->rise-=FLY_WEIGHT;
    f->air+=f->rise-climb;
    if(fly_gap(section(distance))>=0) {
        f->flew=1;
        return f->state=f->air<FLY_LOW?FLY_LOST:FLY_AIR;
    }
    if(f->air>0) {
        f->flew|=f->air>FLY_DROOP;
        return f->state=f->air>FLY_DROOP?FLY_AIR:FLY_ROAD;
    }
    f->state=f->air<FLY_SILL?FLY_LOST:f->flew?FLY_LANDED:FLY_ROAD;
    if(f->flew) f->hit=((climb-f->rise)*77)>>11; /* 60/409,600 of a metre in Q8. */
    f->flew=f->air=0;
    f->rise=climb;
    return f->state;
}
/* How many steps of fly_step() a car stays in the air from here, 240 at most, when it keeps its speed. That is more than zero.
 * distance becomes the place where it is then, and high how far it comes above the road in so many steps, in cm. All of it
 * belongs to one picture, so this reads the road only where a sector begins. */
static int fly_ahead(const Flight *from,int *distance,int speed,int ahead,int *high) {
    int on=*distance, rise=from->rise, air=from->air, rem=0, most=0, time=0, cell=-1, sector=-1, gap=0, a=0, b=0;
    const int pace=speed/60, rest=speed%60;
    for(;time<240;time++) {
        on+=pace; rem+=rest;
        if(rem>=60) { rem-=60; ++on; }
        const int at=on+1024, w=at&2047;
        if(at>>11!=cell) {
            cell=at>>11;
            const int j=section(at);
            a=course[j?j-1:COURSE_COUNT-1].slope; b=course[j].slope;
        }
        if(on>>11!=sector) { sector=on>>11; gap=fly_gap(section(on))>=0; }
        rise-=FLY_WEIGHT;
        air+=rise-fly_climb(a-b>FLY_EDGE?w<1024?a:b:a+(((b-a)*w)>>11),speed);
        if(gap?air<FLY_LOW:air<=FLY_DROOP) break;
        if(air>>12>most && time<ahead) most=air>>12;
    }
    *distance=on; *high=most;
    return time;
}
/* A car that stands on the road. */
static void fly_reset(Flight *f) { f->rise=f->air=f->hit=f->flew=f->state=0; }
#endif
