/* SPDX-License-Identifier: Apache-2.0
 * When tyres smoke and the exhaust bangs, where the clouds are, and what the PS1 GPU and the VDP1 get for them. */
#include <assert.h>
#include <math.h>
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

/* A made-up car with five gears. FRONT_DRIVE gives it the other driven axle. */
#define NSFU_GEARS 5
#define NSFU_IDLE 1000
#define NSFU_REDLINE 8000
#define NSFU_DRAG_Q20 250
#define NSFU_RPM_SCALE 2100
#define NSFU_NITRO_SCALE 2300
#define NSFU_STEER_Q8 256
static const int drive_spin_q5[]={12800,8000,5600,4000,3200};
static const int drive_shift_kmh[]={70,110,155,210,1024};
static const int drive_nitro_q8[]={800,700,600,500,400};
#define FLAT(x) x,x,x,x,x,x,x,x,x
static const int drive_force_q8[]={FLAT(2450),FLAT(2150),FLAT(1800),FLAT(1500),FLAT(1300)};
#include "driving.h"
#ifdef FRONT_DRIVE
#undef NSFU_DRIVE_REAR
#define NSFU_DRIVE_REAR 0
#endif
static Drive driver;
enum { PACK_RIVALS=3 };
typedef struct { int lateral,distance,speed; } PackCar;
static PackCar pack_cars[PACK_RIVALS];
static int absent[PACK_RIVALS];
static int pack_absent(int i) { return absent[i]; }
static int pack_spot[2], solo, has_lever;
static unsigned lens[2*10240];
#include "depth.h"
static int camera_up(void) { return JOB->lift*2621>>8; }
#define car_flies() 0
/* What the rest of the foreground draws with. */
static int mount_x[4],mount_y[4],pipes,car_hidden;
enum { LOOK_NEON };
static struct { int neon[1]; } looks;
#define LOOKS (&looks)
#define look_worn 0
static unsigned look_get(int worn,int which) { return (unsigned)(worn+which); }
static unsigned look_glow(const int *neon,int *beat) { return (unsigned)(*neon+*beat); }
#include "sparks.h"
#include "smoke.h"
#include "foreground.h"

enum { MS=256, GAS=1, BRAKE=2 };

/* A car in the middle of a race that goes straight on in its third gear. */
static void begin(int speed) {
    memset(&driver,0,sizeof driver);
    memset(pack_cars,0,sizeof pack_cars);
    for(int i=0;i<PACK_RIVALS;i++) absent[i]=1;
    driver.speed=speed*MS; driver.ticks=1000;
    driver.gear=bus.gear=3; bus.keys=bus.flame=bus.back=bus.room=0; bus.phase=2;
    solo=has_lever=car_hidden=0;
    memset(cloud,0,sizeof cloud);
    sparks_restart();
    smoke_restart();
    assert(!bus.smoke && !bus.bangs && !bus.jets && !smoke.veils);
}
static int steps(int n,int keys) {
    bus.keys=keys;
    while(n--) { smoke_step(keys&GAS,keys&BRAKE,keys&128); sparks_step(); }
    assert(smoke.level>=0 && smoke.level<256);
    return smoke.level;
}
static void slide(int speed,int degrees) { begin(speed); driver.slip_angle=degrees*256; }

