/* SPDX-License-Identifier: Apache-2.0
 * ARM60 steering strip. CartridgeBus accepts byte accesses only.
 * The guest reads the completed race snapshot and owns the HUD history.
 */
#pragma once
#include <stdint.h>
#include "view.h"

#define CART19_MBC3 ((volatile uint8_t *)0x18000000u)
#define CART19_MBC7 ((volatile uint8_t *)0x18010000u)
#define CART19_MMC3 ((volatile uint8_t *)0x18020000u)

// LC56, MSB first. Raise CLK with CS and DI stable.
static void cart19_shift(unsigned value,unsigned bits) {
    while(bits) {
        unsigned low=0x80|(((value>>--bits)&1)<<1);
        CART19_MBC7[0xa080]=low;
        CART19_MBC7[0xa080]=low|0x40;
    }
}

static unsigned cart19_read_trim(void) {
    unsigned trim=0;
    cart19_shift(0x600,11); // Start, READ word 0. Skip the dummy zero.
    for(int i=0;i<16;i++) {
        cart19_shift(0,1);
        trim=(trim<<1)|(CART19_MBC7[0xa080]&1);
    }
    CART19_MBC7[0xa080]=0;
    return trim;
}

static int cart19_init(void) {
    CART19_MBC3[0]=0x0a;
    CART19_MBC3[0x2000]=1; // wheel response table
    CART19_MBC3[0x4000]=1; // SRAM bank 1
    CART19_MBC3[0xa000]=64;

    CART19_MMC3[0x8000]=6;
    CART19_MMC3[0x8001]=1; // PRG bank 1 at $8000
    CART19_MMC3[0x8000]=0;
    CART19_MMC3[0x8001]=2; // CHR pair 2/3 at $0000
    CART19_MMC3[0xa001]=0x80;
    CART19_MMC3[0x6000]=64;
    CART19_MMC3[0x23b0]=0; // nametable row 29, column 16

    CART19_MBC7[0]=0x0a;
    CART19_MBC7[0x2000]=1; // slip table
    CART19_MBC7[0x4000]=0x40;
    unsigned trim=cart19_read_trim();
    if(trim==0xffff) {
        // A blank cartridge learns the synthetic idle envelope once.
        // One count of either axis represents 1/8 degree on the display.
        CART19_MBC7[0xa000]=0x55;
        CART19_MBC7[0xa010]=0xaa;
        int x=CART19_MBC7[0xa020], y=CART19_MBC7[0xa040];
        x=mag((x|(CART19_MBC7[0xa030]<<8))-0x81d0);
        y=mag((y|(CART19_MBC7[0xa050]<<8))-0x81d0);
        cart19_shift(0x4c0,11); // EWEN
        CART19_MBC7[0xa080]=0;
        cart19_shift(0x500,11); // WRITE word 0
        cart19_shift(bound(x>y?x:y,0,4)*32,16);
        CART19_MBC7[0xa080]=0;
        cart19_shift(0x400,11); // EWDS
        CART19_MBC7[0xa080]=0;
        trim=cart19_read_trim();
    }
    return bound((int)trim,0,128);
}

static inline void cart19_rect(int x,int y,int w,int h,unsigned rgb) {
    GP0=0x60000000|RGB(rgb); GP0=rawxy(x,y); GP0=rawxy(w,h);
}

// Each glyph row contains one pair of lit pixels, at columns 2, 3 or 4.
static inline int cart19_run(unsigned row) {
    return (row&0x20)?-2:(row&0x10)?-1:0;
}

static void cart19_draw(void) {
    static int trim=-1;
    if(trim<0) trim=cart19_init();
    if(!JOB->phase || JOB->phase>=3) return;

    int wheel=JOB->steer;
    int q=bound((mag(wheel)-trim+32)>>6,0,180);
    int target=CART19_MBC3[0x4000+q];
    if(wheel<0) target=-target;
    // Halve the error each picture, rounding toward the incoming position.
    int prev=CART19_MBC3[0xa000]-64;
    int pos=(prev+target+(target>prev))>>1;
    if(JOB->phase==1) pos=0;
    CART19_MBC3[0xa000]=pos+64;

    // The peak follows a new lock immediately and recedes two pixels/frame.
    int peak=CART19_MMC3[0x6000]-64;
    peak-=bound(peak,-2,2);
    if(mag(pos)>mag(peak) || pos*peak<0 || JOB->phase==1) peak=pos;
    CART19_MMC3[0x6000]=peak+64;

#ifdef NSFU_PACK
    int slip=bound(mag(JOB->slip_angle)>>6,0,56);
#else
    int slip=bound(JOB->skid*8,0,56);
#endif
    unsigned palette=0x8000+3u*CART19_MBC7[0x4000+slip];
    unsigned color=CART19_MMC3[palette]<<16;
    color|=CART19_MMC3[palette+1]<<8;
    color|=CART19_MMC3[palette+2];

    // Hysteresis keeps the neutral needle steady during small corrections.
    int glyph=CART19_MMC3[0x23b0];
    if(!pos || pos*prev<0) glyph=0;
    if(mag(pos)>=3) glyph=pos<0?1:2;
    CART19_MMC3[0x23b0]=glyph;
    int tile=glyph*16;
    int edge=320+pos+cart19_run(CART19_MMC3[tile]);
    int middle=320+pos+cart19_run(CART19_MMC3[tile+2]);

    if(display_off) return;
    const int y=JOB->view==VIEW_CLOSE?448:424; // Below the car, which reaches lower for the close camera.
    cart19_rect(250,y+2,140,4,0x0b1027);
    cart19_rect(256,y+3,128,2,0x394962);
    cart19_rect(319,y+1,2,6,0x8a9cb6);
    if(pos) cart19_rect(pos<0?320+pos:320,y+3,mag(pos),2,color);
    if(mag(peak-pos)>3) cart19_rect(319+peak,y+1,2,6,0xc6d4ec);
    cart19_rect(edge,y,2,2,color);
    cart19_rect(middle,y+2,2,4,color);
    cart19_rect(edge,y+6,2,2,color);
}
