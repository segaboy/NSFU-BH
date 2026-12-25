/* SPDX-License-Identifier: Apache-2.0
 * Pedal lamps on the two ends of the shift strip. Each ARM longword
 * reaches the VDP as two 16-bit transfers, high word first.
 */
#pragma once
#include <stdint.h>

#define PEDAL_DATA PORT(0x18040000u)
#define PEDAL_CTRL PORT(0x18040004u)
#define PEDAL_TIA ((volatile uint8_t *)0x18040100u)
#define PEDAL_RIOT ((volatile uint8_t *)0x18040200u)
#define PEDAL_SARA ((volatile uint8_t *)0x18040300u)

static void planes19_init(void) {
    PEDAL_RIOT[1]=0; // SWACNT, all joystick pins are inputs.
    PEDAL_SARA[0]=0;
    PEDAL_SARA[1]=0;
    PEDAL_CTRL=0x82308f02; // Plane A at 0xc000, increment two bytes.
    PEDAL_CTRL=0x40200000; // Tile 1 at 0x0020, first five rows.
    PEDAL_DATA=0x00001111;
    PEDAL_DATA=0x00002222;
    PEDAL_DATA=0x00002222;
    PEDAL_DATA=0x00002222;
    PEDAL_DATA=0x00001111;
    PEDAL_CTRL=0x40000003;
    PEDAL_DATA=0x00010001;
    PEDAL_DATA=0x00010001;

    // v19 inset descriptors in VRAM at 0xffe0. Both sources begin at
    // (0,0). Leave a two-pixel gap to the 200x5 central strip.
    PEDAL_CTRL=0x7fe00003;
    PEDAL_DATA=0;
    PEDAL_DATA=0;
    PEDAL_DATA=(186u<<16)|462;
    PEDAL_DATA=(32u<<16)|5;
    PEDAL_DATA=0;
    PEDAL_DATA=(422u<<16)|462;
    PEDAL_DATA=(32u<<16)|5;
    PEDAL_CTRL=0x87008140; // Backdrop entry 0, enable display.

    PEDAL_TIA[0x01]=0; // VBLANK off
    PEDAL_TIA[0x09]=0; // COLUBK
    PEDAL_TIA[0x0d]=0x50; // PF0, PF1. Four repeating four-pixel lenses.
    PEDAL_TIA[0x0e]=0xa0;
}

// SARA retains each lamp's intensity across publications. A release falls
// through two intermediate levels before returning to the unlit color. A
// trigger that is pulled only half way lights its lamp at these levels too.
static unsigned planes19_level(unsigned index,unsigned held,int pedal) {
    unsigned old=PEDAL_SARA[index];
    unsigned level=held ? 1+(unsigned)(drive_part(&driver,pedal,1)>>7) : old && old<=3 ? old-1 : 0;
    PEDAL_SARA[index]=(uint8_t)level;
    return level;
}

static void planes19_draw(void) {
    static const uint16_t brake_rim[4]={0x0200,0x0204,0x0206,0x0428};
    static const uint16_t brake_core[4]={0x0422,0x0226,0x042a,0x064e};
    static const uint8_t throttle_rim[4]={0x80,0x92,0x94,0x96};
    static const uint8_t throttle_core[4]={0x82,0x96,0x98,0x9a};
    static int shown;
    if(!JOB->frame) planes19_init();
    if(shown!=(JOB->phase && !display_off)) {
        // The board shows both insets while their mark is in place.
        shown=!shown;
        PEDAL_CTRL=0x7fe00003;
        PEDAL_DATA=shown?0x494e5301:0;
    }
    if(!shown) return;
    unsigned pins=PEDAL_RIOT[0]; // SWCHA, active-low up and down.
    // The switches know the usual keys only.
    unsigned pressed=JOB->phase!=1 && JOB->phase!=2 ? 0 : keys_changed ? (unsigned)(JOB->keys&3)<<4 : ~pins;
    unsigned brake=planes19_level(0,pressed&0x20,DRIVE_STOP);
    unsigned gas=planes19_level(1,pressed&0x10,DRIVE_GAS);

    PEDAL_CTRL=0xc0000000; // CRAM entries 0..3
    PEDAL_DATA=(0x0200u<<16)|brake_rim[brake];
    PEDAL_DATA=(unsigned)brake_core[brake]<<16;

    PEDAL_TIA[0]=2; // VSYNC restarts the TIA strip at row zero.
    PEDAL_TIA[0]=0;
    PEDAL_TIA[8]=throttle_rim[gas];
    PEDAL_TIA[2]=0; // WSYNC latches each row.
    PEDAL_TIA[8]=throttle_core[gas];
    PEDAL_TIA[2]=0;
    PEDAL_TIA[2]=0;
    PEDAL_TIA[2]=0;
    PEDAL_TIA[8]=throttle_rim[gas];
    PEDAL_TIA[2]=0;
}