static void rules(void) {
    /* No smoke without a slide. Sideways it begins between 5 and 5.3 m/s, on both sides alike. */
    begin(60);
    assert(!steps(300,GAS));
    for(int side=-1;side<=1;side+=2) {
        slide(30,9*side); assert(!steps(300,GAS));
        slide(30,10*side); assert(steps(300,GAS));
    }
    /* More of it after 0.15, 0.7, 2 and 4 seconds, and none at once when the tyres have grip for one step. */
    slide(40,30);
    int first, second, third, most;
    assert(!steps(8,GAS));
    first=steps(1,GAS); assert(first>0 && steps(32,GAS)==first);
    second=steps(1,GAS); assert(second>first && steps(77,GAS)==second);
    third=steps(1,GAS); assert(third>second && steps(119,GAS)==third);
    most=steps(1,GAS); assert(most>third && steps(1000,GAS)==most);
    driver.slip_angle=0; assert(!steps(1,GAS));
    driver.slip_angle=30*256; assert(!steps(8,GAS) && steps(1,GAS)==first);
    /* A faster slide smokes more, up to 40 m/s. */
    slide(60,30); int faster=steps(9,GAS);
    slide(90,60); int fastest=steps(9,GAS);
    slide(120,60); assert(faster>first && fastest>faster && steps(9,GAS)==fastest);

    /* The hand brake holds the wheels. */
    begin(20); driver.hand=1; assert(steps(9,0) && !smoke.front);
    begin(4); driver.hand=1; assert(!steps(300,0));
    /* At the start the driven wheels turn on the spot: in the first gear, with the pedal down, until the car has the speed. */
    begin(0); driver.gear=1; assert(steps(9,GAS) && smoke.front==(NSFU_DRIVE_REAR<128));
    begin(0); driver.gear=1; assert(!steps(300,0));
    begin(0); driver.gear=2; assert(!steps(300,GAS));
    begin(8); driver.gear=1; assert(!steps(300,GAS));
    /* The brakes hold the tyres at high speed only, and power slides them. */
    begin(40); assert(steps(9,BRAKE));
    begin(28); assert(!steps(300,BRAKE));
    begin(30); driver.loose=180; assert(steps(9,GAS));
    begin(30); driver.loose=140; assert(!steps(300,GAS));
    /* None before GO, behind the finish or backwards. */
    slide(40,30); driver.countdown=1; assert(!steps(300,GAS));
    slide(40,30); driver.finish=1; assert(!steps(300,GAS));
    slide(-40,30); assert(!steps(300,GAS));
}

/* The speed at which the engine turns so fast in a gear. */
static int turns(int gear,int rpm) { bus.gear=driver.gear=gear; driver.speed=(rpm*8192+4096)/drive_spin_q5[gear-1]; return rpm; }
static int bangs(int keys) { int before=bus.bangs; steps(1,keys); return bus.bangs-before; }

static void exhaust(void) {
    /* Half of the range is 3,500 turns here, and three quarters are 5,250. */
    for(int gear=2;gear<=NSFU_GEARS;gear++) {
        begin(0);
        turns(gear,5400); assert(!bangs(GAS)); /* It has not turned slowly yet. */
        turns(gear,3300); assert(!bangs(GAS));
        turns(gear,5100); assert(!bangs(GAS));
        turns(gear,5400); assert(!bangs(0)); /* Only with the pedal down. */
        assert(bangs(GAS)==1 && !bangs(GAS));
        /* Five pictures with a flame, larger in a higher gear, and smaller in each of them. */
        int size=2*gear>7?7:2*gear;
        for(int i=0;i<BANG;i++) {
            count=0; foreground_draw();
            assert(exhaust_flame()==(i+1<BANG?size-1-i>0?size-1-i:0:0));
        }
        assert(!exhaust_flame());
        turns(gear,7000); assert(!bangs(GAS)); /* Not again until it was slow. */
        turns(gear,3300); assert(!bangs(GAS));
        turns(gear,5400); assert(bangs(GAS)==1);
        /* The nitrous burns with the larger flame. */
        bus.flame=7; assert(exhaust_flame()==7);
        bus.flame=1; assert(exhaust_flame()==size);
    }
    begin(0);
    turns(1,3300); assert(!bangs(GAS));
    turns(1,7000); assert(!bangs(GAS));
    /* The gearbox that shifts by itself changes down at higher revs than the PC game's. That counts as slow, but not by hand. */
    for(has_lever=0;has_lever<2;has_lever++) {
        turns(4,5400); bangs(GAS); steps(1,GAS); smoke.armed=0;
        turns(3,6900); assert(bangs(GAS)==!has_lever);
    }
}

