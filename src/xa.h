/* SPDX-License-Identifier: Apache-2.0
 * The songs from the disc. The format is EA's ADPCM, as in the music of the
 * PC game, and this is an adaptation of Michael Malura's re-nfsu ea_xa.cpp
 * without floating point. See NOTICE. scripts/songbank.py packs the songs
 * and has the same numbers. */
#pragma once
#include <stdint.h>

enum { XA_SECTOR=2048, XA_HEAD=8, XA_PAIRS=68, XA_FRAME=28, XA_BYTES=15 }; /* A pair is a frame for the left side and one for the right. */

/* One frame: 28 samples. Each of them follows from the two before it, which past has in sixteenths, the last one first. */
static inline void xa_frame(const uint8_t *from,int past[2],int16_t *to) {
    static const short one[4]={0,240,460,392}, two[4]={0,0,-208,-220};
    unsigned head=*from++, wide=4+(head&15);
    int a=one[head>>4&3], b=two[head>>4&3], last=past[0], before=past[1];
    for(int i=0;i<XA_FRAME/2;i++) {
        unsigned pair=*from++, code=pair<<24&0xf0000000u;
        for(int k=0;k<2;k++) {
            int now=(last*a+before*b+((int)code>>wide)+128)>>8, out=(now+8)>>4;
            if((unsigned)(out+32768)>>16) out=out<0?-32768:32767;
            before=last;
            last=now;
            *to++=(int16_t)out;
            code=pair<<28;
        }
    }
    past[0]=last;
    past[1]=before;
}
/* What a sector says about the samples before its first ones. */
static inline void xa_open(const uint8_t *sector,int past[2][2]) {
    const int16_t *head=(const int16_t *)(const void *)sector;
    for(int i=0;i<4;i++) past[i>>1][i&1]=head[i]*16;
}
