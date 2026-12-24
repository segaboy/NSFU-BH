/* SPDX-License-Identifier: Apache-2.0
 * Exercise the guest on a synthetic one-mile strip, with flat torque
 * curves, two opposite closures and no imported course or vehicle data.
 * With NARROWS, only the outer lanes are open for 250 m from there on, and each
 * has a wall on both sides.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NSFU_PACK 1
#define NSFU_DRAG_COURSE 1
#define NSFU_RECORDS 1
#define PS1_GPU_BASE 0x10000u
#define BASE 0u
#include "board.h"
#include "profile.h"
#undef JOB
#undef RECORDS
static volatile RaceBus bus;
static volatile Records records;
#define JOB (&bus)
#define RECORDS (&records)
static int circuit;

#define COURSE_FINISH 201
#define COURSE_SEAM 221
#define COURSE_COUNT 241
#include "street.h"
static struct { int bend,width; } course[COURSE_COUNT];
/* Lanes three and four move out by 2 m around a wall at 300 to 340 m. */
static const short drag_lanes[COURSE_COUNT][4]={
    [0 ... 35]={-1344,-448,448,1344}, [36]={-1344,-448,704,1600}, [37 ... 42]={-1344,-448,960,1856},
    [43]={-1344,-448,704,1600}, [44 ... COURSE_COUNT-1]={-1344,-448,448,1344}};
#ifdef NARROWS
static const short drag_closures[][4]={{NARROWS,NARROWS+250,6,0}};
static const short drag_walls[][3]={{NARROWS-20,NARROWS+250,5}};
#else
static const short drag_closures[][4]={{740,820,8,0},{1100,1160,1,50}};
static const short drag_walls[][3]={{300,340,2},{740,820,4},{1050,1160,1}};
#endif
#define NSFU_GEARS 5
#define NSFU_IDLE 1000
#define NSFU_REDLINE 8000
#define NSFU_DRAG_Q20 250
#define NSFU_RPM_SCALE 2100
#define NSFU_NITRO_SCALE 2300
#define NSFU_STEER_Q8 256
#define NSFU_DRAG_CLASS 2
static const int drive_target_rpm[]={6000,7600,7600,7600,7600,8000};
static const int drive_spin_q5[]={12800,8000,5600,4000,3200};
static const int drive_shift_kmh[]={70,110,155,210,1024};
static const int drive_nitro_q8[]={800,700,600,500,400};
#define FLAT(x) x,x,x,x,x,x,x,x,x
static const int drive_force_q8[]={FLAT(2450),FLAT(2150),FLAT(1800),FLAT(1500),FLAT(1300)};

#include "driving.h"
#include "rival.h"
static Drive driver;
static struct { unsigned lane,turn,pace,rival,avoidance; } w;
static int section(int distance) { return bound(distance>>11,0,COURSE_COUNT-1); }
#define NSFU_DRIFT
#include "knockout.h"
static Knockout knockout;
enum { DRAG=4 };
static int mode=DRAG,attack,solo,elimination,new_record,previous;
#include "pack.h"
#include "drag.h"
static uint16_t presses[8192];
#define LINE_LOG presses
#define LINE_MARGIN 6
#define LINE_LEAD 51
static struct { int chain; } event;
#include "line.h"

#define CHECK(condition) do { if(!(condition)) { \
    fprintf(stderr,"line %d: %s\n",__LINE__,#condition); exit(1); \
} } while(0)

static void start(int pro) {
    for(int i=0;i<COURSE_COUNT;i++) course[i].width=750;
    drive_init(&driver);
    previous=new_record=0;
    JOB->laps=3; JOB->pro=pro; JOB->boosting=0;
    lineup_quick(pro);
    pack_start();
    drag_setup();
    CHECK(JOB->laps==1 && !drag.status && !drag.heat && !drag.shifts);
    CHECK(drag.lane==3 && driver.lateral==drag_center(3,0));
    CHECK(!driver.gear && drag.rpm==NSFU_IDLE);
}

// The input poll supplies rising edges to each two-step guest frame.
static void poll(int keys) {
    int down=keys&~previous;
    previous=keys;
    drag_frame(down,keys&1,!!(keys&2),!!(keys&40)-!!(keys&20));
}

