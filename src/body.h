/* SPDX-License-Identifier: Apache-2.0
 * ARM60 issues one VDP1 command list per chase view. VRAM offsets are bytes.
 * The upper 4 KiB contain list, Gouraud table and the per-view mount points. */
#pragma once
#define SATREG(off) (*(volatile uint16_t *)(SATURN_VDP1_BASE+(off)))
#define SATPTR(off) ((volatile uint16_t *)(SATURN_VDP1_VRAM_BASE+(off)))

static volatile uint16_t *car_list;
static void part(int src,int w,int h,int x,int y,int mode,int zoom) {
    volatile uint16_t *cmd=car_list;
    cmd[0]=zoom!=0; cmd[2]=mode; cmd[4]=src>>3;
    cmd[5]=w*32+h; cmd[6]=x-64; cmd[7]=y-224;
    // Keep the player body and its contact shadow on the same 9:8 grid.
    int stretch=(src==0x68000 || (src>=0x1000 && src<0x64000))?w/8:0;
    cmd[10]=x-64+w+stretch-1; cmd[11]=y-224+zoom-1;
    cmd[14]=0x600>>3;
    car_list=cmd+16;
}

#ifdef NSFU_TA
#include "chase.h"
#else
static void draw_car(void) {
    int yaw=bound(JOB->steer>>8,-17,17);
    int view=bound(5+(yaw+(yaw<0?-1:1))/3,0,10);
    int cx=320-yaw, top=JOB->horizon+81;
    const volatile int16_t *mount=(const volatile int16_t *)SATPTR(2048+view*16);
    car_list=SATPTR(0);
    top-=6;
    part(0x68000,128,44,cx-72,top+68,0xa9,49);
    part(0x68000,128,44,cx-72,top+74,0xa9,38);
    // Offset the reflected color with alternating pools of street light.
    static const int tint[4]={0,4-1024*4,3*32-2*1024,6+2*32-1024};
    int phase=((JOB->distance>>7)&63)-32;
    int strength=(32-mag(phase))>>3;
    int offset=0x4210+tint[JOB->style&3]+(strength-2)*1057;
    volatile uint16_t *shades=SATPTR(0x600);
    shades[0]=offset+1057; shades[1]=offset+1057;
    shades[2]=offset-1057; shades[3]=offset-1057;
    part(0x1000+view*36608,176,104,cx-99,top,0xac,117);
    int light=bound(JOB->lights,0,5);
    for(int j=0;j<2;j++) {
        int lx=cx-99+((9*mount[2*j])>>3), ly=top+((9*mount[2*j+1])>>3);
        part(0x64000+(light>=3)*0x1000,48,24,lx-24,ly-8-light,0xab,16+2*light);
        if(JOB->backup) part(0x66000,48,24,lx-24,ly,0xab,11);
        int tail=mount[4+2*j];
        if(tail<0) continue;
        int ex=cx-99+((tail*9)>>3),ey=top+((9*mount[5+2*j])>>3);
        if(JOB->flame)
            part(0x67000,32,48,ex-16,ey-3,0xab,13+JOB->flame*5+((JOB->frame*7)&7));
    }
    *car_list=0x8000;
    FENCE();
    SATREG(0x20)=64; SATREG(0x22)=224; SATREG(0x24)=1; SATREG(4)=1;
}
#endif
