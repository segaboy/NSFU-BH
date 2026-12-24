/* SPDX-License-Identifier: Apache-2.0
 * The colors of the player's car: its paint, its windows and a neon light
 * below it. The disc of board v20 brings the ones of the PC game along, see
 * scripts/looks.py. The first four paints are part of every race program.
 * Nothing in here touches the board, so tests/looks.c runs it on a PC too.
 * That test includes optics.h before, like chase.h. */
#pragma once
#include <stdint.h>

#define HUB_LOOKS 0x1bd800u        /* Behind the career, see hub.h. */
#define LOOK_MAGIC 0x324c484eu     /* NHL2 */
enum { LOOK_PAINTS=160, LOOK_TINTS=31, LOOK_NEONS=31, LOOK_INKS=128, LOOK_BASIC=4 };
enum { LOOK_GLOSS, LOOK_METAL, LOOK_PEARL, LOOK_WINDOWS, LOOK_LIGHTS, LOOK_GROUPS };
/* A look is one word with three numbers that count from one. Zero is the
 * first kind of paint, clear windows and no light. */
enum { LOOK_PAINT, LOOK_TINT, LOOK_NEON, LOOK_FIELDS };

typedef struct {
    uint8_t facing[3], finish;     /* The color of a face that looks at you, */
    uint8_t turned[3], level;      /* and of one that looks up. */
    uint8_t shine[3], strength;    /* How the street lights show in it. 128 is the gloss paint. Vinyls on it are as bright as the last says. */
    uint8_t sheen[3], end;         /* The light from above, in the same way. */
} LookPaint;
typedef struct { uint8_t glass[3], level, depth, spare[3]; } LookTint; /* Depth is how much of the glass it covers. */
typedef struct { uint8_t light[3], level, other[3], spare; } LookNeon; /* The light swings between two colors. */
typedef struct { uint8_t color[3], level; } LookInk; /* For the vinyls of skin.h. */
typedef struct {
    uint32_t magic;
    uint8_t count[LOOK_GROUPS], inks, spare[2];
    LookPaint paint[LOOK_PAINTS];
    LookTint tint[LOOK_TINTS];
    LookNeon neon[LOOK_NEONS];
    LookInk ink[LOOK_INKS];
} LookTable;
_Static_assert(sizeof(LookTable)==12+16*LOOK_PAINTS+8*(LOOK_TINTS+LOOK_NEONS)+4*LOOK_INKS,"layout of the looks");
#ifndef LOOKS
#define LOOKS ((const LookTable *)HUB_LOOKS)
#endif
static unsigned look_worn;         /* The look on display. Board v19 has no table, and the look stays zero. */

static inline int look_shift(int field) { return field==LOOK_PAINT?0:field==LOOK_TINT?8:13; }
static inline unsigned look_mask(int field) { return field==LOOK_PAINT?255:31; }
static inline unsigned look_get(unsigned look,int field) { return look>>look_shift(field)&look_mask(field); }
static inline unsigned look_set(unsigned look,int field,unsigned number) {
    return (look&~(look_mask(field)<<look_shift(field)))|number<<look_shift(field);
}
static inline unsigned look_paints(const LookTable *t) {
    return (unsigned)t->count[LOOK_GLOSS]+t->count[LOOK_METAL]+t->count[LOOK_PEARL];
}
/* Without what this disc does not have. */
static inline unsigned look_check(const LookTable *t,unsigned look) {
    if(look_get(look,LOOK_PAINT)>look_paints(t)) look=look_set(look,LOOK_PAINT,0);
    if(look_get(look,LOOK_TINT)>t->count[LOOK_WINDOWS]) look=look_set(look,LOOK_TINT,0);
    if(look_get(look,LOOK_NEON)>t->count[LOOK_LIGHTS]) look=look_set(look,LOOK_NEON,0);
    return look&0x3ffff;
}

/* One slope of the table of light in optics.h: a color and a highlight for each of 32 directions, and all of
 * them again. The weights are the ones of polygons.looks(). In them 256 stands for one. */
