/* SPDX-License-Identifier: Apache-2.0
 * Exercise the guest code against an original straight circuit and fixed
 * worker inputs. No external game data, emulator or desktop required.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NSFU_PACK 1
#define PS1_GPU_BASE 0x10000u
#define BASE 0u /* physical_gap is unused in this standalone harness. */
#include "board.h"
#undef JOB
static volatile RaceBus bus;
#define JOB (&bus)
#define COURSE_COUNT 128
#include "street.h"
static struct { int bend,width; } course[COURSE_COUNT];
#include "driving.h"
#include "rival.h"
static Drive driver;
static struct { unsigned lane,turn,pace,rival,avoidance; } w;
static int section(int distance) { return (distance>>11)&(COURSE_COUNT-1); }
#define NSFU_DRIFT
#include "knockout.h"
static Knockout knockout;
static int attack,solo,elimination;
#include "pack.h"
#include "career.h"
#include "parts.h"
static CareerTable table;
static CareerRun event;
static Career me;
static CareerPrizes gained;
#define CAREER (&table)
#define RUN (&event)
#define SAVE (&me)
#define GAINED (&gained)
/* papers.h brings the mixers for the pictures on a car along. Nobody calls them here. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "skin.h"
#include "sticker.h"
#pragma GCC diagnostic pop
#include "career_race.h"
static const CareerStars *career_stars(void) {
    static const CareerStars none; // No event of this test asks for a good-looking car.
    return &none;
}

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
    lineup_quick(pro);
    pack_start();
}

static void tick(int gas,int boost) {
    if(!driver.countdown) pack_step();
    int k=section(driver.distance);
    drive_step(&driver,gas,0,0,course[k].bend,0,pack_edge(k),LENGTH,JOB->laps,-1,boost);
    pack_rank();
}

static unsigned trace(int pro) {
    start(pro);
    unsigned result=0;
    for(int f=0;f<270;++f) {
        pack_plan();
        for(int i=0;i<4;++i) tick(1,0);
        pack_publish();
        CHECK(driver.place>=1 && driver.place<=4);
        int lead=0;
        for(int i=0;i<PACK_PLAYER;i++) {
            if(f<40) {
                static const int grid[]={6,11,16,140,174,210};
                CHECK(JOB->field[i].speed==0 && driver.place==4);
                CHECK(JOB->field[i].distance==grid[i]*256);
            }
            CHECK(mag(JOB->field[i].yaw)<=24*256);
            CHECK(mag(JOB->field[i].lateral)<=pack_edge(0));
            result=result*131u+JOB->field[i].distance;
            result=result*131u+JOB->field[i].lateral;
            if(i<3 && JOB->field[i].distance>JOB->field[lead].distance) lead=i;
        }
        CHECK(JOB->opponent==JOB->field[lead].distance);
        CHECK(JOB->rival_lane==JOB->field[lead].lateral);
        CHECK(JOB->traffic>=driver.distance);
        CHECK(JOB->traffic==JOB->field[3].distance ||
              JOB->traffic==JOB->field[4].distance ||
              JOB->traffic==JOB->field[5].distance);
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
        for(int j=0;j<4 && !driver.finish;j++) tick(0,0);
        pack_publish();
    }
    // A rival crossing the finish can now bump the stationary player.
    CHECK(driver.finish==2 && driver.place==4 && driver.checkpoint==0);
    CHECK(!driver.distance || (driver.hits && driver.distance<40*256));
    CHECK(JOB->passes>0);
    // A second of nitrous off the line wins a complete straight race on
    // either preset. The ROM controls its own nitrous allowance.
    for(int pro=0;pro<2;pro++) {
        start(pro);
        for(int f=0;f<2000 && !driver.finish;f++) {
            pack_plan();
            for(int j=0;j<4 && !driver.finish;j++)
                tick(1,driver.ticks<60);
            pack_publish();
        }
        CHECK(driver.finish==1 && driver.place==1 && driver.lap==1);
    }
}

// Rivals accelerate like the player's car. Only Pro uses all of its grip.
static void rivals(void) {
    start(1);
    for(int i=0;i<10;i++) CHECK(pack_pull[i]>=pack_pull[i+1] && pack_pull[i]<=52);
    CHECK(pack_pull[0]>20 && !pack_pull[10] && !driver.speed);
    int reached[2];
    for(int pro=0;pro<2;pro++) {
        start(pro);
        for(int i=1;i<PACK_PLAYER;i++) pack_cars[i].distance=LENGTH/2+i*20*256;
        driver.countdown=0;
        driver.lateral=-pack_edge(0);
        driver.distance=6*256;
        while(driver.ticks<60*8) {
            if(!(driver.ticks&3)) pack_plan();
            tick(1,0);
        }
        int gap=pack_cars[0].distance-driver.distance;
        CHECK(mag(gap)<14*256);
        for(int i=0;i<COURSE_COUNT;i++) course[i].bend=80;
        reached[pro]=drive_ai_plan(50*256,0,pro);
        CHECK(reached[pro]<=drive_ai_plan(50*256,0,1));
        for(int i=0;i<COURSE_COUNT;i++) course[i].bend=i<2?0:80;
        CHECK(drive_ai_plan(50*256,0,pro)>reached[pro]);
    }
    CHECK(reached[0]>25*256 && reached[0]<27*256);
    CHECK(reached[1]>31*256 && reached[1]<33*256);
}

static void isolate(void) {
    start(0);
    driver.countdown=0; driver.ticks=1;
    driver.distance=10*256;
    for(int i=0;i<PACK_PLAYER;i++) {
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
    CHECK(a->speed>v && a->speed<=v+a->accel+pack_pull[0]);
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
    // A push from the left at the tail turns the nose left, at the nose right.
    for(int end=-1;end<=1;end+=2) {
        isolate();
        a->distance=driver.distance+end*2*256;
        a->lateral=-400;
        a->side=3*256;
        pack_rank();
        CHECK(driver.side_speed>0 && driver.spin*end>5*256);
    }
    // A shunt on the left of the rear bumper turns the nose right.
    isolate();
    a->distance=driver.distance-4*256;
    a->lateral=-300;
    pack_rank();
    CHECK(driver.speed>0 && driver.spin>5*256 && driver.spin<=60*256);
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

static void civilians(void) {
    isolate();
    PackCar *a=pack_cars+3,*b=pack_cars+4,*c=pack_cars+5;
    pack_plan();
    CHECK(b->goal<a->goal && a->goal<c->goal);
    CHECK(a->lane<0 && b->lane>0 && c->lane<0);
    a->cooldown=0;
    pack_plan();
    CHECK(a->lane>0 && a->cooldown>=150);
    // A car overtaking from behind must suppress a lane change.
    c->cooldown=0;
    driver.distance=c->distance-35*256;
    driver.speed=48*256;
    pack_rank();
    pack_plan();
    CHECK(c->lane<0 && !c->cooldown);
    a->distance=driver.distance+6*256;
    a->speed=9*256;
    pack_plan();
    CHECK(c->lane<0);
    // Each civilian can be the nearest forward sensor.
    isolate();
    for(int i=3;i<PACK_PLAYER;++i) {
        driver.distance=pack_cars[i].distance-10*256;
        pack_publish();
        CHECK(JOB->traffic==pack_cars[i].distance);
        pack_cars[i].distance=driver.distance-15*256;
    }
    driver.distance=LENGTH;
    driver.lap=1; JOB->laps=2;
    pack_rank();
    for(int i=3;i<PACK_PLAYER;++i) {
        CHECK(pack_cars[i].distance>driver.distance+300*256);
        for(int j=0;j<i;++j)
            CHECK(mag(pack_gap(pack_cars[i].distance-pack_cars[j].distance))>=10*256);
    }
    isolate();
    a->distance=b->distance-7*256;
    b->speed=11*256;
    pack_plan();
    CHECK(a->goal<b->speed);
    // Every pair must have its own debounce bit, even the last slot.
    unsigned seen=0;
    for(int i=0;i<PACK_PLAYER;++i) for(int j=i+1;j<=PACK_PLAYER;++j) {
        unsigned key=0;
        pack_cars[i].distance=pack_cars[j].distance=20*256;
        pack_cars[i].lateral=pack_cars[j].lateral=0;
        pack_hit(i,j,&key);
        CHECK(key && !(key&(key-1)) && !(seen&key));
        seen|=key;
    }
    CHECK(seen==((1u<<21)-1));
}

static void lapped(void) {
    isolate();
    JOB->laps=3;
    PackCar *a=pack_cars;
    driver.speed=38*256;
    driver.distance=2*LENGTH+10*256;
    driver.lap=2;
    a->distance=14*256;
    pack_rank();
    CHECK(driver.place==1 && !driver.finish && JOB->contacts==1);
    CHECK(driver.speed<38*256 && a->speed>22*256);
    CHECK(pack_gap(a->distance-driver.distance)==1088);
    CHECK(driver.distance==2*LENGTH+10*256 && a->distance<LENGTH);
    // Contact on the opposite side of the start line, opponent ahead.
    isolate();
    JOB->laps=3;
    driver.distance=2*256;
    a->distance=LENGTH-2*256;
    pack_rank();
    CHECK(driver.place==4 && driver.speed>0 && JOB->contacts==1);
    CHECK(pack_gap(a->distance-driver.distance)==-1088);
    // Passing logic sees a blocker across the line too.
    isolate();
    a->distance=LENGTH-3*256;
    pack_cars[4].distance=8*256;
    pack_cars[4].speed=10*256;
    pack_plan();
    CHECK(mag(a->lane)>=700);
}

static void corner(void) {
    for(int sign=-1;sign<=1;sign+=2) {
        isolate();
        driver.speed=64*256;
        Drive guided=driver;
        for(int f=0;f<30;f++) {
            drive_step(&driver,1,0,0,sign*70,0,1200,LENGTH,1,-1,0);
            drive_step(&guided,1,0,sign,sign*70,0,1200,LENGTH,1,-1,0);
        }
        CHECK(-sign*driver.lateral>260);
        CHECK(mag(guided.lateral)<mag(driver.lateral));
        CHECK(driver.side_speed*sign<0);
    }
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

#ifdef COURSE_FINISH
/* The race ends at a line. The street behind it leads on to the start. */
static void sprint(void) {
    start(0);
    int open=drive_ai_plan(50*256,COURSE_FINISH-4,0);
    for(int i=COURSE_FINISH;i<COURSE_COUNT;i++) course[i].bend=160;
    CHECK(drive_ai_plan(50*256,COURSE_FINISH-4,0)==open);
    CHECK(drive_ai_plan(50*256,COURSE_FINISH+4,0)<open);
    CHECK(mag(pack_gap(LENGTH))==mag(LOOP-LENGTH) && !pack_gap(LOOP));
    for(int win=0;win<2;win++) {
        start(0);
        driver.distance=win*60*256; // A head start, or no throttle.
        for(int f=0;f<3000 && !driver.finish;f++) {
            pack_plan();
            for(int j=0;j<4 && !driver.finish;j++) tick(win,win);
            pack_publish();
        }
        CHECK(driver.finish==(win?1:2) && driver.place==(win?1:4));
        CHECK(win?driver.lap==1 && driver.distance-LENGTH<2*256:driver.distance<40*256);
    }
    // The others finish too. They stop before the street of the start.
    for(int f=0;f<900;f++) {
        pack_plan();
        for(int j=0;j<4;j++) { pack_step(); pack_rank(); }
    }
    for(int i=0;i<PACK_RIVALS;i++) {
        CHECK(pack_cars[i].done && !pack_cars[i].speed);
        CHECK(pack_cars[i].distance>=LENGTH && pack_cars[i].distance<COURSE_SEAM*2048);
    }
}
#endif

