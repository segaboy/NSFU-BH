/* SPDX-License-Identifier: Apache-2.0
 * Stickers with the names of makers on the player's car. One on the paint
 * goes into the picture of skin.h, and one on a window into the texture of
 * the car's body. scripts/stickers.py has cut a picture for each place, with
 * four bits for each texel: the number of one of 16 entries.
 * Nothing in here touches the board, so tests/sticker.c runs it on a PC too.
 * The memory of the PVR2 only takes whole words. A volatile word stays one. */
#pragma once
#include <stdint.h>

enum { STICKER_ENTRIES=16, STICKER_SPAN=8 };  /* A word of a sticker has eight texels, which are four words of the picture. */
enum { PANE_WIDE=256, PANE_HIGH=32 };         /* A window. */

/* The zones of a car in the order of the page, and the bytes that hold their stickers: number of the maker, and above it
 * bit 7 for its black one. Zero is what the car comes with, a name on its rear window and nothing elsewhere. */
enum { ZONE_FRONT, ZONE_REAR, ZONE_LEFT_DOOR, ZONE_RIGHT_DOOR, ZONE_LEFT_PANEL, ZONE_RIGHT_PANEL, ZONE_HOOD, ZONES };
enum { STICKER_WORDS=7, STICKER_BYTES=4*STICKER_WORDS, STICKER_LAYOUT=26 };
enum { STICKER_BLACK=128, STICKER_MARK=126, STICKER_NONE=127 }; /* A frame that shows an empty place, and a bare window. */
/* The places on the paint have a number of their own. Panels and the hood have two layouts, so a car has at most 24 stickers there.
 * Those on its sides come again for each wide body. */
enum { STICKER_USUAL=30, STICKER_SIDES=18, STICKER_PLACES=84, STICKER_ON_PAINT=2, STICKER_MOST=24 };
static const struct { uint8_t byte, count[2], place[2]; } sticker_zone[ZONES]={
    {0,{1,0},{0,0}},{1,{1,0},{0,0}},{2,{6,0},{0,0}},{8,{6,0},{6,0}},{14,{1,2},{12,13}},{16,{1,2},{15,16}},{18,{4,8},{18,22}}};

static inline int sticker_place(int zone,int layout,int i,int wide) {
    int place=sticker_zone[zone].place[layout]+i;
    return wide && place<STICKER_SIDES?STICKER_USUAL+STICKER_SIDES*(wide-1)+place:place;
}

static inline unsigned sticker_get(const volatile uint32_t *s,int at) { return s[at>>2]>>8*(at&3)&255; }
static inline void sticker_set(volatile uint32_t *s,int at,unsigned value) {
    int shift=8*(at&3);
    s[at>>2]=(s[at>>2]&~(255u<<shift))|value<<shift;
}
/* Zero for the layout with the larger places. The byte behind all stickers has a bit for each zone with two. */
static inline int sticker_layout(const volatile uint32_t *s,int zone) {
    return zone>=ZONE_LEFT_PANEL && (sticker_get(s,STICKER_LAYOUT)>>(zone-ZONE_LEFT_PANEL)&1);
}
static inline void sticker_arrange(volatile uint32_t *s,int zone,int layout) {
    int at=zone-ZONE_LEFT_PANEL;
    if(at>=0) sticker_set(s,STICKER_LAYOUT,(sticker_get(s,STICKER_LAYOUT)&~(1u<<at))|(unsigned)layout<<at);
}

/* What a texel of each entry keeps of the picture, in sixteenths, and what it adds. Three colors share a word with room between them. */
typedef struct { uint32_t keep[STICKER_ENTRIES], add[STICKER_ENTRIES]; } StickerInks;
#define STICKER_SPREAD 0x07e0f81fu
static inline uint32_t sticker_spread(unsigned texel) { return (texel|texel<<16)&STICKER_SPREAD; }
/* color has red in the lowest byte and how much it covers in the highest. bright is as in skin_open(). */
static void sticker_open(StickerInks *inks,const uint32_t *color,unsigned bright) {
    for(int i=0;i<STICKER_ENTRIES;i++) {
        uint32_t word=color[i];
        unsigned cover=i?((word>>24)+8)>>4:0, own[3];
        for(int c=0;c<3;c++) {
            unsigned v=skin_byte(word,c)*bright>>7;
            own[c]=v>255?255:v;
        }
        inks->keep[i]=16-cover;
        inks->add[i]=sticker_spread(skin_pack(own[0],own[1],own[2]))*cover+0x01004008u; /* Half of a step for each color. */
    }
}
static inline uint32_t sticker_on(const StickerInks *inks,uint32_t texel,unsigned entry) {
    uint32_t v=(sticker_spread(texel)*inks->keep[entry]+inks->add[entry])>>4&STICKER_SPREAD;
    return (v|v>>16)&0xffff;
}
/* Some words of a row of a sticker onto the picture. */
static void sticker_put(const StickerInks *inks,const volatile uint32_t *in,volatile uint32_t *out,int words) {
    for(;words;words--) {
        uint32_t eight=*in++;
        if(!eight) { out+=4; continue; }
        for(int i=0;i<4;i++,out++,eight>>=8) {
            unsigned two=eight&255;
            uint32_t old;
            if(!two) continue;
            old=*out;
            *out=sticker_on(inks,old&0xffff,two&15)|sticker_on(inks,old>>16,two>>4)<<16;
        }
    }
}

/* A window keeps its texels, and some of them are holes. These have the color of the sticker as well, for its edge. */
static void pane_open(uint32_t *texel,const uint32_t *color) {
    uint32_t most=0;
    for(int i=0;i<STICKER_ENTRIES;i++) if(i && color[i]>>24>=most>>24) most=color[i];
    for(int i=0;i<STICKER_ENTRIES;i++) {
        uint32_t word=i && color[i]>>24>=128?color[i]:most;
        texel[i]=(i && color[i]>>24>=128?0x8000u:0)|(word>>3&31)<<10|(word>>11&31)<<5|(word>>19&31);
    }
}
static void pane_put(const uint32_t *texel,const volatile uint32_t *in,volatile uint32_t *out,int words) {
    for(;words;words--) {
        uint32_t eight=*in++;
        for(int i=0;i<4;i++,eight>>=8) *out++=texel[eight&15]|texel[eight>>4&15]<<16;
    }
}
