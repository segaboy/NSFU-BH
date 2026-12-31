/* SPDX-License-Identifier: Apache-2.0
 * The colors of the player's car: its paint, its windows, a neon light below
 * it, and the accents, which are the colors of single parts. The disc of
 * hub.py brings the ones of the PC game along, see scripts/looks.py. The
 * first four paints are part of every race program.
 * Nothing in here touches the board, so tests/looks.c runs it on a PC too.
 * That test includes optics.h before, like chase.h. */
#pragma once
#include <stdint.h>

#define HUB_LOOKS 0x1bd800u        /* Behind the career, see hub.h. */
#define LOOK_MAGIC 0x334c484eu     /* NHL3 */
enum { LOOK_PAINTS=128, LOOK_TINTS=31, LOOK_NEONS=31, LOOK_INKS=128, LOOK_ACCENTS=64, LOOK_BASIC=4 };
enum { LOOK_GLOSS, LOOK_METAL, LOOK_PEARL, LOOK_WINDOWS, LOOK_LIGHTS, LOOK_GROUPS };
/* A look is one word with three numbers that count from one. Zero is the
 * first kind of paint, clear windows and no light. */
enum { LOOK_PAINT, LOOK_TINT, LOOK_NEON, LOOK_FIELDS };
/* The accents are another word, with a byte for each of these parts. Zero leaves a spoiler in the paint of the car,
 * rims and exhausts as they come, and brakes in iron. A spoiler takes the paints, the others have colors of their own. */
enum { ACCENT_SPOILER, ACCENT_RIMS, ACCENT_PIPES, ACCENT_BRAKES, ACCENTS };

typedef struct {
    uint8_t facing[3], finish;     /* The color of a face that looks at you, */
    uint8_t turned[3], level;      /* and of one that looks up. */
    uint8_t shine[3], strength;    /* How the street lights show in it. 128 is the gloss paint. Vinyls on it are as bright as the last says. */
    uint8_t sheen[3], end;         /* The light from above, in the same way. */
} LookPaint;
typedef struct { uint8_t glass[3], level, depth, spare[3]; } LookTint; /* Depth is how much of the glass it covers. */
typedef struct { uint8_t light[3], level, other[3], spare; } LookNeon; /* The light swings between two colors. */
typedef struct { uint8_t color[3], level; } LookInk;
typedef struct {
    uint32_t magic;
    uint8_t count[LOOK_GROUPS], inks, accents[ACCENTS-1], spare[3];
    LookPaint paint[LOOK_PAINTS];
    LookTint tint[LOOK_TINTS];
    LookNeon neon[LOOK_NEONS];
    LookInk ink[LOOK_INKS];        /* For the vinyls of skin.h. */
    LookInk accent[ACCENTS-1][LOOK_ACCENTS]; /* For the parts behind the spoiler. */
} LookTable;
_Static_assert(sizeof(LookTable)==16+16*LOOK_PAINTS+8*(LOOK_TINTS+LOOK_NEONS)+4*(LOOK_INKS+(ACCENTS-1)*LOOK_ACCENTS),"layout of the looks");
#ifndef LOOKS
#define LOOKS ((const LookTable *)HUB_LOOKS)
#endif
static unsigned look_worn, accent_worn; /* The look on display, and its accents. Board v19 has no table, and they stay zero. */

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
static inline unsigned accent_get(unsigned word,int part) { return word>>8*part&255; }
static inline unsigned accent_set(unsigned word,int part,unsigned number) { return (word&~(255u<<8*part))|number<<8*part; }
static inline unsigned accent_count(const LookTable *t,int part) { return part==ACCENT_SPOILER?look_paints(t):t->accents[part-1]; }
static inline unsigned accent_check(const LookTable *t,unsigned word) {
    for(int part=0;part<ACCENTS;part++) if(accent_get(word,part)>accent_count(t,part)) word=accent_set(word,part,0);
    return word;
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
        if((add>>8&255)<4) add=(add&~0xff00u)|0x400u; /* The board shows the street where a pixel of a car is black. */
        out[0]=out[64]=base;
        out[1]=out[65]=add;
    }
}

/* The parts of the table that can change, and the numbers of what they show. The paint of the car, the tint of its windows,
 * the paint of its spoiler and the color of its exhausts. */
