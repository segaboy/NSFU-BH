/* SPDX-License-Identifier: Apache-2.0
 * The player's car out of the blocks of shape.h, on board v22. The memory of
 * the PVR2 has two rows of places for them. While the block in one of them is
 * on the screen, the drive can fill the other with the next. Part of chase.h. */
#pragma once
#include "shape.h"

/* Where the rows begin, and every kind of block in its row. scripts/shapes.py knows the room for each. */
static const unsigned block_row[2]={PVR_MESH,PVR_SPARE};
static const unsigned block_place[BLOCKS]={0,0x130000,0x148000,0x160000,0x170000,0x188000,0x194000,0x1a4000,0x1b4000,0x1c4000,0x1d8000};
static unsigned block_worn;        /* One bit for each block of the car on display. Without any it is the one mesh of chase.h. */
static unsigned block_second;      /* And one that says whether it lies in the second row. */
static unsigned block_changes;     /* Another number for every other car. */
static int block_lamps;            /* Whether mount_x and mount_y have the two lamps on the side of the car that one sees. */
static unsigned block_skin;        /* The picture on all of the paint: its texture word for the PVR2. Without vinyls it is zero. */
static unsigned block_style;       /* The paint in that picture. */
static unsigned block_mask;        /* Where the mask of block_hide() is in the memory of the PVR2, or zero. */
#define SKIN_SURFACE 0x2091a0f6u   /* 512 by 512. */
#define SKIN_WORD(at) (0x0c000000u|(at)>>3) /* Five, six and five bits, and no gaps. */

static inline unsigned block_offset(int kind) { return block_row[block_second>>kind&1]+block_place[kind]; }
static inline const Shape *block_at(int kind) { return (const Shape *)(PVR2_VRAM_BASE+block_offset(kind)); }
/* The next block behind this one that the car has. */
static inline int block_next(int kind) {
    do ++kind; while(kind<BLOCKS && !(block_worn>>kind&1));
    return kind;
}

/* The block that knows where the exhausts are. A wide body has its rear bumper in it. */
static inline const Shape *block_tail(void) { return block_at(block_worn>>BLOCK_REAR&1?BLOCK_REAR:BLOCK_BODY); }

/* Turn every block and light it, unless the last picture was the same. The camera of a cover takes longer for a point, but nothing
 * moves there. So a large car comes onto it in two frames, and nobody sees the first one. In a picture with little time, the car
 * keeps the light of the last one for once. */
static void blocks_turn(const Pose *pose,int hurry) {
    enum { AT_ONCE=600 };              /* So many points behind a block, and the others wait. */
    static const int32_t still[3]={0,0,0};
    static Pose last;
    static unsigned last_look,last_car;
    static int done=-1;                /* The last block of the frame before, on a cover that lacks some. */
    static int lit;                    /* Whether the last picture has a light of its own. */
    unsigned points=0;
    if(car_hidden) { lit=0; return; }
    const int *now=&pose->cs;
    int *old=&last.cs, other=last_look!=light_changes || last_car!=block_changes;
    const int keep=hurry && lit && !other && last.all==pose->all;
    for(unsigned i=0;i<sizeof(Pose)/sizeof(int);i++) if(old[i]!=now[i]) { old[i]=now[i]; other=1; }
    if(other) done=-1;
    else if(done<0 && lit) return;
    lit=!keep;
    last_look=light_changes; last_car=block_changes;
    const Shape *rear=block_tail();
    const int lamps=pose->all==SHOW_ROUND?BLOCK_HEADLIGHTS:BLOCK_TAILLIGHTS;
    pipes=block_lamps=0;
    for(int kind=block_next(done);kind<BLOCKS;kind=block_next(kind)) {
        const Shape *b=block_at(kind);
        const int32_t *spot=(const int32_t *)(b+1);
        int copies=kind==BLOCK_EXHAUST?(int)rear->pipes:1;
        for(int i=0;i<copies;i++)
            shape_draw(b,(uint32_t *)((char *)PVR2_VRAM_BASE+block_offset(kind)+b->list+(unsigned)i*b->stride),pose,
                       kind==BLOCK_EXHAUST?rear->pipe[i]:still,lit);
        if(pose->all==SHOW_COVER) { /* Nothing shines there. */
            points+=b->points>>16;
            if(done<0 && points>=AT_ONCE) { done=kind; car_hidden=1; return; }
            continue;
        }
        if(kind==lamps && b->spots==2) {
            block_lamps=1;
            for(int i=0;i<2;i++) shape_spot(spot+3*i,pose,mount_x+i,mount_y+i);
        }
        if(kind==BLOCK_EXHAUST) for(;pipes<copies;pipes++) {
            const int32_t *at=rear->pipe[pipes], end[3]={at[0]+spot[0],at[1]+spot[1],at[2]+spot[2]};
            shape_spot(end,pose,mount_x+2+pipes,mount_y+2+pipes);
        }
    }
    done=-1;
}