static void look_row(unsigned *out,const short *weight,const uint8_t *facing,const uint8_t *turned,
                     const uint8_t *shine,const uint8_t *sheen,const uint8_t *cover) {
    int own[3], gleam[3], more[3];
    for(int c=0;c<3;c++) {
        own[c]=facing[c]*256+(turned[c]-facing[c])*weight[6];
        gleam[c]=shine[c]*weight[2];
        more[c]=weight[3+c]*sheen[c]*256+cover[c]*weight[6]*128+16384;
    }
    for(int i=0;i<32;i++,out+=2) {
        const uint8_t *light=look_light[i];
        int bright=weight[0]+((weight[1]*light[0]+128)>>8);
        unsigned base=255, add=0;
        for(int c=0;c<3;c++) {
            int b=(own[c]*bright+32768)>>16, a=(light[1+c]*gleam[c]+more[c])>>15;
            base=base<<8|(unsigned)(b>255?255:b);
            add=add<<8|(unsigned)(a>255?255:a);
        }
        out[0]=out[64]=base;
        out[1]=out[65]=add;
    }
}

enum { LOOK_ROWS=32 };             /* The slopes of the paint and the ones of the glass behind them. */
static unsigned look_mixed;        /* What the table shows once it is complete: a paint, a tint, and whether a picture has its color. */
static int look_next=LOOK_ROWS;    /* It is born with the first paint and clear windows. */
static unsigned look_changes;      /* Another number for every other state of the table. */
static inline int look_left(unsigned style,unsigned tint,int skin) {
    return look_next<LOOK_ROWS || (style|tint<<8|(unsigned)skin<<16)!=look_mixed;
}
/* Mix some more slopes of a look into the table. The paint counts from the first of the four. With skin, the paint
 * shows a picture that has the colors already. Then the table only has its finish, and the light on it. */
static void look_mix(const LookTable *t,unsigned style,unsigned tint,int skin,int rows) {
    static const uint8_t none[]={0,0,0}, even[]={128,128,128};
    unsigned wanted=style|tint<<8|(unsigned)skin<<16;
    if(wanted!=look_mixed) { look_mixed=wanted; look_next=0; }
    if(look_next>=LOOK_ROWS) return;
    ++look_changes;
    for(;rows && look_next<LOOK_ROWS;rows--,look_next++) {
        unsigned *out=finish_lut+(16+look_next)*128;
        const short *weight=look_level[look_next];
        if(look_next<16 && skin) {
            /* The second color of a pearl can only come on top. */
            const LookPaint *p=style<LOOK_BASIC?0:t->paint+style-LOOK_BASIC;
            const uint8_t grey[]={look_satin[look_next],look_satin[look_next],look_satin[look_next]};
            uint8_t more[3];
            for(int c=0;c<3;c++) more[c]=p && p->turned[c]>p->facing[c]?(uint8_t)((p->turned[c]-p->facing[c])*3>>2):0;
            look_row(out,weight,grey,grey,p?p->shine:even,p?p->sheen:even,more);
        } else if(look_next<16 && style<LOOK_BASIC) {
            look_row(out,weight,look_basic[style],look_basic[style],even,even,none);
        } else if(look_next<16) {
            const LookPaint *p=t->paint+style-LOOK_BASIC;
            look_row(out,weight,p->facing,p->turned,p->shine,p->sheen,none);
        } else {
            const uint8_t *cover=tint?t->tint[tint-1].glass:none;
            uint8_t left=(uint8_t)(255-(tint?t->tint[tint-1].depth>>1:0)), glass[]={left,left,left};
            look_row(out,weight,glass,glass,even,even,cover);
        }
    }
}

/* The neon light now, a thirtieth of a second later each time. It swings like |sin 4.7 t| in the original. */
static inline unsigned look_glow(const LookNeon *n,int *beat) {
    static const uint8_t swing[]={0,40,79,116,150,180,206,227,243,252,255};
    int at=swing[*beat>10?20-*beat:*beat];
    unsigned rgb=0;
    *beat=*beat>=19?0:*beat+1;
    for(int c=0;c<3;c++) rgb=rgb<<8|(unsigned)((n->light[c]*256+(n->other[c]-n->light[c])*at)>>8);
    return rgb;
}