static void shifts(void) {
    // At the same RPM, the pro preset has half the timing window.
    CHECK(drag_quality(7100,1,0)==85 && drag_quality(7100,1,1)==50);
    CHECK(drag_quality(7650,1,0)==100 && drag_quality(7650,1,1)==-100);
    int rpm[]={5000,6500,7600,7601,7800};
    int grade[]={DR_SHORT,DR_GOOD,DR_PERFECT,DR_PERFECT,DR_OVER};
    int quality[]={0,50,85,100,-100};
    for(int i=0;i<5;i++) {
        start(0);
        driver.gear=1;
        drag.rpm=rpm[i];
        drag_shift(0);
        CHECK(driver.gear==2 && drag.grade==grade[i] && drag.push.quality==quality[i]);
        CHECK(drag.shifts==1 && drag.perfect==(grade[i]==DR_PERFECT));
    }
    start(0);
    while(driver.countdown) poll(512);
    CHECK(driver.gear==1 && drag.shifts==1 && drag.launch==DR_SHORT);
    poll(512);
    CHECK(driver.gear==1);
    poll(0); poll(512); poll(512);
    CHECK(driver.gear==2 && drag.shifts==2);
    poll(0); poll(512|2); poll(512|2);
    CHECK(driver.gear==1 && drag.grade==DR_DOWN && !drag.push.bonus);
    poll(0); poll(512|2); poll(0); poll(512|2);
    CHECK(driver.gear==0 && drag.shifts==2);
    driver.gear=NSFU_GEARS;
    poll(0); poll(512);
    CHECK(driver.gear==NSFU_GEARS && drag.shifts==2);
}

static void heat(void) {
    start(0);
    drag.rpm=NSFU_REDLINE;
    drag_temperature();
    CHECK(!drag.heat); // neutral
    driver.gear=1;
    drag.push.bonus=1; drag.push.quality=85;
    drag_temperature();
    CHECK(!drag.heat); // launch grace
    drag.push.bonus=0;
    for(int i=0;i<60;i++) drag_temperature();
    CHECK(drag.heat==420);
    --drag.rpm;
    for(int i=0;i<60;i++) drag_temperature();
    CHECK(drag.heat==300 && !drag.critical);
    drag.heat=1140;
    drag.critical=60;
    drag_temperature();
    CHECK(!drag.status && !drag.critical);
    ++drag.rpm;
    for(int i=0;i<60;i++) drag_temperature();
    CHECK(drag.critical==60 && drag.heat==1200 && !drag.status);
    drag_temperature();
    drag_contact();
    CHECK(drag.status==DR_BLOWN && driver.finish==2 && driver.place==4);
    CHECK(!driver.hits && !new_record);
    // The same failure must be reachable through the live rev limiter.
    start(0);
    for(int i=0;i<400 && !driver.finish;i++) poll(1);
    CHECK(drag.status==DR_BLOWN && driver.finish==2 && driver.gear==1);
}

static void nitro(void) {
    int speed[2];
    for(int boost=0;boost<2;boost++) {
        start(0);
        while(driver.countdown>2) poll(driver.countdown<=34);
        poll(1);
        CHECK(drag.launch==DR_PERFECT && driver.gear==1);
        JOB->boosting=boost;
        for(int i=0;i<14;i++) poll(1);
        speed[boost]=driver.speed;
        CHECK(drag.push.shot==28*boost);
        JOB->boosting=0;
        poll(1);
        CHECK(!drag.push.shot);
    }
    CHECK(speed[1]>speed[0]);
}

static void sensors(void) {
    start(0);
    CHECK(JOB->traffic==500*256);
    driver.distance=1000*256;
    pack_publish();
    CHECK(JOB->traffic==1150*256);
    driver.distance=1200*256;
    pack_publish();
    CHECK(JOB->traffic==driver.distance+LOOP); // no wrap to passed traffic
    // A car that has finished counts no more, and rolls on until the street ends.
    PackCar *last=pack_cars+PACK_RIVALS-1;
    last->distance=LENGTH-256;
    last->speed=60*256;
    for(int i=0;i<4;i++) drag_rivals();
    pack_publish();
    CHECK(last->done && drag.winner==driver.ticks && JOB->field[PACK_RIVALS-1].speed==last->speed);
    for(int i=0;i<200;i++) drag_rivals();
    CHECK(last->distance>LENGTH && last->speed<45*256 && last->speed>20*256);
    for(int i=0;i<200;i++) drag_rivals();
    pack_publish();
    CHECK(last->distance>=RUNOUT && last->distance<RUNOUT+256 && JOB->field[PACK_RIVALS-1].speed==-1);
}

