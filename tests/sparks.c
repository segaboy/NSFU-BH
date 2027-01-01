/* SPDX-License-Identifier: Apache-2.0
 * When sparks fly, where they come from, how they move and what the PS1 GPU gets for them. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define NSFU_PACK
#define NSFU_HUB
#define NATIVE_480
#define PS1_GPU_BASE 0u
#define BASE 0u
#include "board.h"
#undef JOB
#undef GP0

static RaceBus bus;
static unsigned stream[4096];
static int count;
#define JOB (&bus)
#define GP0 stream[count++]
static void triangle(unsigned a,unsigned b,unsigned c,unsigned rgb) { GP0=0x20000000|RGB(rgb); GP0=a; GP0=b; GP0=c; }
#define tri triangle
#define looks_back (bus.back)
static int facing(int n) { return looks_back?-n:n; }
#include "driving.h"
static Drive driver;
static int pack_spot[2];
static unsigned lens[2*10240];
#include "depth.h"
static int camera_up(void) { return JOB->lift*2621>>8; }
#define car_flies() 0
/* What the rest of the foreground draws with. The car is hidden here, so it stays out of the list. */
static int mount_x[4],mount_y[4],pipes,car_hidden=1;
enum { LOOK_NEON };
static struct { int neon[1]; } looks;
#define LOOKS (&looks)
#define look_worn 0
static unsigned look_get(int worn,int which) { return (unsigned)(worn+which); }
static unsigned look_glow(const int *neon,int *beat) { return (unsigned)(*neon+*beat); }
/* No tyre smokes here. */
typedef struct { int lateral,distance,speed; } PackCar;
static PackCar pack_cars[1];
enum { PACK_RIVALS=1, solo=0, has_lever=0 };
static int pack_absent(int i) { return i>=0; }
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "smoke.h"
#pragma GCC diagnostic pop
#include "sparks.h"
#include "foreground.h"

enum { FAST=40*256 };
typedef struct { int patches,lines,least,most,sum; } Seen;

/* One picture: two steps of the race, and then the list for the GPU. */
static Seen picture(int steps) {
    Seen seen={0,0,10000,-10000,0};
    while(steps--) { sparks_step(); for(int i=0;i<3;i++) driver.knock[i]=0; }
    count=0;
    foreground_draw();
    int i=1;
    assert(stream[0]==0xe1000200 && stream[count-1]==0xe1000000);
    for(;i<count-1 && stream[i]>>24==0x2e;i+=9,++seen.patches)
        for(int j=1;j<9;j+=2) assert(mag((int16_t)stream[i+j])<1024 && mag((int)stream[i+j]>>16)<512);
    for(;i<count-1;i+=4,++seen.lines) {
        assert(stream[i]>>24==0x20);
        for(int j=1;j<4;j++) {
            int x=(int16_t)stream[i+j], y=(int)stream[i+j]>>16;
            assert(x>=-185 && x<=830 && y>=-12 && y<=498);
        }
        int x=(int16_t)stream[i+1];
        assert(x>=0 && x<640);
        if(x<seen.least) seen.least=x;
        if(x>seen.most) seen.most=x;
        seen.sum+=x;
    }
    assert(i==count-1 && seen.lines<=SPARKS && seen.patches<=2+2*(bus.view==VIEW_BUMPER)); /* Its headlights. */
    return seen;
}
/* The car starts anew at some speed, and touches a wall or none. */
static void begin(int speed,int side) {
    memset(&driver,0,sizeof driver);
    driver.speed=speed; driver.contact=side; driver.scrape=side?DRIVE_SCRAPE:0;
    sparks_restart();
    sparks.pace=speed*34>>8;
}
static int flying(void) {
    int n=0;
    for(int i=0;i<SPARKS;i++) n+=!!spark[i].left;
    return n;
}
/* How many sparks a second beside a wall begins. */
static int rubbing(int speed) {
    int n=0;
    begin(speed,1);
    for(int i=0;i<30;i++) {
        for(int k=0;k<SPARKS;k++) spark[k].left=0;
        sparks_step(); sparks_step();
        n+=flying();
        assert(n==bus.sparks);
    }
    return n;
}
static int burst(int hard,int car) {
    begin(FAST,car?0:1);
    driver.scrape=0;
    driver.knock[0]=hard;
    if(car) driver.knock[1]=hard;
    sparks_step();
    return flying();
}