static void knockout_rules(void) {
    // The upstream synthetic drivers run at 40, 50, 45 and 35 m/s.
    // Local player in this harness is the fastest driver (slot 3).
    int v[4]={40,35,45,50},d[4]={0,0,0,0};
    ko_reset(&knockout);
    for(int t=1;t<=60;t++) {
        for(int i=0;i<4;i++) d[i]=t*v[i];
        CHECK(ko_rank(&knockout,1000,d[3]/1000,d)==1);
        if(t<25) CHECK(knockout.remaining==4);
        if(t==25) CHECK(knockout.out[1]==4 && d[1]<1000);
        if(t==45) CHECK(knockout.out[0]==3 && d[0]<2000);
    }
    CHECK(knockout.remaining==1 && knockout.out[2]==2 && !knockout.out[3]);
    // Exercise the actual race ranking, player loss, standings, collision
    // exclusion, visual expiry and a new full game with fresh state.
    for(int win=0;win<2;win++) {
        ko_reset(&knockout);
        elimination=1;
        start(0);
        JOB->laps=3;
        for(int i=0;i<60*240 && !driver.finish;i++) {
            if(!(i&3)) pack_plan();
            tick(win,win);
            if((i&3)==3) pack_publish();
            for(int j=0;j<3;j++) if(knockout.out[j]) {
                CHECK(pack_cars[j].done);
                CHECK(!ko_visible(&knockout,j) || knockout.age[j]<120);
            }
        }
        CHECK(driver.finish==(win?1:2));
        CHECK(driver.place==(win?1:4));
        CHECK(knockout.remaining==(win?1:3));
    }
    ko_reset(&knockout);
    CHECK(knockout.remaining==4 && knockout.last==-1);
    for(int i=0;i<4;i++) CHECK(!knockout.out[i]);
}