static void lanes(void) {
    start(0);
    drag_lane_input(-1);
    CHECK(drag.lane==3 && !drag.hold);
    driver.countdown=0; driver.gear=2; driver.speed=20*256;
    poll(4);
    CHECK(drag.lane==2 && drag.lanes==1 && driver.lateral<drag_center(3,0));
    for(int i=0;i<40;i++) poll(0);
    CHECK(!drag.hold && drag.lanes==1 && mag(driver.lateral-drag_center(2,0))<=2);
    for(int i=0;i<12;i++) poll(4);
    CHECK(drag.lane==1 && drag.lanes==2);
    poll(4);
    CHECK(drag.lane==0 && drag.lanes==3);
    for(int i=0;i<12;i++) poll(4);
    CHECK(!drag.lane && drag.lanes==3);
    poll(8);
    CHECK(drag.lane==1 && drag.lanes==4);
    poll(0); poll(8);
    CHECK(drag.lane==2 && drag.lanes==5);
}

// The trigger of a gamepad holds the engine at a part of its range. The car then pulls and brakes less.
static void trigger(void) {
    int speed[4],left[4];
    for(int i=0;i<4;i++) {
        int revs=NSFU_REDLINE-(NSFU_REDLINE-NSFU_IDLE)*i/4;
        start(0);
        driver.ease[DRIVE_GAS]=driver.ease[DRIVE_STOP]=64*i;
        for(int f=0;f<30;f++) poll(1);
        CHECK(driver.countdown && drag.rpm==revs);
        driver.ease[DRIVE_GAS]=0;
        for(int f=0;f<30;f++) poll(0);
        CHECK(drag.rpm==(revs-60*100>NSFU_IDLE?revs-60*100:NSFU_IDLE));
        // Letting go of a part of the way, the engine falls to what is left.
        drag.rpm=NSFU_REDLINE;
        driver.ease[DRIVE_GAS]=64*i;
        poll(1);
        CHECK(drag.rpm==(i?NSFU_REDLINE-200:NSFU_REDLINE));
        driver.countdown=0; driver.gear=2; driver.speed=20*256;
        for(int f=0;f<30;f++) poll(1);
        speed[i]=driver.speed;
        driver.speed=60*256;
        for(int f=0;f<30;f++) poll(2);
        left[i]=driver.speed;
        CHECK(!i || (speed[i]<speed[i-1] && left[i]>left[i-1]));
    }
    // Even a light foot on the brake does more than none.
    driver.ease[DRIVE_STOP]=255;
    driver.speed=60*256;
    for(int f=0;f<30;f++) poll(2);
    left[0]=driver.speed;
    driver.speed=60*256;
    for(int f=0;f<30;f++) poll(0);
    CHECK(driver.speed>left[0] && driver.speed<61*256);
}

// The stick takes the next lane from half way on, and only once until it comes back.
static void stick(void) {
    start(0);
    driver.countdown=0; driver.gear=2; driver.speed=20*256;
    driver.ease[DRIVE_WHEEL]=129;
    for(int i=0;i<30;i++) poll(4);
    CHECK(drag.lane==3 && !drag.lanes);
    driver.ease[DRIVE_WHEEL]=128;
    poll(4);
    CHECK(drag.lane==2 && drag.lanes==1);
    driver.ease[DRIVE_WHEEL]=200;
    poll(4);
    driver.ease[DRIVE_WHEEL]=0;
    poll(4);
    CHECK(drag.lane==1 && drag.lanes==2);
}

static void street(void) {
    // A lane follows the street from sector to sector.
    CHECK(drag_center(2,34*2048)==448 && drag_center(2,37*2048)==960 && drag_center(2,36*2048+1024)==832);
    CHECK(drag_center(0,-300)==-1344 && drag_center(3,900*2048)==1344);
    CHECK(drag_lane(-900,0)==0 && drag_lane(-1,0)==1 && drag_lane(0,0)==2 && drag_lane(896,0)==3);
    CHECK(drag_lane(200,37*2048)==1 && drag_lane(300,37*2048)==2);
    // The trap of the second closure begins 50 m before it.
    CHECK(drag_open(0,1000*256,0)==100*256 && drag_open(0,1000*256,1)==50*256);
    CHECK(!drag_open(0,1070*256,1) && drag_open(1,1070*256,1)==DRAG_SIGHT);
    CHECK(drag_wall(1,280*256,30*256) && !drag_wall(1,280*256,10*256) && !drag_wall(1,340*256,99*256));
    CHECK(!drag_wall(0,280*256,30*256) && !drag_wall(2,280*256,30*256));
    // The car keeps to a lane that moves, and no key takes it through a wall.
    start(0);
    driver.countdown=0; driver.gear=3; driver.speed=40*256; driver.distance=250*256;
    drag.lane=2; driver.lateral=448;
    while(driver.distance<350*256) {
        poll(driver.distance>280*256 && driver.distance<330*256 ? 1|(JOB->frame++&1?4:0) : 1);
        CHECK(drag.lane==2 && mag(driver.lateral-drag_center(2,driver.distance))<=2 && !drag.lanes);
    }
    poll(5);
    CHECK(drag.lane==1);
}