/* The shape of a cloud in the list for the PS1 GPU, and where it is in the picture. */
typedef struct { int clouds,left,right,red,top,bottom,white; double x; } Seen;
static Seen picture(int n,int keys) {
    Seen seen={0,0,0,0,10000,-10000,0,0};
    steps(n,keys);
    count=0;
    foreground_draw();
    assert(stream[0]==0xe1000200 && stream[count-1]==0xe1000000);
    for(int i=1;i<count-1;i+=9) {
        const unsigned *part=stream+i;
        assert(part[0]>>24==0x2e);
        for(int j=1;j<9;j+=2) assert(mag((int16_t)part[j])<1024 && mag((int)part[j]>>16)<1024);
        if(part[4]>>16!=0xba || part[2]>>16!=510*64+16 || (part[2]&0x8080)!=0x8080) continue; /* Light, not a cloud. */
        /* Each corner of the picture once, on a square that is at most 300 wide and can be seen. */
        int x=(int16_t)part[1], y=(int)part[1]>>16, size=(int16_t)part[3]-x, corners=0;
        for(int j=2;j<9;j+=2) corners|=1<<(((part[j]&0xff)==0xff)+2*((part[j]>>8&0xff)==0xff));
        assert(corners==15 && size>=0 && size<=300 && part[5]==rawxy(x,y+size) && part[7]==rawxy(x+size,y+size));
        assert(x<640 && x+size>=0 && y<480 && y>=bus.camera_y); /* The sky above the horizon is on another chip. */
        int blue=part[0]>>16&255, green=part[0]>>8&255, red=part[0]&255;
        assert(green && blue>=red-8 ? 1 : red>green);
        ++seen.clouds; seen.red+=red>green+8; seen.white+=red<=green+8;
        seen.left+=2*x+size<2*bus.camera_x; seen.right+=2*x+size>2*bus.camera_x; seen.x+=x+size/2.;
        if(y<seen.top) seen.top=y;
        if(y+size>seen.bottom) seen.bottom=y+size;
    }
    assert(seen.clouds<=CLOUDS);
    /* What lies on the car stays on the page of the VDP1, and its commands fit below the table of the light. */
    static uint32_t list[8*48], shades[2];
    assert(smoke.veils<=seen.clouds && CLOUDS+9<=48);
    uint32_t *end=(uint32_t *)veil_draw(list,shades);
    assert(end-list==8*smoke.veils);
    for(uint32_t *command=list;command<end;command+=8) {
        int x=(int16_t)command[3], y=(int)command[3]>>16, x1=(int16_t)command[5], y1=(int)command[5]>>16;
        unsigned at=(command[2]&0xffff)<<3;
        assert(command[0]==1 && x>=0 && y>=0 && x1<512 && x1>=x-1 && x1-x==y1-y && command[2]>>16==64*32+64);
        assert(at>=0x70000 && at<=0x7a000 && !(at&0x1fff) && command[1]==(at<0x78000?0x1afu:0xafu) && command[7]==0x600>>3);
    }
    if(smoke.veils) assert(((shades[0]&31)>(shades[0]>>5&31))==!!(keys&BRAKE));
    return seen;
}

static int alive(void) {
    int n=0;
    for(int i=0;i<CLOUDS;i++) n+=!!cloud[i].thick;
    return n;
}

static void clouds(void) {
    /* A start on the spot: behind both wheels of the driven axle, on either side, above the road and rising. */
    begin(0);
    driver.gear=1; driver.lateral=-300; driver.distance=70000;
    Seen seen={0};
    int highest=0;
    for(int i=0;i<30;i++) {
        seen=picture(2,GAS);
        for(int k=0;k<CLOUDS;k++) if(cloud[k].thick) {
            const Cloud *c=cloud+k;
            const int axle=NSFU_DRIVE_REAR<128?SMOKE_FRONT:SMOKE_REAR;
            assert(mag(mag(c->x+1200)-SMOKE_WHEEL)<400 && mag(c->z-280000-axle)<700 && c->y>=140);
            if(c->y>highest) highest=c->y;
        }
    }
    assert(seen.clouds>=8 && seen.left==seen.right && !seen.red && highest>300 && bus.smoke>=12);
    assert(fabs(seen.x/seen.clouds-bus.camera_x)<12);
    if(NSFU_DRIVE_REAR>=128) assert(smoke.veils>=4); /* The rear axle's clouds lie on the car, too. */
    /* Paused, nothing moves and nothing is new. */
    static Cloud still[CLOUDS];
    static unsigned list[4096];
    memcpy(still,cloud,sizeof still); memcpy(list,stream,sizeof list);
    int length=count, made=bus.smoke;
    bus.phase=3;
    count=0; foreground_draw(); length=count; memcpy(list,stream,sizeof list);
    count=0; foreground_draw();
    assert(count==length && !memcmp(list,stream,(size_t)count*4) && !memcmp(still,cloud,sizeof still) && bus.smoke==made);
    bus.phase=2;
    /* Whoever looks back sees the left side on the right, and none of it on the car. */
    for(int i=0;i<CLOUDS;i++) if(cloud[i].x>4*driver.lateral) cloud[i].thick=0;
    seen=picture(0,GAS); assert(seen.clouds && !seen.right);
    bus.back=1;
    seen=picture(0,GAS); assert(seen.clouds && !seen.left && !smoke.veils);
    bus.back=0;
    /* From the bumper there is no car to lie on. */
    car_hidden=1; picture(0,GAS); assert(!smoke.veils); car_hidden=0;
    /* A cloud is gone within four seconds, as in the PC game. */
    driver.speed=20*MS; driver.gear=3;
    for(int i=0;i<120;i++) seen=picture(2,GAS);
    assert(!seen.clouds && !alive() && !smoke.veils);

    /* The car leaves its smoke behind, which goes with it for two or three metres at most. At high speed there are more clouds, and
     * never more than the list has. */
    int slowly, fast;
    slide(10,45); driver.hand=1;
    for(int i=0;i<60;i++) picture(2,GAS);
    slowly=bus.smoke;
    slide(35,45); driver.hand=1;
    for(int i=0;i<60;i++) {
        driver.distance+=35*MS/30;
        picture(2,GAS);
        const Cloud *newest=cloud+(smoke.next+CLOUDS-1)%CLOUDS;
        assert(alive()<=CLOUDS && (!newest->thick || mag(newest->z-4*driver.distance)<4000));
    }
    fast=bus.smoke;
    assert(fast>slowly && slowly>=20 && alive()>=8); /* Behind the lens they are gone. */
    Cloud *one=cloud+(smoke.next+CLOUDS-1)%CLOUDS;
    int from=one->z, size=one->size, thick=one->thick;
    driver.hand=driver.slip_angle=0;
    for(int i=0;i<20;i++) { driver.distance+=35*MS/30; count=0; steps(2,GAS); foreground_draw(); }
    assert(!one->thick || (one->size>2*size && one->thick<thick/2));
    assert(one->z-from>=0 && one->z-from<3*1024+512);
    /* The tail lamps shine into the smoke behind the car while the brakes are on. */
    slide(35,30);
    for(int i=0;i<12;i++) seen=picture(2,GAS|BRAKE);
    assert(seen.red>0 && seen.red==seen.clouds);
    seen=picture(2,GAS); assert(!seen.red);
    /* A car that the game puts back on the road leaves none there. */
    driver.cooldown=120; driver.slip_angle=0;
    seen=picture(2,GAS); assert(!seen.clouds && !alive());
}

