/* SPDX-License-Identifier: Apache-2.0
 * The vinyls and stickers on the paint of the player's car: up to four layers,
 * the lines of the doors on top, and on those the stickers. The drive brings
 * one file after the other, and skin.h and sticker.h put them into a picture,
 * in the time that the frames of the menu have left. Until it is complete, the
 * car stays as it is. A car without any of this has no such picture. Then the
 * paint of each block is on the block's own texture, and the table of light
 * has its color. Part of front.h. */
#pragma once
#include "skin.h"
#include "sticker.h"

enum { LIVERY_LAYERS=2, LIVERY_STICKERS=LIVERY_LAYERS+SKIN_LAYERS, LIVERY_KEYS=LIVERY_STICKERS+STICKER_WORDS,
       LIVERY_FILES=SKIN_LAYERS+1+STICKER_MOST };
/* The memory of the PVR2 has two places for the picture, and two desks for the files. */
static const unsigned livery_place[2]={0x2de000,0x77e000}, livery_desk[2]={0x4a6000,0x4c8000};
/* This outlives a race program. A picture is made of the car, counted from one, its paint, four layers and the
 * stickers, as in the save. Zero is a place without a picture. */
typedef struct {
    SkinMixer mixer;
    StickerInks inks;
    uint32_t held[2][LIVERY_KEYS]; /* What the picture in each place is made of. */
} LiveryMemory;
#define LIVERY ((LiveryMemory *)HUB_SKIN)
_Static_assert(HUB_SKIN+sizeof(LiveryMemory)<=HUB_STYLE,"the mixer reaches the style points");
_Static_assert(HUB_PLACES==STICKER_PLACES && sizeof(EXTRAS->own_sticker)==STICKER_BYTES,"the stickers have other places");

/* A layer is one word: ten bits for the number of its vinyl, and seven for each of three colors. */
static inline unsigned livery_number(uint32_t layer) { return layer&1023; }
static inline unsigned livery_ink(uint32_t layer,int i) { return layer>>(10+7*i)&127; }

