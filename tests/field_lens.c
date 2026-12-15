/* SPDX-License-Identifier: Apache-2.0
 * Exercise both production transform loops on the same mock triangle.
 * The host substitutes storage for the device ports. No player data.
 */
#include <stdlib.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#define CHECK(e) do { if(!(e)) { fprintf(stderr, "line %d: %s\n", __LINE__, #e); exit(1); } } while (0)
#define NSFU_PACK
static unsigned vram[0x500000/4],ports[0x2000/4];
#define PVR2_VRAM_BASE ((uintptr_t)vram)
#define PVR2_BASE ((uintptr_t)ports)
#define PVR2_FIFO_BASE (PVR2_BASE+0x1200)
#define PS1_GPU_BASE PVR2_BASE
static uintptr_t base_address;
#define BASE base_address
#include "board.h"
static RaceBus race;
#define SATPTR(n) (ports+(n))
#define SATREG(n) ports[(n)/4]
#define part(...) ((void)0)
static unsigned *car_list;
#include "chase.h"

typedef struct { int x,z,h,w,dir,id,flags; } Ground;
typedef struct { int x,y,w,s; } Projected;
static Ground line[24];
static int front,center,horizon;
#define fx(...) ((void)0)
static Projected point(int x,int z,int h,int w) {
    return (Projected){center+400*x/z,horizon+400*(260-h)/z,w,1024000/z};
}
#include "pursuit.h"

static float value(unsigned bits) {
    float f;
    memcpy(&f,&bits,4);
    return f;
}

int main(void) {
    base_address=(uintptr_t)&race-STATE;
    FILE *file=fopen("test.bin","rb");
    CHECK(file);
    CHECK(fread(vram+0x100000/4,1,0x3a0000,file)==0x3a0000);
    fclose(file);
    JOB->count=551;
    JOB->phase=2;
    JOB->distance=551*2048;
    for(int degrees=-24;degrees<=24;degrees+=8) {
        JOB->camera_x=center=320-degrees;
        JOB->camera_y=horizon=207+(degrees>>2);
        JOB->camera_z=(degrees+24)*16;
        JOB->body_yaw=degrees*256;
        pvr_prepare();
        JOB->visible=0;
        for(int i=0;i<6;++i) {
            JOB->scene[i].distance=i&1?0:JOB->distance;
            JOB->scene[i].yaw=JOB->body_yaw;
            vehicle3d(i);
            CHECK(JOB->submitted[i]==1);
            const unsigned *list=vram+(0x402000+((i<4?i:i+4)<<16))/4;
            for(int j=0;j<3;++j)
                for(int k=1;k<=3;++k) {
                    float delta=value(list[j*8+k])-value(PVR_LIST[j*8+k]);
                    CHECK(fabsf(delta)<(k==3?.001f:1.5f));
                }
        }
        CHECK(JOB->visible==63);
        pvr_field();
    }
    for(int i=0;i<6;++i) CHECK(JOB->draws[i]==7);
    return 0;
}
