/* SPDX-License-Identifier: Apache-2.0
 * ARM60 rear-view strip for the 32X. Direct-color pairs keep the bus cost
 * bounded. Only the inactive page is written before the VDP swap. */
#pragma once
#include "rear_art.h"

static void rear_lamp(volatile uint16_t *image, int x, int y, int side) {
    int h=bound((y-10)*2,3,10);
    if(x<9 || x>118) return;
    int lamp=x-side*2;
    for(int k=y-h;k<y;k++) image[k*320+x]=DIRECT(0x656570U);
    volatile uint16_t *light=image+(y-h)*320+lamp;
    unsigned glow=side<0?DIRECT(0xd49a50U):DIRECT(0x8ac1efU);
    unsigned fade=side<0?DIRECT(0x695346U):DIRECT(0x485879U);
    light[-2]=light[2]=light[-320]=light[320]=fade;
    light[-1]=light[1]=glow;
    light[0]=DIRECT(0xfffffeU);
    // Wet shoulder under the light, broken up by the road surface.
    int streak=x-side*4;
    for(int k=y;k<y+h && k<26;k+=2) {
        image[k*320+streak]=k==y?glow:fade;
        image[k*320+streak+1]=fade;
        streak+=side;
    }
}

static void rear_frame(volatile uint16_t *image) {
    static const unsigned char inset[28]={
        12,9,8,7,7,7,7,7,8,8,8,8,9,9,9,9,10,10,10,10,11,11,11,12,12,13,14,17
    };
    for(int y=0;y<28;y++) {
        volatile uint16_t *row=image+320*y;
        int edge=inset[y];
        mirror_span(row,0,edge,0);
        mirror_span(row,128-edge,128,0);
        if(y==0 || y==27) {
            mirror_span(row,edge,128-edge,y?DIRECT(0x080d14U):DIRECT(0x596878U));
        } else {
            row[edge]=row[127-edge]=y<12?DIRECT(0x465466U):DIRECT(0x293644U);
            row[edge+1]=row[126-edge]=DIRECT(0x080d14U);
        }
    }
}

static void rear_view(void) {
    if(JOB->phase!=2 || JOB->wrong || driver.missed || JOB->elapsed<=45) {
        VDP_WORD(0)=0;
        return;
    }
    int next=(VDP_WORD(10)&1)^1;
    volatile uint16_t *fb=(volatile uint16_t *)(next?SEGA32X_FB1_BASE:SEGA32X_FB0_BASE);
    volatile uint16_t *image=fb+256;
    int segment=JOB->segment, id=segment;
    int rel=JOB->lateral, scroll=JOB->distance>>8;
    int offset[16],direction=0,x=0;
    for(int i=0;i<16;i++) {
        offset[i]=x;
        if(--id<0) id=COURSE_COUNT-1;
        direction=bound(direction+bound(course[id].bend,-220,220),-960,960);
        x+=direction*2;
    }
    int pan=bound(16+(direction>>7)-(JOB->steer>>10)-(rel>>10),0,32);
    for(int y=0;y<28;y++) fb[y]=256+320*y;
    for(int y=1;y<12;y++) {
        volatile uint32_t *row=(volatile uint32_t *)(image+320*y);
        const uint32_t *src=rear_city[y]+pan;
        for(int i=4;i<60;i++) row[i]=src[i];
    }
    static const unsigned char depth[14]={115,64,43,32,26,21,18,16,14,13,12,11,10,9};
    for(int y=12;y<26;y++) {
        volatile uint16_t *row=image+320*y;
        int m=depth[y-12], index=m>>3, j=segment-index;
        if(j<0) j+=COURSE_COUNT;
        int scale=(inverse[m]*64)>>8;
        int center=bound(64+(((offset[index]-rel)*scale)>>16),-64,192);
        int width=bound((course[j].width*scale*41)>>20,2,121);
        int a=center-width,b=center+width;
        // The shoulder fades into the skyline. Scroll the strip at the
        // projected distance, preserving a different rate for each scanline.
        const uint32_t *src=rear_pavement[(scroll-m)&31];
        int begin=bound(a>>1,4,60),end=bound((b+1)>>1,4,60);
        for(int i=begin;i<end;i++) ((volatile uint32_t *)row)[i]=src[i];
        mirror_span(row,8,a,DIRECT(0x141c24U));
        mirror_span(row,b,120,DIRECT(0x141c24U));
        mirror_span(row,a-2,a,DIRECT(0x727274U));
        mirror_span(row,b,b+2,DIRECT(0x677181U));
#ifndef NSFU_DRIFT_COURSE
        mirror_span(row,center,center+1,DIRECT(0xd1b878U));
        if(y>19) mirror_span(row,center-2,center-1,DIRECT(0xb9a877U));
        if((scroll-m)&4) {
            mirror_span(row,center-(width>>1),center-(width>>1)+1,DIRECT(0xa2a5a4U));
            mirror_span(row,center+(width>>1),center+(width>>1)+1,DIRECT(0xa2a5a4U));
        }
#endif
        if(y>=13 && y<=18 && ((scroll-m)&31)<depth[y-13]-m) {
            rear_lamp(image,a-1,y,-1);
            rear_lamp(image,b+1,y,1);
        }
    }
    mirror_span(image+26*320,8,120,DIRECT(0x101419U));
#ifdef NSFU_PACK
    rear_field(fb,offset);
#else
    int gap=JOB->distance-JOB->traffic;
    rear_vehicle(fb,gap,offset[bound(gap>>11,0,15)],-900+75*JOB->avoidance,DIRECT(0x566575U));
    gap=JOB->distance-JOB->opponent;
    rear_vehicle(fb,gap,offset[bound(gap>>11,0,15)],JOB->rival_lane,DIRECT(0xc0652aU));
#endif
    rear_frame(image);
    VDP_WORD(0x12)=192; VDP_WORD(0x14)=48;
    VDP_WORD(0)=2;
    FENCE();
    VDP_WORD(10)=next;
}