static void merge(void) {
    // Side by side where the player's lane ends. The rival behind lifts, one ahead does not.
    for(int behind=0;behind<2;behind++) {
        start(1);
        PackCar *c=pack_cars+2, *p=pack_cars+PACK_PLAYER;
        driver.distance=p->distance=560*256; driver.speed=p->speed=60*256;
        c->distance=p->distance+(behind?-3:3)*256; c->speed=60*256;
        drag_think(2);
        CHECK(c->goal==(behind?54*256:96*256));
        // On an open road nobody lifts.
        driver.distance=p->distance=360*256;
        c->distance=p->distance-3*256;
        drag_think(2);
        CHECK(c->goal==96*256 && drag_box[2].lane==2);
    }
    // A rival takes the next lane before its own one ends, or brakes behind a car that is in the way.
    start(1);
    PackCar *a=pack_cars, *b=pack_cars+1;
    a->distance=960*256; a->speed=60*256;
    drag_think(0);
    CHECK(drag_box[0].lane==1 && a->goal==96*256);
    drag_box[0].lane=0;
    a->distance=1080*256; b->distance=1075*256;
    drag_think(0);
    CHECK(!drag_box[0].lane && a->goal<20*256);
}

/* Whoever comes up to a slow car finds a way past it. A quick racer does 88 m/s
 * and loses 4.4 s at the start, a slow one 48 m/s and 8.1 s. */
static void traffic(void) {
    static const int racers[][2]={{88,44},{68,60},{48,81}};
    start(0);
    for(int i=PACK_TRAFFIC;i<PACK_PLAYER;i++) {
        const PackCar *c=pack_cars+i;
        int lane=drag_box[i].lane, begin=c->distance>>8, slow=c->speed>>8, seen=JOB->field[i].speed>0;
#ifndef NARROWS
        CHECK(lane==1+i-PACK_TRAFFIC && begin==500+325*(i-PACK_TRAFFIC));
#endif
        CHECK(seen==!c->done && (seen || c->distance==RUNOUT));
        for(int r=0;r<3 && seen;r++) {
            int fast=racers[r][0], at=(begin+slow*(begin+fast*racers[r][1]/10)/(fast-slow))*256;
            if(at>=LENGTH) continue;
            int left=lane>0 && !drag_shut(lane-1,at+40*256) && !drag_wall(lane-1,at,0);
            int right=lane<3 && !drag_shut(lane+1,at+40*256) && !drag_wall(lane,at,0);
            CHECK(!drag_shut(lane,at) && (left || right));
        }
    }
}

/* The test driver pushes a rival out of its way where its lane ends, but no slow car. */
static void push(void) {
    for(int slow=0;slow<2;slow++) {
        start(0);
        int lane=drag_closures[0][2]&8?3:1;
        line_drag(); // It forgets the last race before the start.
        PackCar *c=pack_cars+(slow?PACK_TRAFFIC:0), *p=pack_cars+PACK_PLAYER;
        driver.countdown=0; driver.gear=3; drag.lane=lane; drag.rpm=5000;
        driver.distance=p->distance=(drag_closures[0][0]-40)*256;
        driver.speed=p->speed=45*256;
        c->done=0;
        c->distance=driver.distance+4*256; c->speed=(slow?14:44)*256;
        c->lateral=drag_center(lane-1,c->distance);
        int keys=line_drag();
        CHECK(slow?keys==2:keys&4);
    }
}