int main(void) {
    for(int i=0;i<10240;i++) lens[2*i]=400u*16*65536/(unsigned)(3072+i);
    bus.phase=2; bus.camera_x=320; bus.camera_y=207; bus.horizon=207;

    /* None without a wall, up to 15 m/s, or some time after the last touch. */
    begin(FAST,0);
    assert(!picture(2).lines && count==2);
    begin(SPARK_SLOW,1);
    assert(!picture(2).lines && count==2);
    begin(FAST,1);
    driver.scrape=DRIVE_SCRAPE-9;
    assert(!picture(2).lines && count==2);
    /* More of them up to 50 m/s. */
    int few=rubbing(16*256), some=rubbing(30*256), most=rubbing(50*256);
    assert(few>=180 && few<some && some<most && most>=410 && most<=420 && rubbing(90*256)==most);

    /* They come from the side of the wall and fly to the other one: from all of a car that goes along it, or from its nose or its
     * tail. */
    for(int side=-1;side<=1;side+=2) for(int nose=-1;nose<=1;nose++) {
        int ahead=0, behind=0;
        for(int i=0;i<40;i++) {
            begin(FAST,side);
            driver.heading=side*nose*8*256;
            sparks_step();
            assert(flying()>=3);
            for(int k=0;k<SPARKS;k++) if(spark[k].left) {
                assert(spark[k].x*side>=SPARK_SIDE && spark[k].x*side<=SPARK_SIDE+4*DRIVE_CORNER/6);
                assert(spark[k].vx*side<=0 && spark[k].vy>0 && spark[k].y>=250 && spark[k].y<550);
                assert(mag(spark[k].z)<=4*DRIVE_CORNER);
                if(nose) assert(spark[k].z==nose*4*DRIVE_CORNER);
                ahead+=spark[k].z>DRIVE_CORNER; behind+=spark[k].z<-DRIVE_CORNER;
            }
        }
        if(!nose) assert(ahead>5 && behind>5);
    }
    begin(FAST,1);
    Seen right=picture(2);
    assert(right.lines>=1 && right.least>320 && right.patches==2);
    /* Whoever looks back sees that wall on the left. */
    begin(FAST,1);
    bus.back=1;
    Seen left=picture(2);
    assert(left.lines>=1 && left.most<320);
    bus.back=0;

    /* A hit needs 8 m/s, and more than 12 change nothing. A car sends them from where it is. */
    assert(!burst(SPARK_HARD,0) && !burst(SPARK_HARD,1));
    assert(burst(SPARK_HARD+8,0)==16 && burst(10*256,0)==28 && burst(SPARK_CRASH,0)==40 && burst(40*256,0)==40);
    pack_spot[0]=-200; pack_spot[1]=-538;
    assert(burst(SPARK_CRASH,1)==40);
    for(int k=0,to[2]={0,0};k<=SPARKS;k++) {
        if(k==SPARKS) { assert(to[0]>4 && to[1]>4); break; }
        if(!spark[k].left) continue;
        assert(spark[k].x==-800 && spark[k].z==-2152);
        ++to[spark[k].vx>0];
    }

    /* Behind a fast car they fall back, never below the road, and are gone after half a second. When the wall stops the car, they
     * fly on. */
    burst(SPARK_CRASH,0);
    long long first=0, later=0;
    for(int k=0;k<SPARKS;k++) if(spark[k].left) first+=spark[k].z;
    for(int i=0;i<4;i++) picture(0);
    for(int k=0;k<SPARKS;k++) if(spark[k].left) { later+=spark[k].z; assert(spark[k].y>=0); }
    assert(later<first-40*1024);
    for(int i=0;i<SPARK_LIFE;i++) { picture(0); for(int k=0;k<SPARKS;k++) assert(!spark[k].left || spark[k].y>=0); }
    assert(!flying() && count==2 && bus.sparks==40);
    burst(SPARK_CRASH,0);
    first=later=0;
    for(int k=0;k<SPARKS;k++) if(spark[k].left) first+=spark[k].z;
    driver.speed=0;
    for(int i=0;i<4;i++) picture(0);
    for(int k=0;k<SPARKS;k++) if(spark[k].left) later+=spark[k].z;
    assert(later>first+40*1024);

    /* In a pause they hang in the air, and a new race begins without any. */
    begin(FAST,1);
    for(int i=0;i<6;i++) picture(2);
    driver.scrape=0;
    bus.phase=3;
    static unsigned held[4096];
    assert(picture(0).lines>5);
    memcpy(held,stream,sizeof held);
    int words=count;
    for(int i=0;i<3;i++) { picture(0); assert(count==words && !memcmp(held,stream,sizeof(unsigned)*(size_t)words)); }
    bus.phase=2;
    picture(0);
    assert(count!=words || memcmp(held,stream,sizeof(unsigned)*(size_t)words));
    sparks_restart();
    assert(!picture(0).lines && count==2 && !bus.sparks);

    /* Whatever happens, every number fits. */
    unsigned seed=7;
#define DICE(n) ((int)((seed=1664525u*seed+1013904223u)>>16)%(n))
    int full=0;
    for(int i=0;i<60000;i++) {
        if(!(i&31)) {
            driver.contact=DICE(3)-1; driver.speed=DICE(126*256)-30*256; driver.heading=DICE(360*256)-180*256;
            bus.view=DICE(VIEWS); bus.back=!DICE(6); bus.camera_z=DICE(1800)-300;
            bus.camera_x=160+DICE(320); bus.camera_y=170+DICE(70);
            for(int k=0;k<2;k++) pack_spot[k]=DICE(1200)-600;
        }
        driver.scrape=DICE(DRIVE_SCRAPE+1);
        if(!DICE(9)) driver.knock[0]=DICE(60*256);
        if(!DICE(3)) driver.knock[1]=driver.knock[0];
        int lines=picture(1+DICE(2)).lines;
        if(lines>full) full=lines;
    }
    assert(full>SPARKS*3/4);
    puts("ok");
    return 0;
}
