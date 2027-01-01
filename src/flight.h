/* SPDX-License-Identifier: Apache-2.0
 * Cars that leave the road. At the end of a ramp it stops or falls away faster than a car can follow. The converter
 * finds these places, and everywhere else the wheels stay on the ground. From there on a car has its speed and its
 * weight, and nothing else, until it meets the road again. Who is too slow does not reach the other side.
 *
 * Heights count from the line of the road, which goes straight across a gap. They are Q12 centimetres, and speeds up and
 * down are Q12 centimetres per step of 1/60 s.
 */
#pragma once
typedef struct {
    int up;              /* The jump of the course that the car is in, counted from one. Zero on the road. */
    int high, rise;      /* Above the edge that it came from, and how fast that grows. */
    int base;            /* The line of the road at the start of its sector, in whole centimetres from that edge. */
    int air;             /* How far it is above the line of the road, in centimetres. */
    int hit;             /* How fast it came down on the road, in Q8 m/s. */
} Flight;
enum { FLY_ROAD, FLY_AIR, FLY_LANDED, FLY_LOST };
enum {
    FLY_WEIGHT=1116,     /* 9.81 m/s2. */
    FLY_LOW=-150*4096,   /* From so far below the edges of a gap nobody comes up again. */
    FLY_SILL=-30*4096    /* So much of the far edge the wheels climb. */
};
/* How fast the road takes a car up. A slope is the centimetres in 8 m, a speed Q8 m/s. */
static inline int fly_climb(int slope,int speed) { return (((slope*speed)>>5)*273)>>8; }
/* The line of the road in its sector. */
static inline int fly_line(int slope,int at) { return slope*(at&2047)*2; }

#ifdef COURSE_JUMPS
enum { JUMP_RAMP, JUMP_EDGE, JUMP_LAND, JUMP_RISE }; /* The columns of course_jumps: where a ramp begins, where it ends, where there
                                            * is road again, and how steep its end is. Without a gap the road just falls away. */
static Flight flights[7];                  /* Of the cars in pack.h. */
/* One step of a car that went on from one place to another. */
static int fly_step(Flight *f,int before,int now,int speed) {
    const int j=section(before), k=section(now), fresh=!f->up;
    if(fresh) {
        int n=0;
        if(j==k || now<before) return FLY_ROAD;
        while(course_jumps[n][JUMP_EDGE]!=k) if(++n==COURSE_JUMPS) return FLY_ROAD;
        f->up=n+1;
        f->base=0;
        f->high=fly_line(course_jumps[n][JUMP_RISE],now); /* It is a little way beyond the edge already. */
        f->rise=fly_climb(course_jumps[n][JUMP_RISE],speed);
    } else {
        if(j!=k) f->base+=now>before?course[j].slope:-course[k].slope;
        f->high+=f->rise;
    }
    f->rise-=FLY_WEIGHT;
    const short *jump=course_jumps[f->up-1];
    const int over=f->high-(f->base<<12)-fly_line(course[k].slope,now);
    f->air=over>>12;
    if(k>=jump[JUMP_EDGE] && k<jump[JUMP_LAND]) return over<FLY_LOW?FLY_LOST:FLY_AIR;
    if(over>0 || fresh) return FLY_AIR; /* It may stand right on the edge. */
    f->up=f->air=0;
    /* 60/409,600 of a metre in Q8. */
    f->hit=((fly_climb(course[k].slope,speed)-f->rise)*77)>>11;
    return over<FLY_SILL?FLY_LOST:FLY_LANDED;
}
/* How far it is to the next ramp with a gap behind it, in Q8 metres, or more than 256 m. */
static int jumps_ahead(int distance) {
    const int here=section(distance);
    int next=1<<17;
    for(int n=0;n<COURSE_JUMPS;n++) if(course_jumps[n][JUMP_LAND]>course_jumps[n][JUMP_EDGE]) {
        const int way=((course_jumps[n][JUMP_RAMP]-here)*2048)-(distance&2047);
        if(way>=0 && way<next) next=way;
    }
    return next;
}
/* A place for a car of the traffic that is neither on a ramp nor right behind it. */
static int jumps_clear(int distance) {
    const int here=section(distance);
    for(int n=0;n<COURSE_JUMPS;n++) if(course_jumps[n][JUMP_LAND]>course_jumps[n][JUMP_EDGE])
        if(here>=course_jumps[n][JUMP_RAMP]-12 && here<course_jumps[n][JUMP_LAND]+6) return distance+(course_jumps[n][JUMP_LAND]+6-here)*2048;
    return distance;
}
#endif
