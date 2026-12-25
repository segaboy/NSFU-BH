/* SPDX-License-Identifier: Apache-2.0
 * ARM60 rear camera. The 32X reads its own line table and direct-color
 * buffer on publication. The two banks alternate only on active views. */
#pragma once
#define VDP_WORD(a) (*(volatile uint16_t *)(SEGA32X_VDP_BASE+(a)))
#define DIRECT(c) (0x8000u|(((c)>>19)&31)|(((c)>>6)&992)|(((c)<<7)&31744))

/* No mirror before the start signal is gone, below a warning, against the wish of the player, or while they look back. */
static int mirror_rests(void) {
    return JOB->phase!=2 || JOB->wrong || driver.missed || JOB->elapsed<=45 || option(OPTION_NO_MIRROR) || display_off || looks_back;
}
static void mirror_span(volatile uint16_t *line, int x, int end, unsigned c) {
    if(x<0) x=0;
    if(end>128) end=128;
    if(x>=end) return;
    if(x&1) line[x++]=(uint16_t)c;
    unsigned pair=c|(c<<16);
    for(;x+1<end;x+=2) *(volatile uint32_t *)(line+x)=pair;
    if(x<end) line[x]=(uint16_t)c;
}
static void rear_vehicle(volatile uint16_t *fb, int gap, int off, int lane, unsigned color) {
    if(gap<256 || gap>120*256) return;
    int m=bound((gap>>8)+3,4,123);
    int s=bound((inverse[m]*64)>>16,1,10);
    int cx=64+(((off+lane-JOB->lateral)*s)>>8);
    if(cx<-s || cx>=128+s) return;
    int base=bound(10+((inverse[m]*100)>>16),12,25);
#ifdef NSFU_PACK
    // At close range the mirror has just enough pixels for a roof,
    // windscreen, bonnet, bumper, intake and a pair of low beams.
    unsigned trim=0x8000u|((color&0x7bdeu)>>1);
    int hood=(s+1)>>1, lamp=1+(s>>2);
    for(int i=0;i<=s+1;i++) {
        volatile uint16_t *line=fb+256+(base-i)*320;
        int w=s-(i>hood?(i-hood+1)>>1:0);
        if(w<1) w=1;
        mirror_span(line,cx-w-1,cx+w+2,DIRECT(0x0c101bU));
        if(!i) continue;
        unsigned tint=i==1 && s>=3?trim:i>hood && i<=s?DIRECT(0x283748U):color;
        mirror_span(line,cx-w,cx+w+1,tint);
        if(i==lamp) {
            mirror_span(line,cx-w,cx-w+1+(w>>1),DIRECT(0xfffaf1U));
            mirror_span(line,cx+w-(w>>1),cx+w+1,DIRECT(0xfffaf1U));
        }
        if(i<=lamp && s>=3) mirror_span(line,cx-(s>>2),cx+(s>>2)+1,DIRECT(0x141924U));
        if(i>hood && i<=s)
            mirror_span(line,cx-w+1,cx-w+1+(w>>1),DIRECT(0x526d8aU));
    }
#else
    for(int i=0;i<=s+1 && i<base-1;i++) {
        volatile uint16_t *line=fb+256+(base-i)*320;
        int w=i*4>3*s?(s*3+1)>>2:s;
        mirror_span(line,cx-w-1,cx+w+2,DIRECT(0x11182aU));
        if(i) mirror_span(line,cx-w,cx+w+1,i*4>3*s?DIRECT(0x457592U):color);
        if(i==1+(s>>2)) {
            mirror_span(line,cx-w,cx-w+1+(w>>1),DIRECT(0xfffaf1U));
            mirror_span(line,cx+w-(w>>1),cx+w+1,DIRECT(0xfffaf1U));
        }
    }
#endif
}
#ifdef NSFU_PACK
// The 32X has no depth buffer. Submit the most distant silhouette first
// and let a nearer car mask it, regardless of race rank or array order.
static void rear_field(volatile uint16_t *fb,const int *offset) {
    static const unsigned paint[6]={0x69aaf9U,0x91dc39U,0xff7d26U,0x858897U,0x9b4361U,0x43a59eU};
    int distance=JOB->distance;
    int sorted[6],gaps[6],n=0;
    for(int id=0;id<6;id++) {
#ifdef NSFU_AUX19
        if(JOB->scene[id].speed<0) continue;
#endif
        int g=physical_gap(distance,JOB->scene[id].distance);
        if(g<256 || g>120*256) continue;
        int i=n++;
        while(i && g>gaps[i-1]) {
            sorted[i]=sorted[i-1];
            gaps[i]=gaps[i-1];
            --i;
        }
        sorted[i]=id;
        gaps[i]=g;
    }
    for(int i=0;i<n;i++) {
        int id=sorted[i],g=gaps[i],j=g>>11;
        int x=offset[j];
        if(j<15) x+=((offset[j+1]-x)*(g&2047))>>11;
        unsigned mark=rider_mark(id,paint[id]);
        rear_vehicle(fb,g,x,JOB->scene[id].lateral,DIRECT(mark));
    }
}
#endif
#ifdef NSFU_CITY
#include "rear.h"
#else
static void rear_view(void) {
    if(mirror_rests()) {
        VDP_WORD(0)=0;
        return;
    }
    int next=(VDP_WORD(10)&1)^1;
    volatile uint16_t *fb=(volatile uint16_t *)(next?SEGA32X_FB1_BASE:SEGA32X_FB0_BASE);
    int id=JOB->segment;
    // Follow the road backward. Offsets are Q8 metres in the player's tangent frame.
    int offset[16], direction=0, x=0;
    for(int i=0;i<16;i++) {
        offset[i]=x;
        if(--id<0) id=COURSE_COUNT-1;
        direction=bound(direction+bound(course[id].bend,-220,220),-960,960);
        x+=direction*2;
    }
    int rel=JOB->lateral;
    int scroll=JOB->distance>>8;
    static const unsigned char depth[16]={115,64,43,32,26,21,18,16,14,13,12,11,10,9,8,7};
    for(int y=0;y<28;y++) {
        int pos=256+320*y;
        fb[y]=pos;
        volatile uint16_t *row=fb+pos;
        int cut=y<4?4-y:(y>23?y-23:0);
        if(y==0 || y==27) {
            mirror_span(row,cut,128-cut,y?DIRECT(0x101527U):DIRECT(0x8ab0c0U));
        } else {
            mirror_span(row,cut,128-cut,y<10?DIRECT(0x162145U):DIRECT(0x101425U));
            if(y<10) {
                for(unsigned j=0;j<16;j++) {
                    unsigned k=(j*1397+JOB->segment*7u);
                    if(y<3+(int)((k>>3)&3)) continue;
                    int a=(int)(j*8);
                    mirror_span(row,a,a+6,DIRECT(0x2c3354U));
                    if((y&1) && (k&3)) mirror_span(row,a+2,a+4,(k&1)?DIRECT(0x54b7d6U):DIRECT(0xff9778U));
                }
            } else if(y<26) {
                int m=depth[y-10], index=m>>3;
                int j=JOB->segment-index;
                if(j<0) j+=COURSE_COUNT;
                int scale=((inverse[m]*64)>>8);
                int center=bound(64+(((offset[index]-rel)*scale)>>16),-64,192);
                int width=bound((course[j].width*scale*41)>>20,2,121);
                int a=center-width,b=center+width;
                mirror_span(row,a,b,DIRECT(0x353956U));
                mirror_span(row,a-2,a,DIRECT(0xff6389U));
                mirror_span(row,b,b+2,DIRECT(0x4beafaU));
                if((scroll-m)&4) {
                    mirror_span(row,center,center+1,DIRECT(0xffdb81U));
                    mirror_span(row,center-(width>>1),center-(width>>1)+1,DIRECT(0x83a0b2U));
                    mirror_span(row,center+(width>>1),center+(width>>1)+1,DIRECT(0x83a0b2U));
                }
            }
            row[cut]=row[127-cut]=DIRECT(0x8399b7U);
            row[cut+1]=row[126-cut]=DIRECT(0x090f1fU);
        }
        for(int i=0;i<cut;i++) row[i]=row[127-i]=0;
    }
#ifdef NSFU_PACK
    rear_field(fb,offset);
#else
    int g=JOB->distance-JOB->traffic;
    rear_vehicle(fb,g,offset[bound(g>>11,0,15)],-900+75*JOB->avoidance,DIRECT(0x68acc2U));
    g=JOB->distance-JOB->opponent;
    rear_vehicle(fb,g,offset[bound(g>>11,0,15)],JOB->rival_lane,DIRECT(0xff802dU));
#endif
    VDP_WORD(0x12)=192; VDP_WORD(0x14)=68;
    VDP_WORD(0)=2;
    FENCE();
    VDP_WORD(10)=next;
}
#endif
