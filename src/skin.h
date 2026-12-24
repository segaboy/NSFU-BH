/* SPDX-License-Identifier: Apache-2.0
 * The picture on the paint of a car that wears vinyls: its paint, up to four
 * layers of vinyl, and the lines of its doors. scripts/skins.py packs a layer
 * in tiles of 16 by 16 texels, which are empty, of one color, or have four
 * bits for each texel. The menu mixes them into one texture for the PVR2.
 * Nothing in here touches the board, so tests/skin.c runs it on a PC too.
 * The memory of the PVR2 only takes whole words. A volatile word stays one. */
#pragma once
#include <stdint.h>

enum { SKIN_SIDE=512, SKIN_ROW=SKIN_SIDE/16, SKIN_TILES=SKIN_ROW*SKIN_ROW, SKIN_BYTES=2*SKIN_SIDE*SKIN_SIDE,
       SKIN_LAYERS=4, SKIN_INKS=3 };
#define SKIN_MAGIC 0x314b534eu     /* NSK1 */
typedef struct {
    uint32_t magic;
    uint32_t inks;                 /* How many colors the player picks. Without any, the layer has its own. */
    uint32_t tiles, spare;
    uint32_t color[16];            /* Red, green and blue, or the shares of three inks. Then how much it covers. The first one is nothing. */
    uint32_t map[SKIN_TILES/2];    /* Two tiles in a word: a color, or 16 plus the number of a tile below. */
} SkinLayer;
_Static_assert(sizeof(SkinLayer)==2128,"layout of a layer");

/* What the mixer knows about the layer in work. Each table has two texels for every byte of a tile. */
typedef struct {
    uint32_t paint;                /* The paint alone. */
    uint32_t plain[256];           /* The layer on it. */
    uint32_t keep[256], half[256], add[256]; /* And on another layer: what to keep of that, whole or halved, and what to add. */
    uint8_t drawn[SKIN_TILES];     /* Tiles that have more than paint. */
} SkinMixer;

/* A share of 255 is all. */
static inline unsigned skin_full(unsigned share) { return share+(share>>7); }
/* Five, six and five bits for a color of three bytes, with red in the lowest. */
static inline unsigned skin_pack(unsigned r,unsigned g,unsigned b) {
    return ((r*249+1014)>>11)<<11|((g*253+505)>>10)<<5|(b*249+1014)>>11;
}
static inline unsigned skin_byte(uint32_t rgb,int c) { return rgb>>8*c&255; }

/* Begin a picture. Colors have red in their lowest byte. */
static void skin_begin(SkinMixer *m,uint32_t paint) {
    unsigned one=skin_pack(skin_byte(paint,0),skin_byte(paint,1),skin_byte(paint,2));
    m->paint=one|one<<16;
    for(int i=0;i<SKIN_TILES/4;i++) ((uint32_t *)m->drawn)[i]=0;
}
/* Make the tables for the next layer. bright is how a color shows in the finish of the paint. 128 is gloss. */
static void skin_open(SkinMixer *m,const volatile SkinLayer *layer,uint32_t paint,const uint32_t *ink,unsigned bright) {
    uint32_t plain[16], keep[16], half[16], add[16];
    unsigned inks=layer->inks;
    for(int i=0;i<16;i++) {
        uint32_t word=layer->color[i];
        unsigned cover=i?skin_full(word>>24):0, own[3], on[3];
        for(int c=0;c<3;c++) {
            unsigned v=skin_byte(word,c);
            if(inks) {
                v=128;
                for(int k=0;k<SKIN_INKS;k++) v+=skin_full(skin_byte(word,k))*skin_byte(ink[k],c);
                v>>=8;
            }
            v=v*bright>>7;
            own[c]=v>255?255:v;
            on[c]=(skin_byte(paint,c)*(256-cover)+own[c]*cover+128)>>8;
        }
        unsigned color=skin_pack(own[0],own[1],own[2]);
        plain[i]=skin_pack(on[0],on[1],on[2]);
        /* Over another layer there are only three steps: nothing, half of each, or all of it. */
        keep[i]=cover<64?0xffff:0;
        half[i]=cover<64 || cover>=192?0:0x7bef;
        add[i]=cover<64?0:cover<192?color>>1&0x7bef:color;
    }
    for(int i=0;i<256;i++) {
        int a=i&15, b=i>>4;
        m->plain[i]=plain[a]|plain[b]<<16;
        m->keep[i]=keep[a]|keep[b]<<16;
        m->half[i]=half[a]|half[b]<<16;
        m->add[i]=add[a]|add[b]<<16;
    }
}
/* The first word of a tile in the picture. */
static inline unsigned skin_place(unsigned tile) { return tile/SKIN_ROW*(8*SKIN_SIDE)+tile%SKIN_ROW*8; }
/* One color for a whole tile. */
static void skin_fill(uint32_t *out,uint32_t two) {
    for(int y=0;y<16;y++,out+=SKIN_SIDE/2) {
        out[0]=two; out[1]=two; out[2]=two; out[3]=two;
        out[4]=two; out[5]=two; out[6]=two; out[7]=two;
    }
}
/* Put a tile of a layer into the picture. Returns 0 if it was empty, 1 for one color and more for more work. */
static int skin_tile(SkinMixer *m,const volatile SkinLayer *layer,unsigned tile,uint32_t *picture) {
    static uint32_t flat[32];
    unsigned code=layer->map[tile>>1]>>16*(tile&1)&0xffff;
    if(!code) return 0;
    uint32_t *out=picture+skin_place(tile);
    /* A tile of one color has no texels of its own. */
    const volatile uint32_t *in=(const volatile uint32_t *)(layer+1)+(code<16?0:32*(code-16));
    if(!m->drawn[tile]) {
        const uint32_t *pair=m->plain;
        m->drawn[tile]=1;
        if(code<16) {
            skin_fill(out,pair[code*17]);
            return 1;
        }
        for(int y=0;y<16;y++,out+=SKIN_SIDE/2) {
            uint32_t a=*in++, b=*in++;
            out[0]=pair[a&255]; out[1]=pair[a>>8&255]; out[2]=pair[a>>16&255]; out[3]=pair[a>>24];
            out[4]=pair[b&255]; out[5]=pair[b>>8&255]; out[6]=pair[b>>16&255]; out[7]=pair[b>>24];
        }
        return 4;
    }
    if(code<16) {
        code*=17;
        if(!m->keep[code] && !m->half[code]) {
            skin_fill(out,m->add[code]);
            return 1;
        }
        for(int i=0;i<32;i++) flat[i]=code*0x1010101u;
        in=flat;
    }
    for(int y=0;y<16;y++,out+=SKIN_SIDE/2-8) for(int k=0;k<2;k++) {
        uint32_t eight=*in++;
        for(int i=0;i<4;i++,out++,eight>>=8) {
            unsigned two=eight&255;
            if(two) *out=(*out&m->keep[two])+(*out>>1&m->half[two])+m->add[two];
        }
    }
    return 8;
}
/* The paint for a tile that no layer has touched. */
static int skin_rest(const SkinMixer *m,unsigned tile,uint32_t *picture) {
    if(m->drawn[tile]) return 0;
    skin_fill(picture+skin_place(tile),m->paint);
    return 1;
}
