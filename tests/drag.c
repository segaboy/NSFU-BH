/* SPDX-License-Identifier: Apache-2.0
 * Exercise the guest on a synthetic one-mile strip, with flat torque
 * curves, two opposite closures and no imported course or vehicle data.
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

#define COURSE_COUNT 201
#define LENGTH (COURSE_COUNT*2048)
static struct { int bend,width; } course[COURSE_COUNT];
static const int drag_closures[][3]={{740,820,8},{1100,1160,1}};
#define NSFU_GEARS 5
#define NSFU_IDLE 1000
#define NSFU_REDLINE 8000
#define NSFU_DRAG_Q20 250
#define NSFU_RPM_SCALE 2100
#define NSFU_NITRO_SCALE 2300
#define NSFU_STEER_Q8 256
#define DRAG_CLASS 2
#define DRAG_LAUNCH 6000
static const int drag_target[]={DRAG_LAUNCH,7600,7600,7600,7600,8000};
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

#define CHECK(condition) do { if(!(condition)) { \
    fprintf(stderr,"line %d: %s\n",__LINE__,#condition); exit(1); \
} } while(0)

static void start(int pro) {
    for(int i=0;i<COURSE_COUNT;i++) course[i].width=750;
    drive_init(&driver);
    previous=new_record=0;
    JOB->laps=3; JOB->pro=pro; JOB->boosting=0;
    pack_start();
    drag_setup();
    CHECK(JOB->laps==1 && !drag.status && !drag.heat && !drag.shifts);
    CHECK(drag.lane==3 && driver.lateral==drag_center(3));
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
        CHECK(driver.gear==2 && drag.grade==grade[i] && drag.quality==quality[i]);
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
    CHECK(driver.gear==1 && drag.grade==DR_DOWN && !drag.bonus);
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
    drag.bonus=1; drag.quality=85;
    drag_temperature();
    CHECK(!drag.heat); // launch grace
    drag.bonus=0;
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
        CHECK(drag.nitro==28*boost);
        JOB->boosting=0;
        poll(1);
        CHECK(!drag.nitro);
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
    CHECK(JOB->traffic==driver.distance+LENGTH); // no wrap to passed traffic
    PackCar *last=pack_cars+PACK_PLAYER-1;
    last->distance=LENGTH;
    last->done=1;
    pack_publish();
    CHECK(JOB->field[PACK_PLAYER-1].speed==-1);
    CHECK(JOB->traffic==driver.distance+LENGTH);
}

static void lanes(void) {
    start(0);
    drag_lane_input(-1);
    CHECK(drag.lane==3 && !drag.hold);
    driver.countdown=0; driver.gear=2; driver.speed=20*256;
    poll(4);
    CHECK(drag.lane==2 && drag.lanes==1 && driver.lateral<drag_center(3));
    for(int i=0;i<40;i++) poll(0);
    CHECK(!drag.hold && drag.lanes==1 && mag(driver.lateral-drag_center(2))<=2);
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

static void total(void) {
    for(int i=0;i<2;i++) {
        start(0);
        int lane=i?0:3;
        int begin=drag_closures[i][0]*256,end=drag_closures[i][1]*256;
        CHECK(!drag_block(begin-1,lane,0) && drag_block(begin-1,lane,1));
        CHECK(drag_block(end-1,lane,0) && !drag_block(end,lane,0));
        CHECK(!drag_block(begin,3-lane,0));
        driver.countdown=0; driver.gear=3; driver.speed=40*256;
        driver.distance=begin-1; drag.lane=lane; driver.lateral=drag_center(lane);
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
    start(pro);
    for(int i=0;i<3;i++) CHECK(!JOB->field[i].distance && JOB->field[i].lateral==drag_center(i));
    for(int f=0;f<2400 && !driver.finish;f++) {
        int keys=driver.countdown<=34;
        if(!driver.countdown && driver.gear<NSFU_GEARS && drag.rpm>=drag_target[driver.gear]-300)
            keys|=512;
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
    CHECK(drag.best==driver.ticks && RECORDS->drag_best[pro]==(unsigned)driver.ticks);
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
}

int main(int argc,char **argv) {
    // Circuit-only entry points in the shared pack header.
    (void)pack_plan; (void)pack_step; (void)pack_rank;
    if(argc!=2) return 2;
    if(!strcmp(argv[1],"shifts")) shifts();
    else if(!strcmp(argv[1],"heat")) heat();
    else if(!strcmp(argv[1],"nitro")) nitro();
    else if(!strcmp(argv[1],"sensors")) sensors();
    else if(!strcmp(argv[1],"lanes")) lanes();
    else if(!strcmp(argv[1],"total")) total();
    else if(!strcmp(argv[1],"race")) race();
    else if(!strcmp(argv[1],"dump")) { mile(0,1); mile(1,1); }
    else return 2;
    return 0;
}