typedef struct {
    unsigned file;                 /* The first sector, and in the lowest eight bits how many there are. */
    union {
        uint32_t ink[SKIN_INKS];   /* The colors for a layer. */
        struct { uint16_t start, place, value; }; /* Where the picture of a sticker starts in there, and what it is as in the save. */
    };
} LiveryFile;
enum { MIX_NOTHING, MIX_LIST, MIX_FILES, MIX_REST, MIX_STICKERS, MIX_WEAR };
static struct {
    uint32_t key[LIVERY_KEYS];     /* What the next picture is made of. */
    int step, picture;             /* How far it is, and whether there is one at all. */
    unsigned place;
    uint32_t base[LIVERY_KEYS];    /* What the picture in that place was made of, */
    uint32_t dirty[SKIN_ROW];      /* and a bit for each of its tiles that have to change. */
    unsigned rough;                /* The place that those two are about. */
    LiveryFile file[LIVERY_FILES]; /* The lowest layer, the ones above it, the lines of the doors, and the stickers. */
    int files, layers, at, opened;
    unsigned tile, line, from;     /* The next tile, or the next row in a piece of a sticker and its place on the desk. */
    unsigned desk[2];              /* The files on both desks. */
    unsigned broken[LIVERY_FILES]; /* The last files that could not be read. The car goes without them. */
    int lost, losses;
    unsigned list;                 /* Whose vinyls are in memory, counted from one. */
    unsigned wrong, seen;          /* Blocks whose paint has its places on another texture, and which of them are on the screen. */
} livery;
static uint32_t livery_view[SKIN_LAYERS];     /* The layers of the car on display, with the one under the cursor. The first is on top. */
static uint32_t sticker_view[STICKER_WORDS];  /* The same for its stickers. */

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
    if(!good || list->magic!=VINYLS_MAGIC) {
        list->lines[0]=list->lines[1]=list->count=0;
        list->stickers=list->pane[0]=list->pane[1]=0;
    }
    livery.list=front_want+1;
}
/* Go on without this file. The drive is at most one ahead of the one in work, so nothing of it is on the picture. */
static void livery_lose(unsigned file) {
    int kept=livery.at+livery.opened, layers=livery.layers;
    livery.broken[livery.lost]=file;
    if(livery.losses<LIVERY_FILES) ++livery.losses;
    livery.lost=livery.lost+1<LIVERY_FILES?livery.lost+1:0;
    if(livery.step<MIX_FILES || livery.step>MIX_STICKERS) return;
    for(int i=kept;i<livery.files;i++) {
        if(livery.file[i].file!=file) livery.file[kept++]=livery.file[i];
        else if(i<layers) --livery.layers;
    }
    livery.files=kept;
    if(livery.step==MIX_FILES && livery.at==livery.layers) livery.step=MIX_REST;
    if(livery.step==MIX_STICKERS && livery.at==livery.files) livery.step=MIX_WEAR;
}
/* Another file: its first sector, and in the lowest eight bits how many there are. */
static LiveryFile *livery_add(unsigned file) {
    for(int i=0;i<livery.losses;i++) if(livery.broken[i]==file) return 0;
    livery.file[livery.files].file=file;
    return livery.file+livery.files++;
}
static uint32_t livery_rgb(const uint8_t *c) { return c[0]|(uint32_t)c[1]<<8|(uint32_t)c[2]<<16; }
static uint32_t livery_paint(void) {
    unsigned style=livery.key[1];
    return livery_rgb(style<LOOK_BASIC?look_basic[style]:LOOKS->paint[style-LOOK_BASIC].facing);
}
/* How a color shows in the finish of that paint. */
static unsigned livery_bright(void) {
    unsigned style=livery.key[1];
    return style<LOOK_BASIC?128:LOOKS->paint[style-LOOK_BASIC].strength;
}

/* --------------------------------------------------------- the stickers --- */

static unsigned sticker_makers(void) { return HUB_DISC->makers.sectors && MAKERS->magic==MAKERS_MAGIC?MAKERS->count:0; }
/* A sticker that anybody could see. */
static int sticker_real(unsigned value) {
    unsigned maker=value&127;
    return maker && (maker<=sticker_makers() || maker==STICKER_MARK);
}
/* Its number among the pictures of a place, and its colors. A frame shows where an empty place is. */
static unsigned sticker_row(unsigned value) {
    unsigned maker=value&127;
    return maker==STICKER_MARK?0:MAKERS->maker[maker-1].row[value>>7];
}
static const uint32_t *sticker_colors(unsigned value) {
    static uint32_t frame[STICKER_ENTRIES];
    unsigned maker=value&127;
    if(maker!=STICKER_MARK) return MAKERS->maker[maker-1].color[value>>7];
    for(unsigned i=0;i<STICKER_ENTRIES;i++) frame[i]=0x0045cbffu|i*17<<24;
    return frame;
}
/* The stickers on the paint of the car on display. Only the stock hood takes any. Returns whether there is one. */
static int sticker_list(uint32_t *list) {
    int some=0;
    for(int zone=STICKER_ON_PAINT;zone<ZONES && sticker_makers();zone++) {
        int layout=sticker_layout(sticker_view,zone), any=0;
        if(zone==ZONE_HOOD && coat_get(coat_view,BLOCK_HOOD)) continue;
        for(int i=0;i<sticker_zone[zone].count[layout];i++) {
            unsigned value=sticker_get(sticker_view,sticker_zone[zone].byte+i);
            if(!sticker_real(value)) continue;
            sticker_set(list,sticker_zone[zone].byte+i,value);
            any=1;
        }
        if(any) sticker_arrange(list,zone,layout);
        some|=any;
    }
    return some;
}
/* What a picture has at one of the places, by its number among all of them. */
static unsigned sticker_at(const uint32_t *key,int zone,int layout,int i) {
    const uint32_t *list=key+LIVERY_STICKERS;
    return sticker_layout(list,zone)==layout?sticker_get(list,sticker_zone[zone].byte+i):0;
}
/* Whether a place has marked tiles. With all, every one of its tiles gets a mark, and it says whether that was new. */
static int sticker_touch(int place,int all) {
    int found=0;
    for(unsigned i=VINYLS->first[place];i<VINYLS->first[place+1];i++) {
        unsigned at=VINYLS->piece[i].at, column=(at&255)>>3, last=((at&255)+4u*VINYLS->piece[i].wide-1)>>3;
        unsigned row=at>>12, end=((at>>8)+VINYLS->piece[i].high-1)>>4;
        uint32_t tiles=~0u>>(31-last+column)<<column;
        for(;row<=end;row++) {
            uint32_t old=livery.dirty[row];
            if(!all) found|=(old&tiles)!=0;
            else if((old&tiles)!=tiles) { livery.dirty[row]=old|tiles; found=1; }
        }
    }
    return found;
}
/* The wide body that the picture is for, counted from one. */
static int livery_wide(void) { return (int)(livery.key[0]>>8); }
/* Mark what has to change in the place for the picture. With the same car, paint and vinyls, these are only the
 * tiles below stickers. One that has a mark on it is painted as a whole, for it cannot go on twice. */
