/* SPDX-License-Identifier: Apache-2.0
 * The vinyls on the player's car: up to four layers, with the lines of the
 * doors on top. The drive brings one file after the other, and skin.h mixes
 * them into a picture, in the time that the frames of the menu have left.
 * Until it is complete, the car stays as it is. A car without vinyls has no
 * such picture. Then the paint of each block is on the block's own texture,
 * and the table of light has its color. Part of front.h. */
#pragma once
#include "skin.h"

enum { LIVERY_KEYS=2+SKIN_LAYERS, LIVERY_FILES=SKIN_LAYERS+1 };
/* The memory of the PVR2 has two places for the picture, and two desks for the files. */
static const unsigned livery_place[2]={0x2de000,0x77e000}, livery_desk[2]={0x4a6000,0x4c8000};
/* This outlives a race program. */
typedef struct {
    SkinMixer mixer;
    uint32_t shown[LIVERY_KEYS];   /* What the picture on display is made of: the car, counted from one, its paint and four layers. */
} LiveryMemory;
#define LIVERY ((LiveryMemory *)HUB_SKIN)
_Static_assert(HUB_SKIN+sizeof(LiveryMemory)<=HUB_VINYLS,"the mixer reaches the list of vinyls");

/* A layer is one word: ten bits for the number of its vinyl, and seven for each of three colors. */
static inline unsigned livery_number(uint32_t layer) { return layer&1023; }
static inline unsigned livery_ink(uint32_t layer,int i) { return layer>>(10+7*i)&127; }

enum { MIX_NOTHING, MIX_LIST, MIX_FILES, MIX_REST, MIX_WEAR };
static struct {
    uint32_t key[LIVERY_KEYS];     /* What the next picture is made of. */
    int step, picture;             /* How far it is, and whether there is one at all. */
    unsigned place;
    struct { unsigned lba, sectors; uint32_t ink[SKIN_INKS]; } file[LIVERY_FILES]; /* From the lowest layer to the lines of the doors. */
    int files, at, opened;
    unsigned tile;
    unsigned held[2];              /* The files on both desks. */
    unsigned broken[LIVERY_FILES], lost; /* The last files that could not be read. The car goes without them. */
    unsigned list;                 /* Whose vinyls are in memory, counted from one. */
    unsigned wrong, seen;          /* Blocks whose paint has its places on another texture, and which of them are on the screen. */
} livery;
static uint32_t livery_view[SKIN_LAYERS]; /* The layers of the car on display, with the one under the cursor. The first is on top. */

static int livery_here(void) {
    const HubCar *entry=HUB_DISC->car+HUB->car;
    return entry->vinyls.sectors && entry->shapes.sectors && look_here();
}
static int livery_listed(void) { return livery.list==HUB->car+1; }
/* The place of a vinyl in the list of this car, or -1. The numbers rise along the list. */
static int livery_find(unsigned number) {
    int low=0, high=VINYLS->count;
    while(low<high) {
        int middle=(low+high)>>1;
        if(VINYLS->vinyl[middle].number<number) low=middle+1;
        else high=middle;
    }
    return number && low<VINYLS->count && VINYLS->vinyl[low].number==number?low:-1;
}
/* The list has come. One that cannot be read is empty. */
static void livery_arrived(int good) {
    volatile HubVinyls *list=(volatile HubVinyls *)HUB_VINYLS;
    if(!good || list->magic!=VINYLS_MAGIC) list->lines=list->count=0;
    livery.list=front_want+1;
}
/* Begin again without this file. */
static void livery_lose(unsigned lba) {
    livery.broken[livery.lost]=lba;
    livery.lost=livery.lost+1<LIVERY_FILES?livery.lost+1:0;
    livery.key[0]=0;
}
static int livery_add(unsigned lba,unsigned sectors) {
    for(int i=0;i<LIVERY_FILES;i++) if(livery.broken[i]==lba) return 0;
    livery.file[livery.files].lba=lba;
    livery.file[livery.files++].sectors=sectors;
    return 1;
}
static uint32_t livery_rgb(const uint8_t *c) { return c[0]|(uint32_t)c[1]<<8|(uint32_t)c[2]<<16; }
static uint32_t livery_paint(void) {
    unsigned style=livery.key[1];
    return livery_rgb(style<LOOK_BASIC?look_basic[style]:LOOKS->paint[style-LOOK_BASIC].facing);
}

