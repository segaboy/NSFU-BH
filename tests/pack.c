/* SPDX-License-Identifier: Apache-2.0
 * Exercise the guest code against an original straight circuit and fixed
 * worker inputs. No external game data, emulator or desktop required.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NSFU_PACK 1
#define PS1_GPU_BASE 0x10000u
#include "board.h"
#undef JOB
static volatile RaceBus bus;
#define JOB (&bus)
#define COURSE_COUNT 128
#define LENGTH (COURSE_COUNT*2048)
static struct { int bend,width; } course[COURSE_COUNT];
#include "driving.h"
#include "rival.h"
static Drive driver;
static struct { unsigned lane,turn,pace,rival,avoidance; } w;
static int section(int distance) { return (distance>>11)&(COURSE_COUNT-1); }
#include "pack.h"

#define CHECK(condition) do { if(!(condition)) { \
    fprintf(stderr,"line %d: %s\n",__LINE__,#condition); exit(1); \
} } while(0)

static void start(int pro) {
    for(int i=0;i<COURSE_COUNT;++i) {
        course[i].width=650;
        course[i].bend=0;
    }
    drive_init(&driver);
    w.lane=4; w.pace=3; w.turn=w.rival=w.avoidance=0;
    JOB->laps=1; JOB->pro=pro;
    pack_start();
}

static void tick(int gas) {
    if(!driver.countdown) pack_step();
    int k=section(driver.distance);
    drive_step(&driver,gas,0,0,course[k].bend,0,pack_edge(k),LENGTH,JOB->laps,-1,0);
    pack_rank();
}

static unsigned trace(int pro) {
    start(pro);
    unsigned result=0;
    for(int f=0;f<150;++f) {
        pack_plan();
        for(int i=0;i<4;++i) tick(1);
        pack_publish();
        CHECK(driver.place>=1 && driver.place<=4);
        int lead=0;
        for(int i=0;i<4;i++) {
            if(f<40) {
                CHECK(JOB->field[i].speed==0 && driver.place==4);
                CHECK(JOB->field[i].distance==(i==3?140:6+5*i)*256);
            }
            CHECK(mag(JOB->field[i].yaw)<=24*256);
            CHECK(mag(JOB->field[i].lateral)<=pack_edge(0));
            result=result*131u+JOB->field[i].distance;
            result=result*131u+JOB->field[i].lateral;
            if(i<3 && JOB->field[i].distance>JOB->field[lead].distance) lead=i;
        }
        CHECK(JOB->opponent==JOB->field[lead].distance);
        CHECK(JOB->rival_lane==JOB->field[lead].lateral);
        CHECK(JOB->traffic==JOB->field[3].distance);
    }
    return result;
}

static void grid(void) {
    unsigned sample=trace(0);
    int pursuit=JOB->opponent;
    CHECK(sample==trace(0));
    CHECK(sample!=trace(1));
    CHECK(JOB->opponent>pursuit);
    start(0);
    for(int f=0;f<2000 && !driver.finish;f++) {
        pack_plan();
        for(int j=0;j<4 && !driver.finish;j++) tick(0);
        pack_publish();
    }
    CHECK(driver.finish==2 && driver.place==4 && !driver.distance);
    CHECK(JOB->passes>0);
}

static void isolate(void) {
    start(0);
    driver.countdown=0; driver.ticks=1;
    driver.distance=10*256;
    for(int i=0;i<4;i++) {
        PackCar *c=pack_cars+i;
        c->distance=(80+50*i)*256;
        c->lateral=c->lane=0;
        c->speed=22*256;
    }
}

static void plan(void) {
    isolate();
    PackCar *a=pack_cars, *b=pack_cars+1, *t=pack_cars+3;
    t->distance=a->distance+12*256;
    t->speed=10*256;
    pack_plan();
    CHECK(mag(a->lane)>=700); // pass slower traffic
    b->distance=a->distance+10*256;
    b->lateral=a->lane;
    pack_plan();
    CHECK(b->lateral*a->lane<0); // prefer the unobstructed side
    course[section(a->distance)].width=215;
    pack_plan();
    CHECK(a->goal<t->speed+3*256 && a->lane==a->lateral);
    isolate();
    driver.distance=a->distance-10*256;
    driver.lateral=600; driver.speed=30*256;
    pack_rank();
    pack_plan();
    CHECK(JOB->blocks==1 && a->lane>0);
    for(int i=0;i<20;++i) pack_plan();
    CHECK(JOB->blocks==1);
    isolate();
    int k=section(a->distance);
    course[k].bend=140;
    course[k+2].bend=120;
    pack_plan();
    int right=a->lane;
    course[k].bend=-140;
    course[k+2].bend=-120;
    pack_plan();
    CHECK(right>0 && a->lane<0);
    isolate();
    driver.distance=a->distance+45*256;
    driver.speed=60*256;
    pack_plan();
    int cruise=a->goal, pos=a->distance, v=a->speed;
    w.rival=3;
    pack_plan();
    CHECK(a->goal>cruise && a->distance==pos && a->speed==v);
    pack_step();
    CHECK(a->speed>v && a->speed<=v+a->accel);
    int slow=t->goal, lane=t->lane;
    w.pace=7; w.avoidance=7;
    pack_plan();
    CHECK(t->goal<slow && mag(t->lane)<mag(lane));
}

static void contact(void) {
    isolate();
    PackCar *a=pack_cars;
    a->distance=driver.distance+4*256;
    driver.speed=34*256;
    int distance=driver.distance;
    pack_rank();
    CHECK(driver.speed<34*256 && a->speed>22*256);
    CHECK(driver.distance==distance && a->distance-driver.distance==1088);
    CHECK(driver.pitch_rate<0);
    CHECK(JOB->contacts==1 && JOB->collisions==1 && driver.hits==1);
    a->distance-=10;
    pack_rank();
    CHECK(JOB->contacts==1); // a rubbing pair is a single event
    a->distance+=6*256;
    pack_rank();
    a->distance=driver.distance;
    a->lateral=-400;
    a->side=3*256;
    pack_rank();
    CHECK(driver.side_speed>0 && a->side<3*256 && driver.roll_rate<0);
    CHECK(driver.lateral-a->lateral==448);
    CHECK(JOB->contacts==2 && JOB->collisions==2);
    isolate();
    driver.cooldown=120;
    a->distance=driver.distance+4*256;
    pack_rank();
    CHECK(JOB->contacts==0 && driver.speed==0);
    isolate();
    PackCar *t=pack_cars+3;
    t->distance=driver.distance+4*256;
    t->lateral=-110; t->speed=12*256;
    driver.speed=42*256;
    pack_rank();
    CHECK(t->speed>12*256 && t->side<0 && driver.side_speed>0);
    CHECK(JOB->collisions==1 && JOB->contacts==0);
    CHECK(t->distance-driver.distance==1088);
    isolate();
    a->distance=pack_cars[1].distance-4*256;
    a->speed=30*256;
    pack_rank();
    CHECK(JOB->bumps==1 && a->speed<30*256 && pack_cars[1].speed>22*256);
}

static void ranking(void) {
    isolate();
    driver.distance=110*256;
    pack_rank();
    CHECK(driver.place==3);
    pack_cars[0].distance=136*256;
    pack_rank();
    CHECK(driver.place==4 && JOB->passes==1);
    pack_rank();
    CHECK(JOB->passes==1);
    isolate();
    driver.distance=LENGTH;
    driver.lap=1;
    pack_rank();
    CHECK(driver.finish==1 && driver.place==1);
    for(int n=1;n<=3;n++) {
        isolate();
        driver.distance=LENGTH;
        driver.lap=1;
        for(int j=0;j<n;j++) pack_cars[j].distance=LENGTH+(j+1)*10*256;
        pack_rank();
        CHECK(driver.finish==2 && driver.place==n+1);
    }
    isolate();
    JOB->laps=2;
    driver.distance=LENGTH;
    driver.lap=1;
    pack_rank();
    CHECK(!driver.finish && driver.place==1);
    CHECK(pack_cars[3].distance>driver.distance+300*256);
    CHECK(pack_cars[3].speed==15*256);
}

int main(int argc,char **argv) {
    if(argc!=2) return 2;
    if(!strcmp(argv[1],"grid")) grid();
    else if(!strcmp(argv[1],"plan")) plan();
    else if(!strcmp(argv[1],"contact")) contact();
    else if(!strcmp(argv[1],"ranking")) ranking();
    else return 2;
    return 0;
}
