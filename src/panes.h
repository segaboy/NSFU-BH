/* SPDX-License-Identifier: Apache-2.0
 * The stickers on the windows of the player's car. Its body has a thin patch
 * over the windshield and one over the rear window. Each shows a field of 256
 * by 32 texels at the end of the body's own texture. The drive brings a
 * picture with four bits for each texel, and the menu writes it there line by
 * line. scripts/shapes.py makes the patches. Part of front.h. */
#pragma once

enum { PANE_DESK=0x21000, PANE_BUSY=255 };
/* A body from the disc has nothing on its windshield, and on its rear window what the car comes with. */
enum { PANE_PACKED=STICKER_NONE };
static struct {
    unsigned desk;                 /* The picture on the desk, by its first sector, */
    unsigned broken[2];            /* and the last one for each window that could not be read. */
    unsigned making;               /* What is in work: a row of blocks, one of the windows and a sticker. */
    int line;
    uint32_t texel[STICKER_ENTRIES];
} pane;

/* What a window should show, in the words of sticker.h. */
static unsigned pane_wish(int window) {
    unsigned value=livery_here()?sticker_get(sticker_view,window):0;
    return sticker_real(value)?value:value==STICKER_NONE || window==ZONE_FRONT?STICKER_NONE:0;
}
static unsigned pane_sector(int window,unsigned value) { return VINYLS->pane[window]+HUB_PANE_SECTORS*sticker_row(value); }
/* The row of blocks with the body of the car on display, or -1 until it is there. */
static int pane_body(void) {
    unsigned row=block_second&1, wanted;
    if(HUB->shapes_car!=HUB->car) return -1;
    wanted=front_block(BLOCK_BODY);
    return HUB->block[row][BLOCK_BODY]==wanted?(int)row:HUB->block[row^1][BLOCK_BODY]==wanted?(int)(row^1):-1;
}
/* A window that shows something else than it should, or -1. */
static int pane_next(void) {
    int row=pane_body();
    for(int window=0;row>=0 && window<2;window++) {
        unsigned wish=pane_wish(window);
        if((HUB->pane[row]>>8*window&255)==wish) continue;
        if(livery_listed() && (!VINYLS->pane[window] || (sticker_real(wish) && pane_sector(window,wish)==pane.broken[window]))) continue;
        return window;
    }
    return -1;
}
/* Only the list of the car knows where the pictures are. */
static int pane_waits(void) { return !livery_listed() && pane_next()>=0; }
/* Start to read what a window lacks. */
static int pane_lacks(void) {
    int window=pane_next();
    unsigned wish, sector;
    if(window<0 || !livery_listed()) return 0;
    wish=pane_wish(window);
    if(!wish) HUB->block[pane_body()][BLOCK_BODY]=0; /* The body comes from the disc again. */
    if(!sticker_real(wish)) return 0;
    sector=pane_sector(window,wish);
    if(pane.desk==sector) return 0;
    HubLoad load={sector,HUB_PANE_SECTORS,VINYLS->target,livery_desk[0]+PANE_DESK};
    pane.desk=0;
    front_coming.slot=(unsigned)window;
    front_coming.lba=sector;
    front_reading=READ_PANE;
    hub_start(&load,load.target,load.offset);
    return 1;
}
/* Write a line of a window if that takes less than left, in microseconds. */
static int pane_work(int left) {
    enum { LINE=400 };
    int window=pane_next(), row, some;
    unsigned wish, making;
    if(window<0 || left<LINE || !livery_listed()) return 0;
    row=pane_body();
    wish=pane_wish(window);
    some=sticker_real(wish);
    if(!wish || (some && pane.desk!=pane_sector(window,wish))) return 0;
    making=(unsigned)row<<16|(unsigned)window<<8|wish;
    if(pane.making!=making) {
        pane.making=making;
        pane.line=0;
        HUB->pane[row]|=(unsigned)PANE_BUSY<<8*window;
        if(some) pane_open(pane.texel,sticker_colors(wish));
        else for(int i=0;i<STICKER_ENTRIES;i++) pane.texel[i]=0;
        return 1;
    }
    const Shape *b=(const Shape *)(PVR2_VRAM_BASE+block_row[row]+block_place[BLOCK_BODY]);
    const char *desk=(const char *)PVR2_VRAM_BASE+livery_desk[0]+PANE_DESK;
    int wide=8<<(b->surface>>3&7), high=8<<(b->surface&7);
    pane_put(pane.texel,(const volatile uint32_t *)(desk+PANE_WIDE/2*pane.line),
             (volatile uint32_t *)((char *)b+b->texture)+((high-PANE_HIGH+pane.line)*wide+PANE_WIDE*window)/2,PANE_WIDE/STICKER_SPAN);
    if(++pane.line<PANE_HIGH) return 1;
    HUB->pane[row]=(HUB->pane[row]&~(255u<<8*window))|wish<<8*window;
    pane.making=0;
    return 1;
}