/* Begin a picture if the car should have one that is neither on display nor in work. */
static void livery_plan(void) {
    uint32_t key[LIVERY_KEYS]={HUB->car+1,(unsigned)JOB->style,0,0,0,0};
    int layers=0, same=1, shown=HUB->skin!=0;
    for(int i=0;i<SKIN_LAYERS && livery_here();i++) if(livery_number(livery_view[i])) {
        key[2+i]=livery_view[i];
        ++layers;
    }
    for(int i=0;i<LIVERY_KEYS;i++) {
        same&=key[i]==livery.key[i];
        shown&=key[i]==LIVERY->shown[i];
        livery.key[i]=key[i];
    }
    if(same && (livery.step!=MIX_LIST || !livery_listed())) return;
    livery.picture=0;
    livery.step=MIX_WEAR;
    if(!layers) return;
    if(shown) {
        livery.picture=1;
        livery.place=HUB->skin;
        return;
    }
    if(!livery_listed()) { livery.step=MIX_LIST; return; }
    livery.files=0;
    for(int i=SKIN_LAYERS-1;i>=0;i--) {
        int at=livery_find(livery_number(key[2+i])), file=livery.files;
        if(at<0 || !livery_add(VINYLS->vinyl[at].lba,VINYLS->vinyl[at].sectors)) continue;
        for(int k=0;k<SKIN_INKS;k++) {
            unsigned ink=livery_ink(key[2+i],k);
            livery.file[file].ink[k]=ink<LOOKS->inks?livery_rgb(LOOKS->ink[ink].color):0xffffff;
        }
    }
    if(!livery.files) return;
    livery_add(VINYLS->lines,VINYLS->sectors);
    livery.picture=1;
    /* The mesh that the board starts with reaches into the first place. */
    livery.place=livery_place[HUB->skin==livery_place[0] || !block_worn];
    livery.at=livery.opened=0;
    livery.tile=0;
    livery.step=MIX_FILES;
    skin_begin(&LIVERY->mixer,livery_paint());
}

/* Start to read the list of the car's vinyls or a file of its picture. While one is in work, the next one can come. */
static int livery_lacks(const HubCar *entry) {
    if(!livery_listed() && (livery.step==MIX_LIST || (front_page==PAGE_VINYLS && livery_here()))) {
        livery.list=0;
        front_reading=READ_VINYLS;
        hub_start(&entry->vinyls,entry->vinyls.target,entry->vinyls.offset);
        return 1;
    }
    for(int i=livery.at;livery.step==MIX_FILES && i<livery.files && i<livery.at+2;i++) {
        if(livery.held[i&1]==livery.file[i].lba) continue;
        HubLoad load={livery.file[i].lba,livery.file[i].sectors,VINYLS->target,livery_desk[i&1]};
        livery.held[i&1]=0;
        front_coming.slot=(unsigned)i&1;
        front_coming.lba=load.lba;
        front_reading=READ_LAYER;
        hub_start(&load,load.target,load.offset);
        return 1;
    }
    return 0;
}

/* ------------------------------------------------- the places of the paint */

