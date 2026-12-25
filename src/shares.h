/* SPDX-License-Identifier: Apache-2.0
 * A picture that takes two paints. scripts/shapes.py packs a byte for each texel of a rim. Its lower four bits say how
 * much of the texel is colored by the paint for the rims, as in the PC game, and the upper four how much of it gives way
 * to the paint of the caliper behind the spokes. Fifteen is all. The menu writes the painted picture with a table.
 * Nothing in here touches the board, so tests/shares.c runs it on a PC too.
 * The memory of the PVR2 only takes whole words. A volatile word stays one. */
#pragma once
#include <stdint.h>

enum { SHARE_ROWS=32, SHARE_LEVELS=32 };
/* What becomes of every level of red, green and blue, for each share of the first paint and then of the second one. */
typedef struct { uint32_t level[SHARE_ROWS][3*SHARE_LEVELS]; } ShareTable;

/* One row of the table. A paint colors what is there, or covers it. */
static void share_row(ShareTable *t,int row,const uint8_t *paint) {
    const int cover=row>=16, share=((row&15)*273+8)>>4; /* Of 256. */
    uint32_t *out=t->level[row];
    for(int c=0;c<3;c++) {
        const int color=paint[c]+(paint[c]>>7), shift=10-5*c, keep=256-share+(cover?0:(share*color+128)>>8);
        int value=128+(cover?(share*paint[c]*31+128)>>8:0);
        for(int i=0;i<SHARE_LEVELS;i++,value+=keep) *out++=(uint32_t)(value>>8)<<shift|(c?0:0x8000u);
    }
}
static inline uint32_t share_texel(const ShareTable *t,uint32_t texel,unsigned share) {
    if(share&15) {
        const uint32_t *row=t->level[share&15];
        texel=row[texel>>10&31]|row[SHARE_LEVELS+(texel>>5&31)]|row[2*SHARE_LEVELS+(texel&31)];
    }
    if(share>>4) {
        const uint32_t *row=t->level[16+(share>>4)];
        texel=row[texel>>10&31]|row[SHARE_LEVELS+(texel>>5&31)]|row[2*SHARE_LEVELS+(texel&31)];
    }
    return texel;
}
/* Write the painted texels of some words of shares, four in each. The others stay what they are. */
static void share_mix(const ShareTable *t,const uint32_t *share,const uint32_t *from,volatile uint32_t *to,int words) {
    for(;words;words--,from+=2,to+=2) {
        const uint32_t s=*share++;
        if(s&0xffff) to[0]=share_texel(t,from[0]&0xffff,s&255)|share_texel(t,from[0]>>16,s>>8&255)<<16;
        if(s>>16) to[1]=share_texel(t,from[1]&0xffff,s>>16&255)|share_texel(t,from[1]>>16,s>>24)<<16;
    }
}
