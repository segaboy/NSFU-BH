/* SPDX-License-Identifier: Apache-2.0
 * The player's car in blocks: its body, and ten parts that the garage can
 * exchange one by one. scripts/shapes.py packs them. Each block has points,
 * strips of triangles over them and a texture of its own.
 * Nothing in here touches the board, so tests/shape.c runs it on a PC too.
 * That test includes optics.h before, like chase.h.
 * The memory of the PVR2 only takes whole words. A volatile word stays one. */
#pragma once
#include <stdint.h>

enum { BLOCK_BODY, BLOCK_FRONT, BLOCK_REAR, BLOCK_SKIRTS, BLOCK_HOOD, BLOCK_SCOOP, BLOCK_SPOILER, BLOCK_HEADLIGHTS,
       BLOCK_TAILLIGHTS, BLOCK_RIMS, BLOCK_EXHAUST, BLOCKS };
#define SHAPE_MAGIC 0x3242434eu    /* NCB2 */
enum { SHAPE_USES=8, SHAPE_POINTS=1024 };
/* A block has two lists of points. The first one is for a race, and the second
 * one has all details for the showroom. Where two numbers share a word, the
 * lower one is for the race. Its triangles come first among all of them.
 * Behind the head and the spots, each list has the places of its points and
 * then a word for each of their uses: a record of the list of triangles in
 * the upper 12 bits, and in the lower 15 bits how the light falls on it.
 * The paint is the first of the triangles for the race and the last of the
 * others. With vinyls it shows a picture for the whole car, see skin.h. */
typedef struct {
    volatile uint32_t magic, points, records;
    uint32_t spots;                /* Places in front of the points. */
    uint32_t list, texture;        /* In bytes from the start of the block. */
    uint32_t surface;              /* The TSP word, with the size of the texture. */
    uint32_t stride;               /* From one copy of the list to the next. */
    int32_t pipe[2][3];            /* Where a rear bumper has its exhausts. */
    uint32_t pipes;                /* How many of them. */
    volatile uint32_t copies;      /* How many lists an exhaust has. Bits 16 and 17 say which windows have a sticker at the end
                                    * of the texture, see sticker.h, and bit 18 that the shares of shares.h follow it. */
    volatile uint32_t uses[SHAPE_USES]; /* Points with one use, then the ones with two and so on. */
    volatile uint32_t painted;     /* Records of the paint for the race, and above bit 16 the others. */
    uint32_t skin;                 /* Where the paint has its places on the picture for the whole car. */
} Shape;
_Static_assert(sizeof(Shape)==104,"layout of a block");

/* Lengths are Q10 metres, places on the screen sixteenths of a pixel. */
typedef struct {
    int cs, sn;                    /* How far the car is turned away from the lens, in Q14. */
    int x, y;                      /* Where the lens points. */
    int away, eye;                 /* From the lens to the middle of the car, and down to the road below it. */
    int tilt, roll;                /* Q14. Only small ones look right, and only in a race. */
    int zoom;                      /* 256 is the lens of a race. Only the camera at a jump has another one there. */
    int phase;                     /* How far the light goes around it, in 128 steps. */
    int all;                       /* Which of the points, and through which lens. See below. */
    int aside, far;                /* Only in a race: how far to the right of the axis of the lens the car is, and how often its
                                    * distance is halved, since the table of the lens ends at 13 m. */
} Pose;
enum { SHOW_CHASE,                 /* What the camera behind the car sees in a race. */
       SHOW_ROOM,                  /* Everything, through the lens of the showroom. */
       SHOW_ROUND,                 /* Everything in a race, for the camera in front of the car. */
       SHOW_COVER };               /* Everything on the cover of a magazine. See shape_aim(). */

/* Where a point shows, and its row in the table of the lens. */
static inline int shape_look(const Pose *p,int x,int y,int z,int *sx,int *sy) {
    int side=(p->aside+((p->sn*x-p->cs*y)>>14))*p->zoom>>8, down=(p->eye-z-((p->tilt*x+p->roll*y)>>14))*p->zoom>>8;
    int row=bound((p->away+((p->cs*x+p->sn*y)>>14))>>p->far,3072,13311)-3072;
    int scale=(int)lens[2*row]>>p->far;
    *sx=p->x+((side*scale)>>16);
    *sy=p->y+((down*scale)>>16);
    return row;
}
/* Where the points of a block show: x and y in pixels and one over the depth, as the PVR2 takes them. The lens
 * of a race does not zoom, and the car in the showroom stands level, so each leaves out what it does not need.
 * The close lens takes how far a point is to the side in quarters of the usual unit. A car far away looks like one of half the size
 * at half the distance, and so on. */