/* Eight words for the tile accelerator. */
static inline void block_send(unsigned a,unsigned b,unsigned c,unsigned d) {
    PORT(PVR2_FIFO_BASE)=a;
    PORT(PVR2_FIFO_BASE+4)=b;
    PORT(PVR2_FIFO_BASE+8)=c;
    PORT(PVR2_FIFO_BASE+12)=d;
    for(unsigned i=4;i<8;i++) PORT(PVR2_FIFO_BASE+4*i)=0;
}
/* On the cover of a magazine something is in front of the car: a name, a frame and more. All of it is in the picture behind the car.
 * A mask over the whole screen, 512 by 512 with a bit of alpha, is nearer than the car and black. So the picture shows through there. */
static void block_hide(void) {
    const unsigned one=0x3f800000;     /* 1. as a float, also for the depth. The nearest row of the lens is a third of that. */
    block_send(0x8484000e,0xc2000000,SKIN_SURFACE,0x04000000|block_mask>>3);
    for(int i=0;i<4;i++) {
        PORT(PVR2_FIFO_BASE)=i<3?0xe0000000:0xf0000000;
        PORT(PVR2_FIFO_BASE+4)=i&1?0x44200000:0; /* 640. and 480. */
        PORT(PVR2_FIFO_BASE+8)=i&2?0x43f00000:0;
        PORT(PVR2_FIFO_BASE+12)=one;
        PORT(PVR2_FIFO_BASE+16)=i&1?one:0;
        PORT(PVR2_FIFO_BASE+20)=i&2?one:0;
        PORT(PVR2_FIFO_BASE+24)=0xff000000;
        PORT(PVR2_FIFO_BASE+28)=0;
    }
}
/* Every block brings its own texture, so each has a head. The TA takes no
 * empty list. For a hidden car it gets a triangle without an area. */
static void blocks_send(int all) {
    const Shape *rear=block_tail();
    if(car_hidden) {
        block_send(0x8484000e,0xc2000000,0x2091a0c0,0x04000000|(block_offset(BLOCK_BODY)>>3));
        for(int i=0;i<3;i++) block_send(i<2?0xe0000000:0xf0000000,0,0,lens[1]);
    } else for(int kind=block_next(-1);kind<BLOCKS;kind=block_next(kind)) {
        const Shape *b=block_at(kind);
        unsigned at=block_offset(kind), records=b->records<<(all?0:16)>>16, first=at+b->list;
        int copies=kind==BLOCK_EXHAUST?(int)rear->pipes:1;
        /* The paint is at the start of the list, and for the showroom at its end too. */
        unsigned painted=block_skin?b->painted:0, near=painted&65535, far=all?painted>>16:0;
        if(near|far) {
            block_send(0x8484000e,0xc2000000,SKIN_SURFACE,block_skin);
            if(near) { PVR(0x1000)=first; PVR(0x1004)=32*near; }
            if(far) { PVR(0x1000)=first+32*(records-far); PVR(0x1004)=32*far; }
            first+=32*near;
            records-=near+far;
        }
        for(int i=0;i<copies && records;i++) {
            block_send(0x8484000e,0xc2000000,b->surface,0x04000000|((at+b->texture)>>3));
            PVR(0x1000)=first+(unsigned)i*b->stride;
            PVR(0x1004)=32*records;
        }
    }
    if(block_mask && !car_hidden) block_hide();
    block_send(0,0,0,0);
}