static void gather(int rivals,int civilians,int skill) {
    start(0);
    lineup.rivals=rivals;
    lineup.civilians=civilians;
    for(int i=0;i<rivals;i++) lineup.skill[i]=skill;
    pack_start();
}
static void run(int gas) {
    for(int f=0;f<3000 && !driver.finish;f++) {
        pack_plan();
        for(int j=0;j<4 && !driver.finish;j++) tick(gas,0);
        pack_publish();
    }
}
/* The races of the career have fewer cars, any skill, or only a clock. */
static void fewer(void) {
    for(int rivals=0;rivals<=PACK_RIVALS;rivals++) for(int civilians=0;civilians<=PACK_TRAFFIC;civilians++) {
        gather(rivals,civilians,SKILL_PRO/2);
        CHECK(driver.place==1+rivals);
        run(0);
        CHECK(driver.finish==(rivals?2:0) && driver.place==1+rivals);
        int order=0;
        for(int i=0;i<PACK_PLAYER;i++) {
            int here=i<PACK_RIVALS?i<rivals:i-PACK_TRAFFIC<civilians;
            CHECK((JOB->field[i].speed>=0)==here && (JOB->field[i].lateral==1<<15)==!here);
            if(i<rivals) order|=1<<pack_cars[i].done;
        }
        CHECK(order==(2<<rivals)-2); // Everyone has a place of their own.
        if(!rivals) CHECK(JOB->opponent==driver.distance-300*256);
        if(!civilians) CHECK(JOB->traffic==driver.distance+300*256 && !JOB->collisions);
    }
    int before=1<<30;
    for(int skill=SKILL_CLUB;skill<=SKILL_PRO;skill+=32) {
        gather(1,0,skill);
        for(int i=40;i<100;i++) course[i].bend=i&8?90:0;
        run(0);
        CHECK(driver.ticks<before);
        before=driver.ticks;
    }
    for(int win=0;win<2;win++) {
        gather(0,2,0);
        lineup.limit=win?60*60:60*5;
        run(1);
        CHECK(driver.finish==(win?1:2) && driver.place==1 && (driver.ticks==lineup.limit)==!win);
    }
}