static void sticker_compare(void) {
    uint32_t *held=LIVERY->held[livery.place];
    int more=1;
    if(held[0] || livery.rough!=livery.place) {
        for(int i=0;i<LIVERY_KEYS;i++) livery.base[i]=held[i];
        for(int i=0;i<SKIN_ROW;i++) livery.dirty[i]=0;
        livery.rough=livery.place;
        held[0]=0; /* Until it is complete. */
    }
    for(int i=0;i<LIVERY_STICKERS;i++) if(livery.base[i]!=livery.key[i]) {
        for(int k=0;k<SKIN_ROW;k++) livery.dirty[k]=~0u;
        return;
    }
    for(int zone=STICKER_ON_PAINT;zone<ZONES;zone++) for(int layout=0;layout<2;layout++)
        for(int i=0;i<sticker_zone[zone].count[layout];i++)
            if(sticker_at(livery.base,zone,layout,i)!=sticker_at(livery.key,zone,layout,i))
                sticker_touch(sticker_place(zone,layout,i,livery_wide()),1);
    while(more) {
        more=0;
        for(int zone=STICKER_ON_PAINT;zone<ZONES;zone++) {
            int layout=sticker_layout(livery.key+LIVERY_STICKERS,zone);
            for(int i=0;i<sticker_zone[zone].count[layout];i++) {
                int place=sticker_place(zone,layout,i,livery_wide());
                if(sticker_at(livery.key,zone,layout,i) && sticker_touch(place,0)) more|=sticker_touch(place,1);
            }
        }
    }
}
/* The files of the stickers that lie on marked tiles. */
static void sticker_files(void) {
    for(int zone=STICKER_ON_PAINT;zone<ZONES && VINYLS->stickers;zone++) {
        int layout=sticker_layout(livery.key+LIVERY_STICKERS,zone);
        for(int i=0;i<sticker_zone[zone].count[layout];i++) {
            int place=sticker_place(zone,layout,i,livery_wide());
            unsigned value=sticker_at(livery.key,zone,layout,i), bytes=VINYLS->place[place].bytes, at, start;
            LiveryFile *file;
            if(!value || !bytes || !sticker_touch(place,0)) continue;
            at=VINYLS->place[place].at+sticker_row(value)*bytes;
            start=at&2047;
            file=livery_add((VINYLS->stickers+(at>>11))<<8|(start+bytes+2047)>>11);
            if(!file) continue;
            file->start=(uint16_t)start;
            file->place=(uint16_t)place;
            file->value=(uint16_t)value;
        }
    }
}