enum { LENS_RACE, LENS_ROOM, LENS_FAR };
__attribute__((always_inline))
static inline void shape_place(const int32_t *at,unsigned count,uint32_t *out,const Pose *p,int away,int aside,int eye,int kind) {
    enum { ROWS=10240, LOW=7680 };
    const int cs=p->cs, sn=p->sn, tilt=p->tilt, roll=p->roll, zoom=p->zoom, left=p->x, top=p->y, far=p->far, room=kind==LENS_ROOM;
    if(!room) aside>>=2;
    for(;count;count--) {
        const int x=at[0], y=at[1], z=at[2];
        at+=3;
        const int side=aside+((sn*x-cs*y)>>(room?12:14)), down=eye-z-(room?0:(tilt*x+roll*y)>>14);
        int row=away+((cs*x+sn*y)>>14);
        if(kind==LENS_FAR) row=((row+3072)>>far)-3072;
        if(__builtin_expect((unsigned)row>=ROWS,0)) row=row<0?0:ROWS-1;
        const unsigned *d=lens+2*row;
        const int scale=room?(int)d[0]*zoom>>10:kind==LENS_FAR?((int)d[0]>>far)*zoom>>8:(int)d[0];
        const uint32_t depth=kind==LENS_FAR?d[1]-((unsigned)far<<23):d[1];
        int sx=left+((side*scale)>>16), sy=top+((down*scale)>>(room?14:16));
        if(__builtin_expect((unsigned)sx>=ROWS,0)) sx=sx<0?0:ROWS-1;
        if(__builtin_expect((unsigned)sy>=LOW,0)) sy=sy<0?0:LOW-1;
        out[0]=pixels[sx]; out[1]=pixels[sy]; out[2]=depth;
        out+=3;
    }
}
/* The same for the cover of a magazine, whose camera may stand anywhere and lean. The six numbers of the pose from cs to eye are twelve
 * of 16 bits there. They say how far a point is to the right, down and ahead of the lens: for each of these its three parts in Q12, and
 * Q10 metres that are added. Nothing moves on a cover, so this is only done once. It also knows places outside the screen. */
static inline uint32_t shape_pixel(int v) {
    const uint32_t sign=v<0?0x80000000u:0;
    if(v<0) v=-v;
    return sign|(v<10240?pixels[v]:pixels[bound(v>>2,0,10239)]+(2u<<23));
}
__attribute__((noinline))
static void shape_aim(const int32_t *at,unsigned count,uint32_t *out,const Pose *p,const int32_t *shift) {
    enum { ROWS=10240 };
    const int *word=&p->cs;
    int m[12];
    for(int i=0;i<12;i++) m[i]=(int16_t)(word[i>>1]>>((i&1)<<4));
    for(;count;count--,at+=3,out+=3) {
        const int x=at[0]+shift[0], y=at[1]+shift[1], z=at[2]+shift[2];
        const int side=((m[0]*x+m[1]*y+m[2]*z)>>12)+m[3], down=((m[4]*x+m[5]*y+m[6]*z)>>12)+m[7], ahead=((m[8]*x+m[9]*y+m[10]*z)>>12)+m[11];
        /* Behind the last row of the lens a car looks like one of half the size at half the distance. */
        const int twice=ahead>=3072+ROWS;
        const unsigned *d=lens+2*bound((ahead>>twice)-3072,0,ROWS-1);
        const int scale=(int)d[0]>>twice;
        out[0]=shape_pixel(320*16+((side*scale)>>16));
        out[1]=shape_pixel(240*16+((down*scale)>>16));
        out[2]=d[1]-((unsigned)twice<<23);
    }
}
/* Give the records of some points their place, and the lit ones their light. All of these points have as many uses. */
__attribute__((always_inline))
static inline const uint32_t *shape_light(uint32_t *list,unsigned turn,const uint32_t **place,const uint32_t *use,unsigned count,int uses,int lit) {
    const uint32_t *at=*place;
    for(;count;count--) {
        const uint32_t x=at[0], y=at[1], depth=at[2];
        at+=3;
        for(int i=0;i<uses;i++) {
            const uint32_t word=*use++;
            uint32_t *v=(uint32_t *)((char *)list+(word>>15));
            v[1]=x; v[2]=y; v[3]=depth;
            if(lit) {
                const unsigned *tint=(const unsigned *)((const char *)finish_lut+((word+turn)<<1&0xfff8));
                v[6]=tint[0]; v[7]=tint[1];
            }
        }
    }
    *place=at;
    return use;
}
/* The same for all points of a block. The number of uses is a constant in each of these loops, so nothing counts them. */
__attribute__((always_inline))
static inline void shape_lights(const Shape *b,uint32_t *list,unsigned turn,const uint32_t *place,const uint32_t *use,int fold,int lit) {
    use=shape_light(list,turn,&place,use,b->uses[0]<<fold>>16,1,lit);
    use=shape_light(list,turn,&place,use,b->uses[1]<<fold>>16,2,lit);
    use=shape_light(list,turn,&place,use,b->uses[2]<<fold>>16,3,lit);
    use=shape_light(list,turn,&place,use,b->uses[3]<<fold>>16,4,lit);
    use=shape_light(list,turn,&place,use,b->uses[4]<<fold>>16,5,lit);
    use=shape_light(list,turn,&place,use,b->uses[5]<<fold>>16,6,lit);
    use=shape_light(list,turn,&place,use,b->uses[6]<<fold>>16,7,lit);
    shape_light(list,turn,&place,use,b->uses[7]<<fold>>16,8,lit);
}
/* Write a block into its list of triangles. shift moves it, as an exhaust to its place at the bumper. This is
 * where most of the time for the car goes: 7 us for a point and 1.9 us for each of its uses. So its loops are
 * compiled for each case, and in a function of their own, where they have more registers. A block that is not lit
 * keeps its light from the picture before, and a use takes 0.8 us. */
