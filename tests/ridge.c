/* SPDX-License-Identifier: Apache-2.0
 * Hang black sheets behind the crests of a made-up road, for tests/test_jumps.py. stdin has the number of sectors, and the bend, the
 * rise and the width of each one. Then each line is a picture: the view, whether the player looks back, the place along the road and
 * beside its middle, how much of every slope the camera takes along, and how far it is above its place.
 * Prints the sheets, each with its upper row and its depth in cm, and behind a bar the rows of the road: how far away they are, how
 * high, and where they lie in the picture. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define NSFU_PACK
#define NSFU_HUB
#define NATIVE_480
#define PS1_GPU_BASE 0u
static uint32_t tables[0x500000/4], sent[4096];
static int words;
#define PVR2_VRAM_BASE ((uintptr_t)tables)
#define PVR2_FIFO_BASE 0x1000u
static uintptr_t base;
#define BASE base
#include "board.h"
#undef PORT
#define PORT(a) sent[(void)(a),words++]
#undef GP0
#define GP0 sent[4095]
static RaceBus bus;
#define COURSE_HILLS 1
#define COURSE_JUMPS 1
#define COURSE_COUNT sectors
static int sectors;
static struct Road { short bend,slope,width; unsigned short scenery; } course[512];
static int section(int distance) { return (distance>>11)%sectors; }
static int inverse[2048];
#define looks_back (bus.back)
static int facing(int n) { return looks_back?-n:n; }
static inline void block_send(unsigned a,unsigned b,unsigned c,unsigned d) {
    sent[words++]=a; sent[words++]=b; sent[words++]=c; sent[words++]=d;
    for(int i=0;i<4;i++) sent[words++]=0;
}
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
static void h_line(int x,int y,int w,int h,unsigned rgb) { (void)x; (void)y; (void)w; (void)h; (void)rgb; }
static void near_patch(int x,int y,int z,int w,int h,unsigned rgb,int mode) { h_line(x,y,w,h,rgb); (void)z; (void)mode; }
#include "boost_fx.h"
#include "ahead.h"
#include "finish.h"
#pragma GCC diagnostic pop

static float number(uint32_t bits) { float f; memcpy(&f,&bits,4); return f; }
static uint32_t bits(float f) { uint32_t n; memcpy(&n,&f,4); return n; }

int main(void) {
    int view,back,at,lateral,tilt,lift;
    base=(uintptr_t)&bus-STATE;
    if(scanf("%d",&sectors)!=1 || sectors>512) return 1;
    for(int i=0;i<sectors;i++) if(scanf("%hd %hd %hd",&course[i].bend,&course[i].slope,&course[i].width)!=3) return 1;
    for(int i=0;i<2048;i++) inverse[i]=65536/(i?i:1);
    /* What the ST018 writes there for the other cars: the rows as floats, and how near each centimetre is. */
    for(int i=0;i<480;i++) tables[0x464000/4+8*i]=bits((float)i);
    for(int i=0;i<16384;i++) tables[0x440004/4+2*i]=bits(1/(float)(i?i:1));
    bus.phase=2; bus.focal=400; bus.camera_x=320; bus.camera_y=207; bus.gap=-1;
    while(scanf("%d %d %d %d %d %d",&view,&back,&at,&lateral,&tilt,&lift)==6) {
        bus.view=view; bus.back=back; bus.tilt=tilt; bus.lift=lift;
        bus.distance=bus.eye_distance=at; bus.lateral=bus.eye_lateral=lateral; bus.segment=bus.eye_segment=section(at);
        words=0;
        ridge_draw();
        for(int i=0;i<words;i+=40) {
            const uint32_t *v=sent+i+8;
            /* Four corners from the left to the right edge, and from there down to the last row, all equally far away and black. */
            for(int k=0;k<4;k++) if(v[8*k]!=(k<3?0xe0000000:0xf0000000) || number(v[8*k+1])!=640*(k&1) || v[8*k+2]!=(k&2?bits(480):v[2])
                                    || v[8*k+3]!=v[3] || v[8*k+6]!=0xff000000) return 2;
            printf("%d %d;",(int)number(v[2]),(int)(1/number(v[3])+.5f));
        }
        printf("-1;");
        for(int i=0;i<AHEAD;i++) printf("%d %d %d;",ahead[i].z,ahead[i].h,ahead[i].z<150?0:road_cut(ahead[i].x,ahead[i].z,ahead[i].h,0).y);
        printf("\n");
    }
    return 0;
}