static const Shape *livery_block(unsigned bit) {
    int kind=0;
    while(!(bit>>kind&1) && !(bit>>(kind+BLOCKS)&1)) ++kind;
    return (const Shape *)(PVR2_VRAM_BASE+block_row[bit>>BLOCKS!=0]+block_place[kind]);
}
static int livery_painted(const Shape *b) {
    unsigned painted=b->painted;
    return (int)((painted&65535)+(painted>>16));
}
/* Find the blocks of a car whose paint does not have its places on the texture that it will show. */
static int livery_fits(unsigned worn,unsigned second) {
    int hidden=HUB->mesh_car!=HUB->car;
    livery.wrong=livery.seen=0;
    for(int kind=0;kind<BLOCKS;kind++) {
        unsigned row=second>>kind&1, bit=1u<<(kind+(row?BLOCKS:0));
        if(!(worn>>kind&1) || !(HUB->swapped&bit)==!livery.picture || !livery_painted(livery_block(bit))) continue;
        livery.wrong|=bit;
        if(!hidden && (block_worn>>kind&1) && (block_second>>kind&1)==row) livery.seen|=bit;
    }
    return !livery.wrong;
}
/* The picture is complete and every block fits it. */
static void livery_wear(void) {
    if(livery.step!=MIX_WEAR) return;
    livery.step=MIX_NOTHING;
    HUB->skin=livery.picture?livery.place:0;
    block_skin=livery.picture?SKIN_WORD(livery.place):0;
    block_style=livery.key[1];
    if(livery.picture) for(int i=0;i<LIVERY_KEYS;i++) LIVERY->shown[i]=livery.key[i];
}

/* ------------------------------------------------------- the time between */

/* Exchange the places of the paint. The blocks in waiting come one by one, and the ones on the screen all at once. */
static int livery_turn(int left) {
    unsigned now=livery.wrong&~livery.seen;
    int need=400;
    now=now?now&-now:livery.wrong;
    for(unsigned bits=now;bits;bits&=bits-1) need+=3*livery_painted(livery_block(bits&-bits));
    if(left<need) return 0;
    for(unsigned bits=now;bits;bits&=bits-1) {
        const Shape *b=livery_block(bits&-bits);
        shape_swap(b,(uint32_t *)((char *)b+b->list));
    }
    HUB->swapped^=now;
    livery.wrong&=~now;
    if(!livery.wrong) front_wear();
    return 1;
}
/* Do one piece of work if it takes less than left, in microseconds. */
static int livery_work(int left) {
    enum { OPEN=1500, TILE=320, EMPTY=16 }; /* How long the longest take, and how many tiles without work one can look at. */
    SkinMixer *m=&LIVERY->mixer;
    uint32_t *picture=(uint32_t *)(PVR2_VRAM_BASE+livery.place);
    if(livery.wrong) return livery_turn(left);
    if(livery.step==MIX_FILES) {
        const volatile SkinLayer *layer=(const volatile SkinLayer *)(PVR2_VRAM_BASE+livery_desk[livery.at&1]);
        if(livery.held[livery.at&1]!=livery.file[livery.at].lba || left<(livery.opened?TILE:OPEN)) return 0;
        if(!livery.opened) {
            unsigned style=livery.key[1];
            skin_open(m,layer,livery_paint(),livery.file[livery.at].ink,style<LOOK_BASIC?128:LOOKS->paint[style-LOOK_BASIC].strength);
            livery.opened=1;
            return 1;
        }
        for(int i=0;i<EMPTY && livery.tile<SKIN_TILES;i++) if(skin_tile(m,layer,livery.tile++,picture)) break;
        if(livery.tile<SKIN_TILES) return 1;
        livery.opened=0;
        if(++livery.at==livery.files) livery.step=MIX_REST;
    } else if(livery.step==MIX_REST) {
        if(left<TILE) return 0;
        for(int i=0;i<EMPTY && livery.tile<SKIN_TILES;i++) if(skin_rest(m,livery.tile++,picture)) break;
        if(livery.tile<SKIN_TILES) return 1;
        livery.step=MIX_WEAR;
    } else return 0;
    livery.tile=0;
    return 1;
}
static void livery_idle(uint32_t until) {
    if(JOB->phase) return;
    while(livery_work((int)(until-TIME)));
}
