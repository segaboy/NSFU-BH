/* SPDX-License-Identifier: Apache-2.0
 * ARM60 <-> Genesis 68000 over the existing sequenced worker mailbox.
 * The command devices use driver-relative axes. Never dereference a
 * big-endian mailbox word directly from the little-endian ARM.
 */
#pragma once
#define APPROACH ((volatile unsigned char *)(ARM60_GENESIS_RAM_BASE+0x780))
static void signal_pair(int pos,unsigned value) {
    APPROACH[pos]=value>>8;
    APPROACH[pos+1]=value;
}
static int read_pair(int pos) {
    return (int16_t)((APPROACH[pos]<<8)|APPROACH[pos+1]);
}
static void proximity_request(void) {
    int best=0x7fffffff, dx=0,dz=48000,speed=0;
    for(int i=0;i<6;++i) {
        if(pack_absent(i)) continue;
#ifdef NSFU_DRIFT
#ifdef NSFU_DRAG_COURSE
        if(pack_cars[i].done) continue;
#endif
        if(solo || (elimination && i<3 && knockout.out[i])) continue;
#endif
        int x=JOB->field[i].lateral-driver.lateral;
        int z=physical_gap(JOB->field[i].distance,driver.distance);
        int cost=mag(x)+mag(z);
        if(cost<best) {
            best=cost; dx=x; dz=z;
            speed=(driver.speed-JOB->field[i].speed)*(z<0?-1:1);
        }
    }
    signal_pair(0,(JOB->body_yaw*182)>>8);
    signal_pair(2,bound(dx>>2,-12000,12000));
    signal_pair(4,bound(dz>>2,-12000,12000));
    signal_pair(6,speed>64?speed>>6:1);
}
static void proximity_read(void) {
    JOB->near_side=read_pair(8); JOB->near_forward=read_pair(10);
    JOB->range_q6=read_pair(12); JOB->approach_q4=read_pair(14);
}
static void proximity_draw(void) {
    if(JOB->phase!=2 || JOB->range_q6>12*64 || looks_back || display_off) return;
    // Amber side marker by the mirror. Two bars indicate a closing gap
    // under a second. An immediate side conflict also turns it red.
    int sign=JOB->near_side<0?-1:1;
    int x=320+sign*145, y=80-bound(JOB->near_forward>>5,-15,15);
    int urgent=JOB->approach_q4<16 || JOB->range_q6<260;
    for(int i=0;i<=urgent;++i) {
        unsigned c=urgent?0xff4820:0xffbf44;
        tri(rawxy(x,y),rawxy(x-sign*8,y-8),rawxy(x-sign*8,y+8),c);
        x+=sign*10;
    }
    ++JOB->alerts;
}
