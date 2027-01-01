/* SPDX-License-Identifier: Apache-2.0 */
#pragma once
#include <stdint.h>
#define PORT(a) (*(volatile uint32_t *)(a))
#define GP0 PORT(PS1_GPU_BASE)
#define GP1 PORT(PS1_GPU_BASE+4)
#define TIME PORT(ARM60_TIMER_US)
#define STATE 0x180000
#define JOB ((volatile RaceBus *)(BASE + STATE))
// Physics runs at 60 Hz. Each 1/30 s frame reads the controls once and
// integrates two steps. The board workers see every second live frame.
#define FRAME_STEPS 2
#define IDLE() __asm__ volatile("swi 0" ::: "memory")
#define FENCE() __asm__ volatile("" ::: "memory")

#ifdef NSFU_PACK
typedef struct { int distance,lateral,speed,yaw; } RaceCar;
#endif
typedef struct {
    int tick,phase,request,reply,keys,distance,lateral,speed;
    int gear,rpm,boost,shake,rival,lights,skid,hits;
    int opponent,place,elapsed,checkpoint,lap,wrong,late,fault;
    int frame,render_us,max_us,sim_us,boosting,steer,segment,countdown;
    int road, count, inverse, progress, hz_ticks, laps, traffic, collisions;
    int best, mode, selection, rival_lane, view, pitch, horizon, style;
    int flame, warning, turn, gate, shift, slip;
    int damage, pace, lane, street, launch, wake, backup, rescue, marker, danger, wind, delta, heat;
    int gate_pulse, urgency, corner_light, closing, avoidance;
    int pro, next_pro;
#ifdef NSFU_PACK
    // Append-only diagnostic block. Keep the original 74 words stable.
    RaceCar field[6],scene[6];
    int passes,blocks,contacts,bumps;
    int drift,roll,heave,slip_angle;
    int camera_x,camera_y,camera_z,body_yaw;
    int visible,submitted[6],draws[6],four_frames;
    int drift_ticks,peak_slip,peak_roll,peak_pitch,peak_heave;
    int near_side,near_forward,range_q6,approach_q4,alerts;
    int beam,skyline_cut;
    unsigned intersections,wet_lights,sidewalks,returns;
    // Behind the 164 words that the checks read.
    int room; // The menu shows the showroom of room.h instead of the street.
    int riders; // The other cars come from the disc. See field.h.
    int towers; // The column of the skyline at the corner of the picture. See motion.h.
    int back;   // The player looks back. See motion.h.
    int sparks; // How many have flown in this race. See sparks.h.
    int smoke,bangs,jets; // Clouds in this race, flames of a backfire and pictures with a purge. See smoke.h.
    unsigned mark; // What the ST018 tells the PS1 GPU in front of the street. See blur.h.
    // How far the camera is above its place over the road, and each car of the scene, in cm. Then the first of the sectors
    // where the road is gone, and how many there are: zero when no jump is near. See jumps.h.
    int lift,aloft[6],gap,gaps;
    // The place on the road that the camera belongs to. That is the one of the player's car, unless the camera stands at the
    // roadside for a jump. And how long its lens is, in pixels. Only that one has another than 400.
    int eye_distance,eye_lateral,eye_segment,focal;
    // How often the player's car has left the road, the pictures that showed it from the roadside, the frame of the last
    // jump that began so, and how many pictures the slow motion has added.
    int jumps,watched,watched_from,added;
    // How far the camera tips with the road, and the other cars against that. See jumps.h.
    int tilt,lean[6];
    // Where the clouds begin in the PVR2's memory, the row of the skyline at the corner of the picture, and the row where the dark
    // ground below them begins, in the upper half of the word. See motion.h.
    int sky,roofs,ground;
#endif
} RaceBus;
#ifdef NSFU_PACK
#define FROM(word) (JOB->eye_##word)
#else
#define FROM(word) (JOB->word)
#endif
/* The ST018 has one program for the street ahead and one for the look back, and room for one of them. The menu's board keeps
 * both here in the 3DO's memory. swap.c exchanges them. It has the last 32 bytes, and the stack begins below it. */
enum { STREETS=0x1c7000, STREETS_BYTES=0x3d00, STREETS_SWAP=0x3fe0 };
#ifdef NSFU_PACK
// What the ST018 keeps for itself behind the bus. Its own 16 KiB are for the program.
typedef struct { int16_t x,y,s,tint; } Highlight;
typedef struct { int x,z,h,w,dir,id,flags; } Ground;
typedef struct {
    int seen[6][7];    // Where each car of the field was drawn last. See pursuit.h.
    Highlight wet[20]; // The lights on the road of this frame. See downtown.h.
    Ground road[18];   // The sector behind the camera, then the road ahead in this frame. The cars stand on sectors 0 to 15 of
                       // that and on the end of the last one.
} StreetNotes;
#define NOTES ((StreetNotes *)(BASE+STATE+0x400))
_Static_assert(sizeof(RaceBus)<=0x400 && 0x400+sizeof(StreetNotes)<=0x1000,"the notes of the ST018 reach other data");
#include "view.h"
#include "field.h"
// Unwrapped race progress sets rank. Spatial queries use the shortest arc.
static inline int physical_gap(int distance,int reference) {
    int gap=distance-reference, lap=JOB->count*2048;
#ifdef NSFU_AUX19
    if(JOB->mode==3) return gap;
#endif
    // Three selectable laps and one traffic respawn beyond the line.
    for(int i=0;i<4;i++) {
        if(gap>lap/2) gap-=lap;
        else if(gap<-lap/2) gap+=lap;
        else break;
    }
    return gap;
}
#endif
static inline int bound(int x, int a, int b) { return x<a?a:x>b?b:x; }
static inline int mag(int x) { return x<0?-x:x; }
static inline unsigned rawxy(int x, int y) { return (x & 65535u) | ((unsigned)y<<16); }
#ifdef NATIVE_480
#define RES 2
#else
#define RES 1
#endif
static inline unsigned xy(int x, int y) {
    return rawxy(bound(x,-185,510)*RES,bound(y,-6,247)*RES);
}
static inline unsigned span(int w,int h) {
    return rawxy(bound(w*RES,1,1023),bound(h*RES,1,511));
}
#define RGB(c) ((((c)&255u)<<16)|((c)&65280u)|(((c)>>16)&255u))
static inline void rect(int x,int y,int w,int h,unsigned rgb) {
    if(x<0){ w+=x; x=0; } if(y<0){ h+=y; y=0; }
    if(w<=0 || h<=0 || x>=320 || y>=240) return;
    GP0=0x60000000|RGB(rgb); GP0=xy(x,y); GP0=span(w,h);
}
static inline void glow(int x,int y,int w,int h,unsigned rgb) {
    if(x<0){ w+=x; x=0; } if(y<0){ h+=y; y=0; }
    if(w<=0 || h<=0 || x>=320 || y>=240) return;
    GP0=0x62000000|RGB(rgb); GP0=xy(x,y); GP0=span(w,h);
}
static inline void quad(unsigned a,unsigned b,unsigned c,unsigned d,unsigned rgb) {
    GP0=0x28000000|RGB(rgb); GP0=a; GP0=b; GP0=c; GP0=d;
}
static inline void tri(unsigned a,unsigned b,unsigned c,unsigned rgb) {
    GP0=0x20000000|RGB(rgb); GP0=a; GP0=b; GP0=c;
}