/* What an event of the career puts on the street, and what its end brings. */
static void career(void) {
    static const int length[3]={3,1,4};
    CareerEvent *cup=table.event+5;
    memset(&table,0,sizeof table);
    memset(table.part_by,CAREER_NEVER,sizeof table.part_by);
    for(int i=0;i<CAREER_SLOTS;i++) table.event[i].kind=CAREER_NEVER;
    table.event[0].kind=0;
    table.final=100;
    *cup=(CareerEvent){.kind=KIND_TOURNAMENT,.stages=3,.rivals=3,.need={0,255,255,255,255,255},.traffic=1,
        .skill={{0,1,2},{3,4,5},{6,9,8}},.purse={100,200,300},.factor={64,256,256},.band=300,.name={"A","B","C"}};
    for(int i=0;i<3;i++) cup->laps[i]=(uint8_t)length[i];
    career_begin(&me,2);
    me.car=1;
    career_start(&event,5);
    /* The rivals' distances and the player's in three races. The player is second, first and third. */
    static const int metres[3][4]={{900,700,1500,1200},{100,90,80,200},{4000,3000,4100,3900}};
    for(int stage=0;stage<3;stage++) {
        CHECK(event.state==RUN_RACING && (int)event.stage==stage);
        start(0);
        career_lineup();
        pack_start();
        CHECK(JOB->laps==length[stage] && JOB->pro && lineup.rivals==3 && lineup.civilians==1 && lineup.dry);
        CHECK(lineup.skill[0]==171 && lineup.skill[1]==SKILL_PRO && lineup.skill[2]==228);
        CHECK(lineup.band==300 && lineup.points==256 && !lineup.limit && lineup.name[1][0]=='B');
        driver.place=1;
        for(int i=0;i<3;i++) {
            pack_cars[i].distance=metres[stage][i]*256;
            driver.place+=metres[stage][i]>metres[stage][3];
        }
        driver.finish=driver.place==1?1:2;
        career_settle();
        career_settle(); // Once is enough.
        if(event.state==RUN_NEXT) { ++event.stage; event.state=RUN_RACING; }
    }
    static const unsigned last[4]={2,4,1,3}, sum[4]={4+6+6,2+4+2,8+2+8,6+8+4};
    for(int i=0;i<4;i++) CHECK(event.place[i]==last[i] && event.points[i]==sum[i]);
    /* 18 points each, and the player wins the tie. */
    CHECK(event.state==RUN_WON && event.paid==300 && me.cash==300 && me.wins==1 && me.races==1 && career_won(&me,5));

    /* Those at the line come in their order, and then the others. */
    for(int order=0;order<2;order++) {
        cup->kind=0;
        me.level=0;
        me.fitted=part_set(0,PART_NITROUS,1);
        career_start(&event,5);
        start(1);
        career_lineup();
        pack_start();
        CHECK(!JOB->pro && lineup.points==64 && !lineup.dry && lineup.skill[2]==57);
        pack_cars[0].done=order?1:2; pack_cars[2].done=order?2:1;
        pack_cars[0].distance=pack_cars[2].distance=900*256;
        pack_cars[1].distance=100*256;
        driver.place=3;
        driver.finish=2;
        career_settle();
        CHECK(event.place[0]==(order?1u:2u) && event.place[2]==(order?2u:1u) && event.place[3]==3 && event.place[1]==4);
        CHECK(event.state==RUN_LOST && !event.paid && me.cash==300 && me.races==2u+order && me.wins==1);
    }
    /* A race against the clock has no other places. Only its limit decides. */
    cup->rivals=0;
    cup->limit[0]=3000;
    for(int win=0;win<2;win++) {
        career_start(&event,5);
        start(0);
        career_lineup();
        pack_start();
        CHECK(lineup.limit==3000 && driver.place==1);
        driver.finish=win?1:2;
        career_settle();
        CHECK(event.place[3]==1 && event.state==(win?RUN_WON:RUN_LOST) && event.paid==(win?100u:0u));
    }
    /* Out of a knockout by the number of cars that were left. */
    cup->rivals=3;
    cup->limit[0]=0;
    career_start(&event,5);
    start(0);
    career_lineup();
    ko_reset(&knockout);
    elimination=1;
    pack_start();
    knockout.out[1]=4; knockout.out[3]=3;
    pack_cars[0].distance=500*256; pack_cars[2].distance=600*256;
    driver.place=3;
    driver.finish=2;
    career_settle();
    CHECK(event.place[2]==1 && event.place[0]==2 && event.place[3]==3 && event.place[1]==4);
    elimination=0;
}

int main(int argc,char **argv) {
    if(argc!=2) return 2;
    if(!strcmp(argv[1],"grid")) grid();
    else if(!strcmp(argv[1],"plan")) plan();
    else if(!strcmp(argv[1],"rivals")) rivals();
    else if(!strcmp(argv[1],"contact")) contact();
    else if(!strcmp(argv[1],"ranking")) ranking();
    else if(!strcmp(argv[1],"civilians")) civilians();
    else if(!strcmp(argv[1],"lapped")) lapped();
    else if(!strcmp(argv[1],"corner")) corner();
    else if(!strcmp(argv[1],"knockout")) knockout_rules();
    else if(!strcmp(argv[1],"fewer")) fewer();
    else if(!strcmp(argv[1],"career")) career();
#ifdef COURSE_FINISH
    else if(!strcmp(argv[1],"sprint")) sprint();
#endif
    else return 2;
    return 0;
}