/* ----------------------------------------------------------- the picture --- */

/* Begin a picture if the car should have one that is neither there nor in work. */
static void livery_plan(void) {
    uint32_t key[LIVERY_KEYS];
    int some=0, same=1;
    for(int i=LIVERY_LAYERS;i<LIVERY_KEYS;i++) key[i]=0;
    key[0]=(HUB->car+1)|(coat_here() && coat_listed()?(unsigned)front_part(BLOCK_BODY)<<8:0);
    key[1]=(unsigned)JOB->style;
    for(int i=0;i<SKIN_LAYERS && livery_here();i++) if(livery_number(livery_view[i])) {
        key[LIVERY_LAYERS+i]=livery_view[i];
        some=1;
    }
    if(livery_here()) some|=sticker_list(key+LIVERY_STICKERS);
    for(int i=0;i<LIVERY_KEYS;i++) {
        same&=key[i]==livery.key[i];
        livery.key[i]=key[i];
    }
    if(same && (livery.step!=MIX_LIST || !livery_listed())) return;
    livery.picture=0;
    livery.step=MIX_WEAR;
    if(!some) return;
    for(unsigned place=0;place<2;place++) {
        int there=1;
        for(int i=0;i<LIVERY_KEYS;i++) there&=key[i]==LIVERY->held[place][i];
        if(!there) continue;
        livery.picture=1;
        livery.place=place;
        return;
    }
    if(!livery_listed()) { livery.step=MIX_LIST; return; }
    livery.files=0;
    for(int i=SKIN_LAYERS-1;i>=0;i--) {
        int at=livery_find(livery_number(key[LIVERY_LAYERS+i]));
        LiveryFile *file=at<0?0:livery_add(VINYLS->vinyl[at].lba<<8|VINYLS->vinyl[at].sectors);
        for(int k=0;k<SKIN_INKS && file;k++) {
            unsigned ink=livery_ink(key[LIVERY_LAYERS+i],k);
            file->ink[k]=ink<LOOKS->inks?livery_rgb(LOOKS->ink[ink].color):0xffffff;
        }
    }
    if(!livery.files && !VINYLS->stickers) return;
    if(VINYLS->lines[0]) livery_add(VINYLS->lines[livery_wide() && VINYLS->lines[1]]);
    livery.layers=livery.files;
    livery.picture=1;
    /* The mesh that the board starts with reaches into the first place. */
    livery.place=HUB->skin==livery_place[0] || !block_worn;
    sticker_compare();
    sticker_files();
    livery.at=livery.opened=0;
    livery.tile=0;
    livery.step=livery.layers?MIX_FILES:MIX_REST;
    skin_begin(&LIVERY->mixer,livery_paint());
}

