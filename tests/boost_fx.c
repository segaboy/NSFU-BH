/* SPDX-License-Identifier: Apache-2.0
 * Inspect GP0 packets from the ARM60 effect on a synthetic avenue.
 */
#include <assert.h>
#include <stdint.h>
#include <string.h>
#define NSFU_PACK
#define NATIVE_480
#define PS1_GPU_BASE 0u
#define BASE 0u
#include "board.h"
#undef JOB
#undef GP0

static RaceBus bus;
static unsigned stream[128];
static int count;
static int inverse[2048];
static int looks_back;
#define JOB (&bus)
#define GP0 stream[count++]
#define COURSE_COUNT 32
static struct Road { short bend,slope,width; unsigned short scenery; } course[COURSE_COUNT];
#include "boost_fx.h"

static int draw(void) {
    count=0;
    boost_fx_draw();
    if(!count) return 0;
    assert(count<=109 && count%9==1 && stream[count-1]==0xe1000000);
    for(int i=0;i<count-1;i+=9) {
        assert((stream[i]>>24)==0x2e);
        assert(stream[i+2]>>22==504 && stream[i+4]>>16==0xba);
        for(int j=1;j<=7;j+=2) {
            unsigned y=stream[i+j]>>16;
            assert(y>=136 && y<=299);
        }
        int start=(int16_t)stream[i+1], end=(int16_t)stream[i+3];
        assert(mag(end-bus.camera_x)>mag(start-bus.camera_x));
    }
    return count/9;
}

int main(void) {
    for(int i=1;i<2048;i++) inverse[i]=65536/i;
    for(int i=0;i<COURSE_COUNT;i++) course[i]=(struct Road){0,0,1400,3};
    boost_fx_reset();
    bus.phase=2; bus.camera_x=320; bus.camera_y=207; bus.speed=190;
    assert(!draw() && count==0);
    bus.boosting=1;
    for(int i=1;i<=6;i++) {
        assert(draw()>0);
        assert(boost_exposure==i*24);
    }
    unsigned first[128];
    memcpy(first,stream,sizeof stream);
    bus.phase=3;
    assert(!draw() && count==0);
    bus.phase=2;
    assert(draw()>0 && !memcmp(first,stream,sizeof stream));
    for(int t=0;t<64;t++) {
        bus.segment=t%COURSE_COUNT;
        bus.distance=t*413;
        bus.lateral=(t-32)*90;
        bus.camera_x=303+t/2;
        bus.camera_y=197+t/4;
        bus.camera_z=(t*13)&~31;
        bus.view=t&1;
        course[bus.segment].bend=t*10-320;
        draw();
    }
    // The look back has no trails. They end meanwhile, and the street ahead
    // shows only what is left of them.
    bus.boosting=0; looks_back=1;
    int before=boost_exposure;
    for(int i=1;i<=3;i++) {
        assert(!draw() && count==0);
        assert(boost_exposure==before-14*i);
    }
    looks_back=0;
    assert(draw()>0);
    for(int i=0;i<11;i++) draw();
    assert(count==0 && !boost_exposure);
    bus.boosting=1;
    bus.speed=-10;
    assert(!draw() && count==0);
    bus.speed=140;
    draw();
    boost_fx_reset();
    assert(!boost_exposure);
    return 0;
}
