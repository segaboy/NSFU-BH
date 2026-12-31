/* SPDX-License-Identifier: Apache-2.0
 * Which parts the player's car wears: one number for each kind of block of
 * shape.h, zero for the stock one. Two words of the save page hold them.
 * Nothing in here touches the board, so tests/bodywork.c runs it on a PC too. */
#pragma once
#include <stdint.h>

/* All kinds of blocks. Zero is the body itself. A wide one has the bumpers and the skirts in it. Every wide
 * body and some other parts are prizes, above the three levels that one can buy. */
enum { COAT_KINDS=11, COAT_OWNED=16, COAT_PRIZE=4, COAT_BODY=0 };
typedef struct {
    uint32_t worn[2];
    uint32_t levels;               /* The level of each of them, in two bits, and from bit 22 on a bit for each prize but a wide body. */
    uint32_t owned[COAT_OWNED];    /* A bit for each part in the list of the car. See coat_place(). */
} CareerCoat;

/* Where the number of each kind lies. The body came last. */
static const struct { uint8_t word, shift, bits; } coat_field[COAT_KINDS]={
    {0,30,2},{0,0,6},{0,6,6},{0,12,6},{0,18,6},{0,24,6},{1,0,7},{1,7,6},{1,13,6},{1,19,8},{1,27,5}};
static inline unsigned coat_get(const volatile uint32_t *coat,int kind) {
    return coat[coat_field[kind].word]>>coat_field[kind].shift&((1u<<coat_field[kind].bits)-1);
}
static inline void coat_set(volatile uint32_t *coat,int kind,unsigned number) {
    unsigned shift=coat_field[kind].shift, mask=((1u<<coat_field[kind].bits)-1)<<shift;
    uint32_t old=coat[coat_field[kind].word];
    coat[coat_field[kind].word]=(old&~mask)|(number<<shift&mask);
}

/* Whether this part lies under a wide body. */
static inline int coat_under(const volatile uint32_t *coat,int kind) { return kind>0 && kind<4 && coat_get(coat,COAT_BODY); }
static inline int coat_level(const volatile CareerCoat *l,int kind) {
    if(kind==COAT_BODY) return coat_get(l->worn,kind)?COAT_PRIZE:0;
    return l->levels>>(21+kind)&1?COAT_PRIZE:(int)(l->levels>>2*kind&3);
}

/* In the career, a part belongs to the player from the day it was paid for or won. This is its bit. Those that
 * one can buy count from the first row of the list, as if the prizes were not in it, and the prizes count from the
 * last bit down. So a save still fits after a list got more prizes. The levels are stride bytes apart. */
static inline unsigned coat_place(const uint16_t *first,const uint8_t *level,int stride,int kind,unsigned number) {
    unsigned row=first[kind]+number, prizes=0;
    for(unsigned i=0;i<row;i++,level+=stride) prizes+=*level==COAT_PRIZE;
    return *level==COAT_PRIZE?32*COAT_OWNED-1-prizes:row-prizes;
}
static inline int coat_owned(const volatile CareerCoat *l,unsigned place) { return l->owned[place>>5]>>(place&31)&1; }
static inline void coat_own(volatile CareerCoat *l,unsigned place) { l->owned[place>>5]|=1u<<(place&31); }
static inline void coat_wear(volatile CareerCoat *l,int kind,unsigned number,unsigned place,int level) {
    if(level) coat_own(l,place);
    if(kind!=COAT_BODY) l->levels=(l->levels&~(3u<<2*kind|1u<<(21+kind)))|(unsigned)(level&3)<<2*kind|(unsigned)(level==COAT_PRIZE)<<(21+kind);
    coat_set(l->worn,kind,number);
}
static inline void coat_strip(volatile CareerCoat *l) {
    l->worn[0]=l->worn[1]=l->levels=0;
    for(int i=0;i<COAT_OWNED;i++) l->owned[i]=0;
}
/* No part fits another car. The next one gets the first part of the same level for each that the old one wore,
 * or of the best level below it. gained has a bit for each kind whose prize the player has won. The first one of the
 * new car belongs to them then, also if they wear another part. first says where each kind begins in the list
 * of the new car. The levels in that list are stride bytes apart. */
static inline void coat_move(volatile CareerCoat *l,uint32_t gained,const uint16_t *first,const uint8_t *level,int stride) {
    int old[COAT_KINDS];
    for(int kind=0;kind<COAT_KINDS;kind++) old[kind]=coat_level(l,kind);
    coat_strip(l);
    for(int kind=0;kind<COAT_KINDS;kind++) {
        const int count=first[kind+1]-first[kind];
        const uint8_t *has=level+first[kind]*stride;
        int best=0, prize=0;
        for(int i=1;i<count;i++) {
            const int here=has[i*stride];
            if(here==COAT_PRIZE && !prize) prize=i;
            if(here<=old[kind] && here>has[best*stride]) best=i;
        }
        if(prize && gained>>kind&1) coat_own(l,coat_place(first,level,stride,kind,(unsigned)prize));
        if(best) coat_wear(l,kind,(unsigned)best,coat_place(first,level,stride,kind,(unsigned)best),has[best*stride]);
    }
}
