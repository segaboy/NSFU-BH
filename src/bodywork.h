/* SPDX-License-Identifier: Apache-2.0
 * Which parts the player's car wears: one number for each kind of block of
 * shape.h, zero for the stock one. Two words of the save page hold them.
 * Nothing in here touches the board, so tests/bodywork.c runs it on a PC too. */
#pragma once
#include <stdint.h>

enum { COAT_KINDS=11, COAT_OWNED=16 }; /* All kinds of blocks. Zero is the body itself, which nobody can exchange. */
typedef struct {
    uint32_t worn[2];
    uint32_t levels;               /* The level of each of them, in two bits. */
    uint32_t owned[COAT_OWNED];    /* A bit for each part in the list of the car. */
} CareerCoat;

/* Where the number of each kind lies. The body itself has none. */
static const struct { uint8_t word, shift, bits; } coat_field[COAT_KINDS]={
    {0,0,0},{0,0,6},{0,6,6},{0,12,6},{0,18,6},{0,24,6},{1,0,7},{1,7,6},{1,13,6},{1,19,8},{1,27,5}};
static inline unsigned coat_get(const volatile uint32_t *coat,int kind) {
    return coat[coat_field[kind].word]>>coat_field[kind].shift&((1u<<coat_field[kind].bits)-1);
}
static inline void coat_set(volatile uint32_t *coat,int kind,unsigned number) {
    unsigned shift=coat_field[kind].shift, mask=((1u<<coat_field[kind].bits)-1)<<shift;
    uint32_t old=coat[coat_field[kind].word];
    coat[coat_field[kind].word]=(old&~mask)|(number<<shift&mask);
}

/* In the career, a part belongs to the player from the day it was paid for. place is its row in the list. */
static inline int coat_owned(const volatile CareerCoat *l,unsigned place) { return l->owned[place>>5]>>(place&31)&1; }
static inline void coat_wear(volatile CareerCoat *l,int kind,unsigned number,unsigned place,int level) {
    if(level) l->owned[place>>5]|=1u<<(place&31);
    l->levels=(l->levels&~(3u<<2*kind))|(unsigned)level<<2*kind;
    coat_set(l->worn,kind,number);
}
static inline void coat_strip(volatile CareerCoat *l) {
    l->worn[0]=l->worn[1]=l->levels=0;
    for(int i=0;i<COAT_OWNED;i++) l->owned[i]=0;
}
/* No part fits another car. The next one gets the first part of the same level for each that the old one wore,
 * or of the best level below it. first says where each kind begins in the list of the new car. The levels
 * in that list are stride bytes apart. */
static inline void coat_move(volatile CareerCoat *l,const uint16_t *first,const uint8_t *level,int stride) {
    uint32_t old=l->levels;
    coat_strip(l);
    for(int kind=1;kind<COAT_KINDS;kind++) {
        unsigned best=0;
        for(unsigned at=first[kind]+1u;at<first[kind+1];at++) {
            int has=level[at*(unsigned)stride];
            if(has<=(int)(old>>2*kind&3) && has>(best?level[best*(unsigned)stride]:0)) best=at;
        }
        if(best) coat_wear(l,kind,best-first[kind],best,level[best*(unsigned)stride]);
    }
}
