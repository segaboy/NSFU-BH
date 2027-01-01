/* SPDX-License-Identifier: Apache-2.0
 * Smoke of the player's tyres, the bang in the exhaust when the engine turns up again, and the nitrous that the player lets off
 * before the start. When there is any follows the PC game as re-nfsu reads it in engine/fx/car_effects.cpp: a tyre smokes once
 * it slides at more than 5 m/s, and more of it the longer it does. How much that is, its way and its looks are the port's own.
 *
 * A cloud stands over the road, and the car leaves it behind. foreground.h adds all of them to the street, below the cars. Those
 * between the car and the lens lie on the car as well: chase.h draws them there once more, full of holes and half clear. */
#pragma once

enum {
    CLOUDS=36,                           /* So many at once. */
    SMOKE_SLIP=5*256, SMOKE_MOST=40*256, /* A tyre begins to smoke, and smokes most, in Q8 m/s. */
    SMOKE_REAR=-1330, SMOKE_FRONT=1380,  /* The axles from the middle of the car, and its wheels, in Q10 metres. */
    SMOKE_WHEEL=800,
    SMOKE_BEHIND=-1200,                  /* What is farther back than that lies between the car and the lens. */
    SMOKE_THIN=2600,                     /* Nobody sees a cloud of less than that. */
    BANG=5                               /* Pictures with a flame in the exhaust. */
};
/* To the right of the middle of the road, above it and along it in Q10 metres, and how far it goes until the next picture. Half
 * its width and how much of that it gains, and how thick it is in Q16. It loses a share of that in every picture. */
typedef struct { int x,y,z, vx,vy,vz, size,grow, thick; short fade,jet; } Cloud;
static Cloud cloud[CLOUDS];
/* What of a cloud lies on the car: its corner, its last column and row from there, and which picture. */
static struct { short x,y,size,look; } veil[CLOUDS];
static struct {
    int next, due, slid;  /* The next place in the list, a part of a cloud in Q8, and for how many steps the tyres slide. */
    int level, front;     /* How much they smoke now, up to 255, and whether the front wheels do. */
    int jet, rival, veils;
    int armed, gear;      /* The engine has turned slowly since the last bang, and its gear in the last step. */
    int bang, flame;      /* For so many pictures yet there is a flame of this size. */
    unsigned seed;
} smoke;

static void smoke_restart(void) {
    for(int i=0;i<CLOUDS;i++) cloud[i].thick=0;
    smoke.due=smoke.slid=smoke.level=smoke.jet=smoke.veils=smoke.armed=smoke.gear=smoke.bang=0;
    JOB->smoke=JOB->bangs=JOB->jets=0;
}
static int smoke_dice(int sides) {
    smoke.seed=1664525u*smoke.seed+1013904223u;
    return (int)((smoke.seed>>16)*(unsigned)sides>>16);
}
/* How fast the tyres slide over the road, in Q8 m/s: to the side, and along the car where the hand brake holds them, where they
 * turn on the spot at the start, and where power or the brakes take their grip. */
static int smoke_slip(int gas,int brake) {
    const int v=driver.speed;
    int side=((v>>4)*(mag(driver.slip_angle)>>4)*1144)>>16, along=0;
    smoke.front=0;
    if(driver.hand) along=v;
    else if(gas && driver.gear<2 && v<8*256) {
        along=13*256-(3*v>>1);
        smoke.front=NSFU_DRIVE_REAR<128;
    }
    else if(brake && v>10*256) along=(v-10*256)>>2;
    if(v>SMOKE_SLIP && along<8*driver.loose) along=8*driver.loose;
    return side>along?side+(along>>1):along+(side>>1);
}
/* The PC game has one bang for each time that the engine comes up from half of its range to three quarters, from the second gear
 * on, and a larger one in a higher gear. Its automatic gearbox waits for slow revs before it changes down. That of the port does
 * not, so such a change counts for them. */
static void smoke_exhaust(int gas) {
#ifdef NSFU_GEARS
    const int gear=bound(JOB->gear,1,NSFU_GEARS), range=NSFU_REDLINE-NSFU_IDLE;
    int revs=(mag(driver.speed)*drive_spin_q5[gear-1]+4096)>>13;
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG) revs=drag.rpm;
#endif
    if((gear>1 && 2*revs<=range) || (gear<smoke.gear && !has_lever)) smoke.armed=1;
    smoke.gear=gear;
    if(smoke.armed && gas && gear>1 && 4*revs>=3*range) {
        smoke.armed=0; smoke.bang=BANG; smoke.flame=bound(2*gear,0,7);
        ++JOB->bangs;
    }
#else
    (void)gas; /* A car without gears has no engine of its own either. */