static void others(void) {
    /* Rivals set off with smoke at their rear axles: those that are there, move, and are slower than 9 m/s. */
    begin(0);
    driver.ticks=0;
    absent[0]=absent[1]=0;
    pack_cars[0]=(PackCar){-600,3000,3*MS}; pack_cars[1]=(PackCar){500,2000,0}; pack_cars[2]=(PackCar){0,2500,3*MS};
    for(int i=0;i<12;i++) picture(2,0);
    assert(bus.smoke==8);
    for(int k=0;k<CLOUDS;k++) if(cloud[k].thick) assert(mag(cloud[k].x+2400)<1200 && mag(cloud[k].z-12000-SMOKE_REAR)<200);
    pack_cars[0].speed=9*MS;
    for(int i=0;i<12;i++) picture(2,0);
    assert(bus.smoke==8);
    pack_cars[0].speed=3*MS; driver.ticks=120;
    for(int i=0;i<12;i++) picture(2,0);
    assert(bus.smoke==8);

    /* The nitrous that goes off before GO: two jets out of the hood in every picture, up and to both sides, without the red. */
    begin(0);
    driver.countdown=100; driver.ticks=0;
    Seen seen={0};
    for(int i=0;i<10;i++) {
        assert(bus.jets==i && bus.smoke==2*i);
        seen=picture(2,128|BRAKE);
    }
    assert(seen.clouds==20 && seen.left==10 && seen.right==10 && !seen.red);
    for(int k=0;k<CLOUDS;k++) if(cloud[k].thick) assert(mag(cloud[k].x)>=560 && cloud[k].y>=1000 && cloud[k].jet);
    picture(2,0); assert(bus.jets==10);
    driver.countdown=0; picture(2,128); assert(bus.jets==10);
    begin(0); driver.countdown=100; solo=1; picture(2,128); assert(!bus.jets && !bus.smoke); /* Not in a drift event. */
}

/* The table of the lens ends at 13 m. The rest comes from closer places. */
static void distances(void) {
    for(int depth=1024;depth<400000;depth+=1+depth/97) {
        double exact=400.*16*65536/depth, here=lens_far(depth);
        assert(fabs(here/exact-1)<.012);
    }
}

int main(void) {
    for(int i=0;i<10240;i++) lens[2*i]=400u*16*65536/(unsigned)(3072+i);
    bus.camera_x=320; bus.camera_y=207; bus.horizon=207;
    rules();
    exhaust();
    distances();
    clouds();
    others();
    return 0;
}
