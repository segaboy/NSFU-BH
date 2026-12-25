/* SPDX-License-Identifier: Apache-2.0
 * v18. A 200-pixel strip of eight-sample lamps. The two palette pairs,
 * ANTIC / GTIA and the RDP / VI pair use the preceding chip's pixels.
 * The ARM60 sends the result to the PS1 as a single BGR555 transfer.
 */
#pragma once
#include <stdint.h>

static inline volatile uint32_t *lamp_port(unsigned slot) {
    return (volatile uint32_t *)(uintptr_t)(NSFU_RASTER_BASE + slot*256u);
}

static void lamp_load(volatile uint32_t *p,unsigned off,unsigned pattern,unsigned count) {
    p[10]=off;
    for(unsigned i=0;i<count;i++) p[11]=pattern;
}

// Return the eight palette indices for the second stage, low nibble first.
static uint32_t lamp_render(unsigned slot,unsigned live,unsigned previous,uint16_t *row) {
    volatile uint32_t *p=lamp_port(slot);
    // Stay above worker programs and outside each 6502 stack. The STIC
    // and 8244 use their smaller GRAM and extended RAM respectively.
    unsigned src=slot==8?0x100:slot==16?120:0x400;
    unsigned mask=live?0x7e:0x3c;
    unsigned planes=mask*0x01010101u;
    unsigned pairs=live?0xfc3f:0xf00f;
    unsigned stamp=live?0xf0ffff0f:0x00ffff00;
    p[0]=src;
    switch(slot) {
    case 0: case 9: // Uncoded cel row, and Jaguar LFU source copy
        p[10]=src;
        p[11]=live?0x0f000000:0;
        p[11]=0x0f000f00;
        p[11]=0x0f000f00;
        p[11]=live?0x00000f00:0;
        p[1]=0x480;
        p[2]=slot==0?2:12;
        break;
    case 1: case 3: // ANTIC mode E, MARIA 160A
        lamp_load(p,src,pairs,1);
        break;
    case 2: // GTIA hue and luminance for the ANTIC line
        lamp_load(p,src+8,live?0xce9a3600:0x66442200,1);
        p[0]=src+8; p[1]=previous;
        break;
    case 4:
        lamp_load(p,src,planes,1);
        lamp_load(p,src+8,0xf0,1);
        break;
    case 5: case 6: case 7: case 21: case 24:
        lamp_load(p,src,planes,1);
        break;
    case 8:
        lamp_load(p,src,mask,1);
        p[1]=7;
        break;
    case 10: case 20: // Suzy and the Mega-CD stamp unit
        lamp_load(p,src,stamp,1);
        p[1]=0x480;
        if(slot==20) p[4]=0x800;
        else p[2]=2; // include transparent pen when replacing the old lamp
        break;
    case 11: // N64 fill shared with the adjacent VI lamp
        p[1]=live?0xffffffffu:0x84218421u;
        break;
    case 12: break;
    case 13: // FIX cells store their right half first
        lamp_load(p,src,0xff,1); lamp_load(p,src+8,live?0x0f:0,1);
        lamp_load(p,src+16,live?0xf0:0,1); lamp_load(p,src+24,0xff,1);
        break;
    case 14:
        lamp_load(p,src,mask,1); lamp_load(p,src+8,mask,1);
        break;
    case 15: lamp_load(p,src,live?0x3ffc:0x0ff0,1); break;
    case 16:
        lamp_load(p,src,mask,1); p[1]=0x38;
        break;
    case 17: case 23: // Palette entry 15, backdrop zero
        lamp_load(p,src+0x40,0,1);
        lamp_load(p,src+0x40+28,slot==17?0x01ff0000:0x7fff0000,1);
        p[0]=previous; p[1]=src+0x40;
        if(slot==23) { p[3]=live?0x001f:0; p[4]=3; }
        break;
    case 18: case 22: // VDC and SNES background plane pairs
        lamp_load(p,src,planes,1); lamp_load(p,src+16,planes,1);
        break;
    case 19: // SCU stages a lamp row in the unused VDP1 command/texture gap
        p[10]=src;
        for(unsigned i=0;i<8;i++) p[11]=(mask>>i)&1?0x0f000000:0;
        p[1]=0xc00;
        break;
    }
    p[8]=1;
    uint32_t packed=0;
    const unsigned r=live?(slot<17?5:31):3;
    const unsigned g=live?(slot<17?26:slot<21?21:6):6;
    const unsigned b=live?(slot<17?31:slot<21?3:7):9;
    for(unsigned j=0;j<8;j++) {
        unsigned v=p[16+j];
        packed|=(v&15u)<<(4*j);
        // Preserve the narrow gaps between the lenses. Palette and
        // blitter results gate emission independently at each column.
        unsigned rim=live?1:2;
        row[j]=(v && j>=rim && j<8-rim)?(uint16_t)(r|(g<<5)|(b<<10)):0x1041;
    }
    return packed;
}

// A row across the lamps, and their dark rim above and below. The PS1 takes two samples in a word.
static union { uint16_t sample[200]; uint32_t pair[100]; } lamp_row;
static uint32_t lamp_rim[100];

// The chips draw when a lamp goes on or off, while the ST018 still draws the street.
static void shift_lights_ready(void) {
    static int last=-1;
    int n=JOB->phase==1?bound((180-JOB->countdown)*25/180,0,25)
                       :bound((JOB->rpm*25+30)/60,0,25);
    if(n==last) return;
    last=n;
    uint32_t packed=0;
    for(unsigned pos=0;pos<25;pos++) {
        // HuC6270 precedes the HuC6260 palette in the sample path.
        unsigned slot=pos==17?18:pos==18?17:pos;
        packed=lamp_render(slot,pos<(unsigned)n,packed,lamp_row.sample+pos*8);
    }
    for(unsigned j=0;j<100;j++) lamp_rim[j]=((lamp_row.pair[j]&0x7bde7bde)>>1)|0x04010401;
}

static void shift_lights(void) {
    GP0=0xa0000000; GP0=rawxy(220,462); GP0=rawxy(200,5);
    for(unsigned y=0;y<5;y++) {
        const uint32_t *p=y&3?lamp_row.pair:lamp_rim;
        for(const uint32_t *end=p+100;p<end;p+=4) {
            uint32_t a=p[0],b=p[1],c=p[2],d=p[3];
            GP0=a; GP0=b; GP0=c; GP0=d;
        }
    }
}
