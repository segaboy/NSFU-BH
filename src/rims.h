/* SPDX-License-Identifier: Apache-2.0
 * The rims of the player's car in a paint of their own, and the calipers behind them. A block with rims comes from the
 * disc as they were made, and behind its texture it has the shares of shares.h. The menu keeps a copy of both in the
 * 3DO's memory and writes the painted picture into the block, in the time that its frames have left. A new block gets
 * its paint before anybody sees it, and the one on the screen where it is. Part of front.h. */
#pragma once
#include "shares.h"

enum { RIM_SIDE=128, RIM_WORDS=RIM_SIDE*RIM_SIDE/4, RIM_BYTES=12*RIM_WORDS }; /* Of shares, and of the picture with them. */
/* This outlives a race program. */
typedef struct {
    uint32_t block, spare[3];      /* The block on the desk by its first sector, or zero. */
    ShareTable table;
    uint32_t texel[2*RIM_WORDS], share[RIM_WORDS];
} RimDesk;
#define RIMS ((RimDesk *)HUB_RIMS)
_Static_assert(HUB_STREETS_END<=HUB_RIMS && HUB_RIMS+sizeof(RimDesk)<=HUB_STACK-0x8000u,"the desk of the rims shares memory");
/* What the picture of a block shows: the paint of the rims, and from bit 8 on that of the calipers, counted from two.
 * Iron ones are one, and those that a car comes with are zero, like rims without paint. */
enum { RIMS_IRON=1, RIMS_PAINTS=2, RIMS_BUSY=1<<16 };
static struct {
    unsigned block, making;        /* What is in work: a block, and what its picture will show. */
    unsigned lost;                 /* A block without shares. */
    int step;                      /* Zero is the first piece of the picture, and before it come the desk and the table. */
} rims;

/* How good the brakes of the car on display are. */
static unsigned rims_brakes(void) { return part_level(HUB->tune==HUB_OWN?front_mix():part_tune(HUB->tune),PART_BRAKES); }
static unsigned rims_wish(void) {
    unsigned calipers=rims_brakes()?accent_get(accent_worn,ACCENT_BRAKES)+RIMS_IRON:0;
    return accent_get(accent_worn,ACCENT_RIMS)|calipers<<8;
}
static const Shape *rims_block(int row) { return (const Shape *)(PVR2_VRAM_BASE+block_row[row]+block_place[BLOCK_RIMS]); }
/* The row with the rims of the car on display if they should look different, or -1. */
static int rims_next(void) {
    unsigned wanted, row=block_second>>BLOCK_RIMS&1;
    if(HUB->shapes_car!=HUB->car) return -1;
    wanted=front_block(BLOCK_RIMS);
    if(!wanted || wanted==rims.lost) return -1;
    if(HUB->block[row][BLOCK_RIMS]!=wanted) row^=1;
    return HUB->block[row][BLOCK_RIMS]!=wanted || HUB->rims[row]==rims_wish()?-1:(int)row;
}
/* Do one piece of work if it takes less than left, in microseconds. */
static int rims_work(int left) {
    enum { PIECE=500, COPY=512, WORDS=16 }; /* No piece takes longer, and what one does: words to copy, or words of shares. */
    const int row=left<PIECE?-1:rims_next();
    if(row<0) return 0;
    const unsigned block=HUB->block[row][BLOCK_RIMS], wish=rims_wish(), making=wish|(unsigned)row<<24;
    const Shape *b=rims_block(row);
    volatile uint32_t *picture=(volatile uint32_t *)((char *)b+b->texture);
    if(rims.block!=block || rims.making!=making) {
        if(!(b->copies>>18&1)) { rims.lost=block; return 1; }
        rims.step=-SHARE_ROWS;
        if(RIMS->block!=block) {
            /* The disc has the picture without paint. */
            if(HUB->rims[row]) { HUB->block[row][BLOCK_RIMS]=HUB->rims[row]=0; return 0; }
            RIMS->block=0;
            rims.step-=RIM_BYTES/4/COPY;
        }
        rims.block=block;
        rims.making=making;
    }
    if(rims.step<-SHARE_ROWS) {
        /* The shares lie behind the picture, here as there. */
        uint32_t *to=RIMS->texel+RIM_BYTES/4+(rims.step+SHARE_ROWS)*COPY;
        const volatile uint32_t *from=picture+(to-RIMS->texel);
        for(int i=0;i<COPY;i+=4,to+=4,from+=4) { to[0]=from[0]; to[1]=from[1]; to[2]=from[2]; to[3]=from[3]; }
        if(++rims.step==-SHARE_ROWS) RIMS->block=block;
    } else if(rims.step<0) {
        static const uint8_t iron[]={118,122,130}, bare[]={255,255,255};
        const int line=SHARE_ROWS+rims.step++;
        const unsigned own=wish&255, calipers=wish>>8;
        HUB->rims[row]=RIMS_BUSY;
        share_row(&RIMS->table,line,line<16?own?LOOKS->accent[ACCENT_RIMS-1][own-1].color:bare:
                  calipers<RIMS_PAINTS?iron:LOOKS->accent[ACCENT_BRAKES-1][calipers-RIMS_PAINTS].color);
        /* The brakes that a car comes with stay in the dark. */
        if(line>16 && !calipers) for(int i=0;i<3*SHARE_LEVELS;i++) RIMS->table.level[line][i]=RIMS->table.level[0][i];
    } else {
        const int at=2*WORDS*rims.step;
        share_mix(&RIMS->table,RIMS->share+at/2,RIMS->texel+at,picture+at,WORDS);
        if(++rims.step==RIM_WORDS/WORDS) {
            HUB->rims[row]=wish;
            rims.block=0;
        }
    }
    return 1;
}
