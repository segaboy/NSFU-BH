/* SPDX-License-Identifier: Apache-2.0
 * v19. Countdown and bend cues beneath the lap-progress bar.
 */
#pragma once
#include <stdint.h>

typedef struct {
    uint32_t origin, top[16]; // Four rows. The lower half reflects them.
} Aux19Sprite;

enum { AUX19_IDLE, AUX19_COOL, AUX19_GOLD, AUX19_HOT, AUX19_GO };

// S-DD1 here is BootHush's seed transform, not a compressed ROM decoder.
// A single pen n in 1..2 expands into the packed tracer and stroke 000nn00n.
static void aux19_tiles(unsigned pulse,uint8_t tile[2][16]) {
    volatile uint32_t *seed=(volatile uint32_t *)0x18032100;
    volatile uint8_t *dsp=(volatile uint8_t *)0x18032000;
    seed[1]=1+pulse;
    seed[0]=1;
    uint32_t row=seed[8]<<12;
    *dsp=0x0f;
    *dsp=0x06; *dsp=16; // reverse 32 packed pixels
    for(unsigned y=0;y<4;y++,row>>=4) {
        for(unsigned j=0;j<4;j++) {
            uint8_t pair=(uint8_t)(row>>(24-j*8));
            tile[1][4*y+j]=pair;
            *dsp=pair;
        }
    }
    // The reverse also flipped row order. Restore just the vertical axis.
    for(unsigned y=0;y<4;y++)
        for(unsigned j=0;j<4;j++) tile[0][4*(3-y)+j]=*dsp;
}

static void aux19_stage(Aux19Sprite sprites[4],unsigned left,unsigned right,
                        unsigned digit,unsigned pulse) {
    // PS1 BGR555. The tracer and the arrow both pulse on the cartridge clock.
    static const uint16_t pens[][16]={
        {0x1041,0x3505,0x4167}, {0x1041,0x72c7,0x7f4c},
        {0x1041,0x129c,0x235f}, {0x1041,0x18dc,0x25bf},
        {0x1041,0x3f09,0x57f0}
    };
    volatile uint8_t *o=(volatile uint8_t *)0x18030000;
    uint8_t tile[2][16];
    aux19_tiles(pulse,tile);
    // OBC1 writes four indexed OAM records and combines their X high
    // bits into one byte. The outer left cue straddles the 256 boundary.
    o[0x1ff5]=1;
    for(unsigned i=0;i<4;i++) {
        unsigned side=i>>1;
        unsigned inset=(i&1)*8+(digit?(3-digit)*16:0);
        unsigned x=side?380-inset:252+inset;
        o[0x1ff6]=i;
        o[0x1ff0]=x;
        o[0x1ff1]=48;
        o[0x1ff2]=side^(digit!=0);
        o[0x1ff3]=side?right:left;
        o[0x1ff4]=x>>8;
    }
    unsigned high=o[0x1a00];
    for(unsigned i=0;i<4;i++,high>>=2) {
        volatile uint8_t *entry=o+0x1800+4*i;
        unsigned x=entry[0]|((high&1)<<8);
        sprites[i].origin=rawxy(x,entry[1]);
        const uint8_t *src=tile[entry[2]&1];
        unsigned color=entry[3];
        const uint16_t *ink=pens[color<=AUX19_GO?color:AUX19_IDLE];
        for(unsigned j=0;j<16;j++) {
            unsigned p=src[j];
            sprites[i].top[j]=ink[p>>4]|((uint32_t)ink[p&15]<<16);
        }
    }
}

static void aux19_draw(void) {
    static Aux19Sprite sprites[4];
    static unsigned last=~0u, pulse;
    unsigned phase=JOB->phase;
    if(phase!=1 && phase!=2) return;
    if(!(JOB->frame&3) || last==~0u) {
        volatile uint8_t *rtc=(volatile uint8_t *)0x18032010;
        rtc[1]=0x0d;
        if(rtc[0]==0x0f) pulse=rtc[0]&1; // BCD seconds, units
    }
    unsigned digit=phase==1?drive_digit(&driver):0;
    unsigned left=AUX19_IDLE, right=AUX19_IDLE;
    if(digit) left=right=digit==3?AUX19_COOL:digit==2?AUX19_GOLD:AUX19_HOT;
    else if(JOB->elapsed<45) left=right=AUX19_GO;
    else if(JOB->wrong) left=right=AUX19_HOT;
    else {
        // Signed heading change over the four segments starting 24 m ahead.
        int bend=0, k=JOB->segment+3;
        if(k>=COURSE_COUNT) k-=COURSE_COUNT;
        for(int i=0;i<4;i++) {
            bend+=bound(course[k].bend,-220,220);
            if(++k==COURSE_COUNT) k=0;
        }
        unsigned level=mag(bend)>=240?AUX19_HOT:mag(bend)>=90?AUX19_GOLD:AUX19_COOL;
        if(bend<=-40) left=level;
        if(bend>=40) right=level;
    }
    unsigned state=left|(right<<3)|(digit<<6)|(pulse<<8);
    if(state!=last) {
        aux19_stage(sprites,left,right,digit,pulse);
        last=state;
    }
    if(display_off) return;
    for(unsigned i=0;i<4;i++) {
        const uint32_t *top=sprites[i].top;
        GP0=0xa0000000; GP0=sprites[i].origin; GP0=rawxy(8,8);
        for(unsigned j=0;j<16;j++) GP0=top[j];
        for(int j=12;j>=0;j-=4) {
            GP0=top[j]; GP0=top[j+1]; GP0=top[j+2]; GP0=top[j+3];
        }
    }
}