static void total(void) {
    for(int i=0;i<2;i++) {
        start(0);
        int lane=i?0:3;
        int begin=drag_closures[i][0]*256,end=drag_closures[i][1]*256;
        CHECK(!drag_shut(lane,begin-1) && drag_shut(lane,begin));
        CHECK(drag_shut(lane,end-1) && !drag_shut(lane,end));
        CHECK(!drag_shut(3-lane,begin));
        driver.countdown=0; driver.gear=3; driver.speed=40*256;
        driver.distance=begin-1; drag.lane=lane; driver.lateral=drag_center(lane,begin);
        poll(1);
        CHECK(drag.status==DR_TOTAL && driver.finish==2 && driver.place==4);
        CHECK(!driver.speed && driver.ticks==1 && driver.hits==1 && JOB->collisions==1);
        CHECK(!drag.dodges && !new_record && !RECORDS->drag_best[0]);
    }
    // One impact immediately below and exactly at the closing-speed limit.
    for(int fatal=0;fatal<=1;fatal++) {
        start(0);
        PackCar *t=pack_cars+PACK_TRAFFIC;
        driver.countdown=0; driver.ticks=1;
        driver.distance=t->distance-4*256;
        driver.lateral=t->lateral;
        driver.speed=t->speed+35*256-1+fatal;
        drag_contact();
        CHECK(drag.status==(fatal?DR_TOTAL:0) && driver.finish==(fatal?2:0));
        CHECK((driver.speed==0)==fatal && !new_record);
        CHECK(driver.hits==1 && JOB->collisions==1);
    }
}

static int mile(int pro,int dump) {
    int tank=60; // Two seconds of nitrous.
    start(pro);
    for(int i=0;i<3;i++) CHECK(!JOB->field[i].distance && JOB->field[i].lateral==drag_center(i,0));
    for(int f=0;f<2400 && !driver.finish;f++) {
        int keys=driver.countdown<=34;
        if(!driver.countdown && driver.gear<NSFU_GEARS && drag.rpm>=drive_target_rpm[driver.gear]-100)
            keys|=512;
        JOB->boosting=driver.gear>=3 && tank;
        if(JOB->boosting) --tank;
        if(driver.distance>=560*256 && !drag.lanes) keys|=4;
        if(driver.distance>=860*256 && drag.lanes==1) keys|=8;
        if(driver.distance>=1400*256 && drag.lanes==2) keys|=4;
        poll(keys);
        CHECK(driver.place>=1 && driver.place<=4 && !driver.missed);
        CHECK(!drag.status && !driver.hits);
    }
    CHECK(driver.lap==1 && driver.distance>=LENGTH && driver.finish==1 && driver.place==1);
    CHECK(driver.ticks==driver.lap_time && driver.ticks>60*20 && driver.ticks<60*80);
    CHECK(drag.launch==DR_PERFECT && drag.shifts==NSFU_GEARS);
    CHECK(drag.lanes==3 && drag.dodges==2 && drag.top>200);
    CHECK(drag.best==driver.ticks && *record_run(RECORDS,circuit,pro)==(unsigned)driver.ticks);
    if(dump) printf("pro=%d ticks=%d place=%d winner=%d kmh=%d shifts=%d perfect=%d dodges=%d\n",
        pro,driver.ticks,driver.place,drag.winner,drag.top,drag.shifts,drag.perfect,drag.dodges);
    return driver.ticks;
}

static void race(void) {
    int ticks=mile(0,0);
    CHECK(new_record && !RECORDS->drag_best[1]);
    CHECK(mile(0,0)==ticks && !new_record);
    mile(1,0);
    CHECK(new_record && RECORDS->drag_best[0]==(unsigned)ticks);
    // Another strip has its own best run. A course without a name has none.
    circuit=record_strip("2214");
    mile(0,0);
    CHECK(new_record && RECORDS->drag_best[0]==(unsigned)ticks);
    circuit=-1;
    drag_setup();
    CHECK(!drag.best);
}

int main(int argc,char **argv) {
    // Circuit-only entry points in the shared pack header.
    (void)pack_plan; (void)pack_step; (void)pack_rank; (void)line_keys;
    if(argc!=2) return 2;
    if(!strcmp(argv[1],"shifts")) shifts();
    else if(!strcmp(argv[1],"heat")) heat();
    else if(!strcmp(argv[1],"nitro")) nitro();
    else if(!strcmp(argv[1],"sensors")) sensors();
    else if(!strcmp(argv[1],"lanes")) lanes();
    else if(!strcmp(argv[1],"trigger")) trigger();
    else if(!strcmp(argv[1],"stick")) stick();
    else if(!strcmp(argv[1],"street")) street();
    else if(!strcmp(argv[1],"merge")) merge();
    else if(!strcmp(argv[1],"traffic")) traffic();
    else if(!strcmp(argv[1],"push")) push();
    else if(!strcmp(argv[1],"total")) total();
    else if(!strcmp(argv[1],"race")) race();
    else if(!strcmp(argv[1],"dump")) { mile(0,1); mile(1,1); }
    else return 2;
    return 0;
}
