/* SPDX-License-Identifier: Apache-2.0
 * How an engine sounds at each speed, from the curves of its group. The sound
 * chip has eight loops of it, and hears about its speed and its throttle. */
#ifndef NSFU_BLEND_H
#define NSFU_BLEND_H
#include "voices.h"

typedef struct { unsigned level, pitch; } Blend; /* The level up to 65,535. The pitch is 16,384 as recorded. */

/* Two sounds that share a place are as loud together as one of them alone if their shares are those of a quarter of a sine.
 * Both go up to 256 here, for 0 to 255. */
static unsigned blend_share(unsigned part) {
    static const uint16_t sine[18]={0,25,50,74,98,121,142,162,181,198,213,226,237,245,251,255,256,256};
    unsigned at;
    part+=part>>7;
    at=part>>4;
    return sine[at]+(((sine[at+1]-sine[at])*(part&15)+8)>>4);
}
/* A curve between two of its steps, with 8 more bits than those have. */
static unsigned blend_curve(const volatile uint8_t *curve,unsigned at,unsigned part) {
    return curve[at]*(256-part)+curve[at+1]*part;
}
/* The word is the one of the desk. The pedal blends the two pairs of a side, and its curves say how loud each of them is at
 * this speed, and when its fast loop takes over from the slow one. */
static Blend engine_blend(const volatile EngineCurves *curves,unsigned word,unsigned loop) {
    unsigned at=word>>10&63, part=word>>2&255, gas=word>>16&255;
    unsigned side=loop/ENGINE_LOOPS, power=loop>>1&1, slow=(blend_curve(curves->slow[side][power],at,part)+128)>>8, speed;
    unsigned level=blend_curve(curves->loud[side][power],at,part)*blend_share(power?gas:255-gas)>>8;
    level=level*blend_share(loop&1?255-slow:slow)>>8;
    level=level*((word>>24)+(word>>31))>>8;
    if(!level) return (Blend){0,0};
    speed=(curves->speed[at]*(256-part)+curves->speed[at+1]*part)>>8;
    return (Blend){level,(speed>>2)*curves->turn[loop]>>14};
}
#endif
