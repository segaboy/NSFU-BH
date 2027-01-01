/* SPDX-License-Identifier: Apache-2.0
 * The showroom behind the car on the garage pages of board v22. The PVR2
 * shows a picture of it from the disc, in the place of the sky. On that the
 * PS1 GPU draws the round plate with the car's shadow and its neon light. The
 * plate turns, the camera stays. JOB->room is the camera plus one. Behind
 * these come the covers of the magazines, which have no plate. */
#pragma once

enum { ROOM_ASIDE, ROOM_CLOSE, ROOM_ABOVE, ROOMS };
/* The middle of the plate and the horizon in pixels, how far away it is and how high the lens in Q10 metres,
 * and the zoom in 256ths. scripts/showroom.py draws a picture for each of them. */
typedef struct { short x, y, away, eye, zoom; } RoomCamera;
static const RoomCamera room_camera[ROOMS]={{450,232,6758,1587,256},{320,132,7680,1280,544},{320,-30,7680,2662,480}};
static unsigned room_angle;        /* How far the plate is turned, 65536 to the circle. At zero one sees the car from behind. */
static int room_speed;             /* How far it turns with every picture. */
static const uint32_t *room_shot;  /* The camera of a cover: six words for shape_aim(), and from where the light comes. */

#ifdef NSFU_HUB
/* The player finds the car seen from the front and a side. */
static void room_enter(void) { room_angle=38000; room_speed=64; }
/* Show one side of the car, or slowly all of them without a wish. */
static void room_turn(int side) {
    static unsigned sway;
    int want=64;
    if(side>=0) {
        sway+=300;
        want=bound((int16_t)(side+(shape_sine(sway)>>4)-(int)room_angle)*26>>8,-1500,1500);
    }
    room_speed+=bound(want-room_speed,-150,150);
    room_angle+=(unsigned)room_speed;
}
#endif

static void room_pose(Pose *p) {
    const RoomCamera *c=room_camera+JOB->room-1;
    p->aside=p->far=0;
    if(JOB->room>ROOMS) {
        int *word=&p->cs;
        for(int i=0;i<6;i++) word[i]=(int)room_shot[i];
        p->tilt=p->roll=0; p->zoom=256;
        p->phase=(int)room_shot[6];
        p->all=SHOW_COVER;
        return;
    }
    p->cs=shape_sine(room_angle+0x4000); p->sn=shape_sine(room_angle);
    p->x=c->x*16; p->y=c->y*16; p->away=c->away; p->eye=c->eye; p->zoom=c->zoom;
    p->tilt=p->roll=0;
    p->phase=room_angle>>9&127;
    p->all=SHOW_ROOM;
}
/* A place on the plate, as the PS1 GPU takes it: how far to the right of its middle and behind it, in Q10 metres. */
static unsigned room_spot(const RoomCamera *c,int right,int back) {
    int row=bound(c->away+back,3072,13311)-3072, scale=(int)(lens[2*row]*(unsigned)c->zoom>>8);
    return rawxy(c->x+((right*scale)>>20),c->y+((c->eye*scale)>>20));
}
/* A soft patch on the road below the car, which turns with it. It is as in foreground.h: page 0xda takes light
 * away and 0xba adds some. x points to the car's nose and y to its left. */
static void room_patch(const Pose *p,int x,int y,int along,int across,unsigned rgb,unsigned page) {
    const RoomCamera *c=room_camera+JOB->room-1;
    GP0=0x2e000000|RGB(rgb);
    for(int i=0;i<4;i++) {
        int px=x+(i&1?along:-along), py=y+(i&2?across:-across);
        GP0=room_spot(c,(p->sn*px-p->cs*py)>>14,(p->cs*px+p->sn*py)>>14);
        GP0=(i==0?504u<<22:i==1?page<<16:0)|(i&2?127u<<8:0)|(i&1?127u:0);
    }
}
static void room_draw(void) {
    enum { RINGS=8, SIDES=32, RADIUS=2765 };
    static const uint8_t shade[RINGS]={5,4,4,3,3,2,2,1};
    static uint32_t rim[RINGS][SIDES];
    static int drawn;
    const RoomCamera *c=room_camera+JOB->room-1;
    Pose p;
    if(JOB->room>ROOMS) return;
    room_pose(&p);
    if(drawn!=JOB->room) {
        drawn=JOB->room;
        for(int i=0;i<RINGS;i++) for(int j=0;j<SIDES;j++) {
            unsigned angle=(unsigned)j*(65536/SIDES);
            int radius=(RINGS-i)*RADIUS/RINGS;
            rim[i][j]=room_spot(c,(radius*shape_sine(angle))>>14,(radius*shape_sine(angle+0x4000))>>14);
        }
    }
    for(int i=0;i<RINGS;i++) {
        unsigned v=shade[i]*8u;
        const uint32_t *at=rim[i];
        for(int j=0;j<SIDES/2-1;j++) quad(at[j],at[SIDES-1-j],at[j+1],at[SIDES-2-j],v<<16|v<<8|(v+8));
    }
    /* Marks near the rim show that it turns. */
    for(unsigned i=0;i<12;i++) {
        unsigned angle=room_angle+i*(65536/12);
        int s=shape_sine(angle), k=shape_sine(angle+0x4000);
        unsigned a=room_spot(c,(2440*s-14*k)>>14,(2440*k+14*s)>>14), b=room_spot(c,(2440*s+14*k)>>14,(2440*k-14*s)>>14);
        unsigned d=room_spot(c,(2640*s-14*k)>>14,(2640*k+14*s)>>14), e=room_spot(c,(2640*s+14*k)>>14,(2640*k-14*s)>>14);
        quad(a,b,d,e,i%3?0x505868:0x2fb8d0);
    }
    if(car_hidden) return;
    GP0=0xe1000200;
    room_patch(&p,0,0,2660,1380,0x606060,0xda);
    room_patch(&p,0,0,2350,1080,0x606060,0xda);
    unsigned light=look_get(look_worn,LOOK_NEON);
    if(light) {
        static int beat;
        unsigned rgb=look_glow(LOOKS->neon+light-1,&beat);
        for(int side=-1;side<=1;side+=2) {
            room_patch(&p,0,side*860,2500,900,rgb,0xba);
            room_patch(&p,side*2050,0,800,1300,rgb,0xba);
        }
    }
    GP0=0xe1000000;
}