#endif
}
/* The flame of the nitrous, or that of the bang. */
static int exhaust_flame(void) {
    const int bang=smoke.bang?smoke.flame-(BANG-smoke.bang):0;
    return JOB->flame>bang?JOB->flame:bang;
}
/* Behind every step of a race. */
static void smoke_step(int gas,int brake,int nitro) {
    if(driver.cooldown>=117) for(int i=0;i<CLOUDS;i++) cloud[i].thick=0; /* Elsewhere on the road. */
    smoke.jet=nitro && driver.countdown && !solo;
    smoke.level=0;
    if(driver.countdown || driver.finish || driver.speed<0) { smoke.slid=0; return; }
    smoke_exhaust(gas);
    const int slip=smoke_slip(gas,brake);
    if(slip<=SMOKE_SLIP) { smoke.slid=0; return; }
    if(++smoke.slid<9) return;
    const int more=smoke.slid<42?1:smoke.slid<120?2:smoke.slid<240?3:4; /* After 0.15, 0.7, 2 and 4 seconds. */
    smoke.level=1+((bound(slip,0,SMOKE_MOST)-SMOKE_SLIP)*7*more>>10);
}
static Cloud *cloud_new(int x,int y,int z,int thick) {
    Cloud *c=cloud+smoke.next;
    if(++smoke.next==CLOUDS) smoke.next=0;
    c->x=x; c->y=y; c->z=z; c->thick=thick;
    ++JOB->smoke;
    return c;
}
/* Behind both wheels of an axle that lies so far ahead of the middle of a car. */
static void smoke_axle(int left,int on,int along,int angle,int thick,int fade,int aside,int pace) {
    for(int side=-1;side<=1;side+=2) {
        const int across=side*SMOKE_WHEEL;
        Cloud *c=cloud_new(4*left+across+(along*angle>>14)+smoke_dice(120)-60, 140,
                           4*on+along-(across*angle>>14)+smoke_dice(200)-100, thick<<8);
        c->vx=aside+side*smoke_dice(18)-6; c->vy=8+smoke_dice(9); c->vz=pace-smoke_dice(40);
        c->size=190+smoke_dice(100); c->grow=44+smoke_dice(20)+(smoke.level>>3); c->fade=fade; c->jet=0;
    }
}
/* Before every picture. A fast car leaves more clouds than a slow one. */
static void smoke_make(void) {
    if(smoke.jet) {
        /* Out of the hood, up and to both sides. */
        for(int side=-1;side<=1;side+=2) {
            Cloud *c=cloud_new(4*driver.lateral+side*560,980,4*driver.distance+900,0xc000);
            c->vx=side*(56+smoke_dice(44)); c->vy=200+smoke_dice(80); c->vz=-12-smoke_dice(24);
            c->size=140; c->grow=60+smoke_dice(24); c->fade=3; c->jet=1;
        }
        ++JOB->jets;
    }
    /* The rivals ahead set off with their wheels turning on the spot, one after the other in the list. */
    if(driver.ticks<120 && !driver.countdown) {
        if(++smoke.rival>=PACK_RIVALS) smoke.rival=0;
        const PackCar *c=pack_cars+smoke.rival;
        if(!pack_absent(smoke.rival) && c->speed>0 && c->speed<9*256) smoke_axle(c->lateral,c->distance,SMOKE_REAR,0,72,4,0,0);
    }
    if(!smoke.level) { smoke.due=192; return; }
    smoke.due+=72+(bound(driver.speed,0,30*256)*6>>8);
    if(smoke.due<256) return;
    smoke.due-=256;
    const int slow=driver.speed<8*256;
    smoke_axle(driver.lateral,driver.distance,smoke.front?SMOKE_FRONT:SMOKE_REAR,driver.heading*286>>8,
               bound((slow?76:100)+3*smoke.level,0,255),slow?5:4,driver.side_speed*34*3>>11,driver.speed*34*3>>11);
}
/* On to the next picture. The air takes an eighth of its speed. */
static void smoke_move(Cloud *c) {
    c->x+=c->vx; c->y+=c->vy; c->z+=c->vz;
    c->vx-=c->vx>>3; c->vz-=c->vz>>3;
    if(c->vy>9) c->vy-=c->vy>>3;
    c->size+=c->grow;
    c->thick-=c->thick>>c->fade;
}
/* The clouds that lie on the car go to the end of the list of the VDP1. visuals.py has six pictures of them: two clouds, each in three
 * densities. The first two need every other pixel only. One table has the light for all, brighter at the top and red while the tail
 * lamps burn. */
static volatile uint32_t *veil_draw(volatile uint32_t *list,volatile uint32_t *shades) {
    const unsigned red=JOB->keys&2?4:0;
    if(!smoke.veils) return list;
    shades[0]=(0x4a52+red)*0x10001u; shades[1]=(0x3def+red)*0x10001u;
    for(int i=0;i<smoke.veils;i++,list+=8) {
        const int x=veil[i].x-64, y=veil[i].y-224, last=veil[i].size, look=veil[i].look;
        list[0]=1; list[1]=look<4?0x1af:0xaf; list[2]=(0xe000u+0x400u*(unsigned)look)|((64*32+64)<<16);
        list[3]=rawxy(x,y); list[5]=rawxy(x+last,y+last); list[7]=0x600>>3;
    }
    return list;
}