/* Start to read the list of the car's vinyls or a file of its picture. While one is in work, the next one can come. */
static int livery_lacks(const HubCar *entry) {
    int page=front_page==PAGE_VINYLS || front_page==PAGE_DECALS || front_page==PAGE_PRIZE;
    if(!livery_listed() && (livery.step==MIX_LIST || pane_waits() || (page && livery_here()))) {
        livery.list=0;
        front_reading=READ_VINYLS;
        hub_start(&entry->vinyls,entry->vinyls.target,entry->vinyls.offset);
        return 1;
    }
    for(int i=livery.at;livery.step>=MIX_FILES && livery.step<MIX_WEAR && i<livery.files && i<livery.at+2;i++) {
        unsigned file=livery.file[i].file;
        if(livery.desk[i&1]==file) continue;
        HubLoad load={file>>8,file&255,VINYLS->target,livery_desk[i&1]};
        livery.desk[i&1]=0;
        front_coming.slot=(unsigned)i&1;
        front_coming.lba=file;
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
    HUB->skin=livery.picture?livery_place[livery.place]:0;
    block_skin=livery.picture?SKIN_WORD(HUB->skin):0;
    block_style=livery.key[1];
    if(livery.picture) for(int i=0;i<LIVERY_KEYS;i++) LIVERY->held[livery.place][i]=livery.key[i];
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
/* The next tile to mix, or -1 behind the last one. */
static int livery_next(void) {
    while(livery.tile<SKIN_TILES) {
        uint32_t rest=livery.dirty[livery.tile/SKIN_ROW]>>livery.tile%SKIN_ROW;
        if(rest&1) return (int)livery.tile++;
        livery.tile=rest?livery.tile+1:(livery.tile/SKIN_ROW+1)*SKIN_ROW;
    }
    return -1;
}
/* Do one piece of work if it takes less than left, in microseconds. */
static int livery_work(int left) {
    enum { OPEN=1500, TILE=320, SLOPE=350, EMPTY=16, WORD=20 }; /* How long the longest take, and how many tiles without work one can look at. */
    const unsigned below=livery.picture?livery.key[1]|LIGHT_PICTURE:(unsigned)JOB->style; /* The paint that the car will have. */
    SkinMixer *m=&LIVERY->mixer;
    uint32_t *picture=(uint32_t *)(PVR2_VRAM_BASE+livery_place[livery.place]);
    const LiveryFile *file=livery.file+livery.at;
    const char *desk=(const char *)PVR2_VRAM_BASE+livery_desk[livery.at&1];
    int tile=0;
    if((light_mixed[LIGHT_PAINT]^below)&LIGHT_PICTURE && left>=SLOPE && light_prepare(LOOKS,below)) return 1;
    if(livery.wrong) return livery_turn(left);
    if(livery.step==MIX_REST) {
        if(left<TILE) return 0;
        for(int i=0;i<EMPTY && (tile=livery_next())>=0;i++) if(skin_rest(m,(unsigned)tile,picture)) break;
        if(tile>=0) return 1;
        livery.step=livery.at<livery.files?MIX_STICKERS:MIX_WEAR;
        return 1;
    }
    if((livery.step!=MIX_FILES && livery.step!=MIX_STICKERS) || livery.desk[livery.at&1]!=file->file) return 0;
    if(!livery.opened) {
        if(left<OPEN) return 0;
        if(livery.step==MIX_FILES) {
            skin_open(m,(const volatile SkinLayer *)desk,livery_paint(),file->ink,livery_bright());
            livery.tile=0;
        } else {
            sticker_open(&LIVERY->inks,sticker_colors(file->value),livery_bright());
            livery.tile=VINYLS->first[file->place];
            livery.from=file->start;
            livery.line=0;
        }
        livery.opened=1;
        return 1;
    }
    if(livery.step==MIX_FILES) {
        if(left<TILE) return 0;
        for(int i=0;i<EMPTY && (tile=livery_next())>=0;i++)
            if(skin_tile(m,(const volatile SkinLayer *)desk,(unsigned)tile,picture)) break;
        if(tile>=0) return 1;
        livery.tile=0;
        if(++livery.at==livery.layers) livery.step=MIX_REST;
    } else {
        unsigned wide=VINYLS->piece[livery.tile].wide;
        if(left<100+WORD*(int)wide) return 0;
        sticker_put(&LIVERY->inks,(const volatile uint32_t *)(desk+livery.from),
                    picture+VINYLS->piece[livery.tile].at+livery.line*(SKIN_SIDE/2),(int)wide);
        livery.from+=4*wide;
        if(++livery.line<VINYLS->piece[livery.tile].high) return 1;
        livery.line=0;
        if(++livery.tile<VINYLS->first[file->place+1]) return 1;
        if(++livery.at==livery.files) livery.step=MIX_WEAR;
    }
    livery.opened=0;
    return 1;
}
static void livery_idle(uint32_t until) {
    if(JOB->phase) return;
    while(rims_work((int)(until-TIME)) || livery_work((int)(until-TIME)) || pane_work((int)(until-TIME)));
}