enum { LIGHT_PAINT, LIGHT_GLASS, LIGHT_SPOILER, LIGHT_PIPES, LIGHTS, LIGHT_SLOPES=16, LIGHT_ROWS=LIGHTS*LIGHT_SLOPES };
enum { LIGHT_PICTURE=256 };        /* Beside the paint: it is on a picture that has the colors already. */
static unsigned light_mixed[LIGHTS]; /* What the table shows once it is complete. */
/* The next slope of each part. The table is born with the first paint, clear windows and bare metal. */
static int light_next[LIGHTS]={LIGHT_SLOPES,LIGHT_SLOPES,LIGHT_SLOPES,LIGHT_SLOPES};
static unsigned light_changes;     /* Another number for every other state of the table. */
static inline int light_left(const unsigned *want) {
    for(int i=0;i<LIGHTS;i++) if(light_next[i]<LIGHT_SLOPES || light_mixed[i]!=want[i]) return 1;
    return 0;
}
/* A slope of one of these parts, and where it belongs. */
static unsigned *light_place(int part,int slope) {
    static const uint8_t first[LIGHTS]={16,32,96,112}; /* As in polygons.MATERIALS. */
    return finish_lut+(first[part]+slope)*128;
}
static void light_row(const LookTable *t,unsigned *out,int part,unsigned number,int slope) {
    static const uint8_t none[]={0,0,0}, even[]={128,128,128};
    static const uint8_t level[LIGHTS]={0,16,0,32}; /* A spoiler has the weights of the paint. */
    const unsigned style=number&255;
    const short *weight=look_level[level[part]+slope];
    if(part==LIGHT_GLASS) {
        const LookTint *tint=number?t->tint+number-1:0;
        const uint8_t left=(uint8_t)(255-(tint?tint->depth>>1:0)), glass[]={left,left,left};
        look_row(out,weight,glass,glass,even,even,tint?tint->glass:none);
    } else if(part==LIGHT_PIPES) {
        /* Painted metal shines in its color, and in the dark ones there is still a gleam. */
        static const uint8_t bare[]={255,255,255};
        const uint8_t *c=number?t->accent[ACCENT_PIPES-1][number-1].color:bare;
        const uint8_t shine[]={(uint8_t)(32+(c[0]*3+7)/8),(uint8_t)(32+(c[1]*3+7)/8),(uint8_t)(32+(c[2]*3+7)/8)};
        look_row(out,weight,c,c,shine,even,none);
    } else if(number&LIGHT_PICTURE) {
        /* The second color of a pearl can only come on top. */
        const LookPaint *p=style<LOOK_BASIC?0:t->paint+style-LOOK_BASIC;
        const uint8_t grey[]={look_satin[slope],look_satin[slope],look_satin[slope]};
        uint8_t more[3];
        for(int c=0;c<3;c++) more[c]=p && p->turned[c]>p->facing[c]?(uint8_t)((p->turned[c]-p->facing[c])*3>>2):0;
        look_row(out,weight,grey,grey,p?p->shine:even,p?p->sheen:even,more);
    } else if(style<LOOK_BASIC) {
        look_row(out,weight,look_basic[style],look_basic[style],even,even,none);
    } else {
        const LookPaint *p=t->paint+style-LOOK_BASIC;
        look_row(out,weight,p->facing,p->turned,p->shine,p->sheen,none);
    }
}
/* Mix some more slopes of what the table should show. The paints count from the first of the four. */
static void light_mix(const LookTable *t,const unsigned *want,int rows) {
    for(int i=0;i<LIGHTS && rows;i++) {
        if(want[i]!=light_mixed[i]) { light_mixed[i]=want[i]; light_next[i]=0; }
        if(light_next[i]<LIGHT_SLOPES) ++light_changes;
        for(;rows && light_next[i]<LIGHT_SLOPES;rows--,light_next[i]++) light_row(t,light_place(i,light_next[i]),i,want[i],light_next[i]);
    }
}
/* When a picture comes or goes, the paint below it has to change in the same frame. That would take 5 ms, so the menu
 * works it out before, one slope at a time. */
static struct { unsigned number, table[LIGHT_SLOPES*128]; int next; } light_ahead;
/* One more slope. Zero when this paint is ready. */
static inline int light_prepare(const LookTable *t,unsigned number) {
    if(light_ahead.number!=number) light_ahead.next=0;
    if(light_ahead.next==LIGHT_SLOPES) return 0;
    light_ahead.number=number;
    light_row(t,light_ahead.table+light_ahead.next*128,LIGHT_PAINT,number,light_ahead.next);
    ++light_ahead.next;
    return 1;
}
/* Show it. Zero if it is not ready, or not another one. */
static int light_take(unsigned number) {
    const unsigned *from=light_ahead.table;
    unsigned *to=light_place(LIGHT_PAINT,0);
    if(light_ahead.next<LIGHT_SLOPES || light_ahead.number!=number || light_mixed[LIGHT_PAINT]==number) return 0;
    for(int i=0;i<LIGHT_SLOPES*32;i++,to+=4,from+=4) { to[0]=from[0]; to[1]=from[1]; to[2]=from[2]; to[3]=from[3]; }
    light_mixed[LIGHT_PAINT]=number;
    light_next[LIGHT_PAINT]=LIGHT_SLOPES;
    ++light_changes;
    return 1;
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