__attribute__((noinline))
static void shape_draw(const Shape *b,uint32_t *list,const Pose *p,const int32_t *shift,int lit) {
    static uint32_t places[3*SHAPE_POINTS];
    const int fold=p->all?0:16;
    const uint32_t points=b->points, records=b->records;
    const unsigned count=points<<fold>>16, turn=(unsigned)p->phase;
    const int32_t *at=(const int32_t *)(b+1)+3*b->spots;
    const int away=p->away-3072+((p->cs*shift[0]+p->sn*shift[1])>>14), aside=4*p->aside+((p->sn*shift[0]-p->cs*shift[1])>>12);
    const int eye=p->eye-shift[2]-((p->tilt*shift[0]+p->roll*shift[1])>>14);
    if(p->all) at+=3*(points&65535)+(records&65535);
    if(p->all==SHOW_COVER) shape_aim(at,count,places,p,shift);
    else if(p->all==SHOW_ROOM) shape_place(at,count,places,p,away,aside,eye,LENS_ROOM);
    else if(p->far || p->zoom!=256) shape_place(at,count,places,p,away,aside,eye,LENS_FAR);
    else shape_place(at,count,places,p,away,aside,eye,LENS_RACE);
    const uint32_t *use=(const uint32_t *)at+3*count;
    if(lit) shape_lights(b,list,turn,places,use,fold,1);
    else shape_lights(b,list,turn,places,use,fold,0);
}
/* Exchange the places of the paint on the texture of the block with the ones on the picture for the whole car. */
static inline void shape_swap(const Shape *b,uint32_t *list) {
    const uint32_t painted=b->painted, near=painted&65535, far=painted>>16;
    uint32_t *other=(uint32_t *)((char *)b+b->skin), *v=list+4;
    for(uint32_t i=0;i<near+far;i++,v+=8,other+=2) {
        if(i==near) v=list+8*((b->records>>16)-far)+4;
        const uint32_t x=v[0], y=v[1], u=other[0], w=other[1];
        v[0]=u; v[1]=w;
        other[0]=x; other[1]=y;
    }
}
/* The pixel of one of the places in front of the points. */
static inline void shape_spot(const int32_t *place,const Pose *p,int *x,int *y) {
    int sx, sy;
    shape_look(p,place[0],place[1],place[2],&sx,&sy);
    *x=(sx+8)>>4;
    *y=(sy+8)>>4;
}

/* The quarter of a sine in Q14, and a full circle in Q16. */
static inline int shape_sine(unsigned angle) {
    static const short quarter[]={
        0,804,1606,2404,3196,3981,4756,5520,6270,7005,7723,8423,9102,9760,10394,11003,11585,
        12140,12665,13160,13623,14053,14449,14811,15137,15426,15679,15893,16069,16207,16305,16364,16384,16364};
    int at=(int)(angle&0x3fff), row;
    if(angle&0x4000) at=0x4000-at;
    row=at>>9;
    row=quarter[row]+((quarter[row+1]-quarter[row])*(at&511)>>9);
    return angle&0x8000?-row:row;
}
