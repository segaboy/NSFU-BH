/* SPDX-License-Identifier: Apache-2.0
 * ARM60 adaptation of Michael Malura's re-nfsu drag_shift.cpp,
 * drag_race.cpp and vehicle.cpp. See NOTICE and docs/drag.md.
 * One live step per 1/60 s. Lane coordinates and velocities are Q8.
 */
#pragma once
#include "lanes.h"
enum { DR_SHORT=1, DR_GOOD, DR_PERFECT, DR_OVER, DR_DOWN, DR_BLOWN, DR_TOTAL };
/* The quality of the last upshift, the steps left of its push and the steps of
 * nitrous without a break. */
typedef struct { int quality, bonus, shot; } DragPush;
typedef struct {
    int lane, hold, rpm, grade, flash, shifts, perfect, top;
    int heat, critical, status, best, winner, lanes, launch, dodges;
    DragPush push;
} Drag;
static Drag drag;
#ifdef NSFU_HUB
static void style_step(int live,int nitro);
static void smoke_step(int gas,int brake,int nitro);
static void sounds_step(void);
#endif
/* A rival has the player's car and rules, with a gearbox and two seconds of
 * nitrous of its own. It uses GAS/256 of the engine and shifts up to MISS rpm
 * early. The start is an upshift too. */
#ifndef DRAG_GAS
#define DRAG_GAS 247
#endif
#ifndef DRAG_CLUB_MISS
#define DRAG_CLUB_MISS 1200
#endif
#ifndef DRAG_PRO_MISS
#define DRAG_PRO_MISS 300
#endif
/* Every other car keeps to a lane. Only the rivals use the rest. */
static struct { int lane, gear, point, tank, rem; DragPush push; } drag_box[PACK_PLAYER];
static unsigned drag_dice;

static inline int drag_window(int gear,int pro) {
    static const int window[4][6]={{560,360,175,160,140,140},{600,400,230,220,160,160},
                                   {850,550,300,250,200,180},{1100,750,400,325,290,230}};
    int base=window[NSFU_DRAG_CLASS][bound(gear,0,5)];
    return pro?(3*base)>>1:3*base;
}
static inline int drag_quality(int rpm,int gear,int pro) {
    int diff=40*(rpm-drive_target_rpm[gear]), width=drag_window(gear,pro);
    if(diff<=-38*width) return 0;
    if(diff< -19*width) return 50;
    if(diff<=0) return 85;
    return diff<2*width?100:-100;
}
static int drag_wheel_rpm(void) {
    return driver.gear?bound((driver.speed*drive_spin_q5[driver.gear-1]+4096)>>13,
                              NSFU_IDLE,NSFU_REDLINE+1200):drag.rpm;
}
static void drag_shift(int down) {
    int gear=driver.gear;
    if(down) {
        if(!gear) return;
        driver.gear--;
        drag.grade=DR_DOWN;
        drag.push.bonus=drag.push.quality=0;
    } else {
        if(gear>=NSFU_GEARS) return;
        int q=drag_quality(drag.rpm,gear,JOB->pro);
        drag.push.quality=q;
        drag.grade=q>50?DR_PERFECT:q>0?DR_GOOD:q<0?DR_OVER:DR_SHORT;
        ++drag.shifts;
        if(q>50) ++drag.perfect;
        if(!gear && !driver.ticks) drag.launch=drag.grade;
        drag.push.bonus=30;
        ++driver.gear;
    }
    drag.flash=37;
    drag.rpm=drag_wheel_rpm();
}

// Heat units are 1/1200. +7 and -2 per step give +0.35/s and -0.10/s.
static void drag_temperature(void) {
    int hot=driver.gear && drag.rpm>=NSFU_REDLINE &&
        !(driver.gear==1 && drag.push.bonus && drag.push.quality>0);
    drag.heat=bound(drag.heat+(hot?7:-2),0,1200);
    drag.critical=drag.heat>=1140?drag.critical+1:0;
    if(drag.critical>60) drag.status=DR_BLOWN;
}

/* Can a racer get past a car in this lane here? The lane beside it has to go on
 * for a while, or they could not come back. */
static int drag_beside(int lane,int distance) {
    for(int side=-1;side<=1;side+=2) {
        int next=lane+side;
        if((unsigned)next<4 && drag_open(next,distance,1)>DRAG_PASS && !drag_wall(side<0?next:lane,distance,0)) return 1;
    }
    return 0;
}
/* A slow car needs a lane that stays open until everyone has passed it, and a
 * way past it wherever that can be. The quickest racer meets it after 5/4 of its
 * start or later, the slowest before 13/8 of it and 125 m. */
static int drag_fair(int lane,int start) {
    int from=start+(start>>2), to=start+((5*start)>>3)+125*256;
    if(to>LENGTH-DRAG_PASS) to=LENGTH-DRAG_PASS; // Who passes it later than that has finished.
    if(from<to && !drag_beside(lane,from)) return 0;
    for(unsigned j=0;j<sizeof(drag_closures)/sizeof(*drag_closures);j++) {
        const short *z=drag_closures[j];
        if((z[2]>>lane&1) && z[1]*256>start && z[0]*256<to+DRAG_PASS) return 0;
        // The way past can only end where a lane closes or a wall begins.
        int at=(z[0]-z[3])*256-DRAG_PASS;
        if(at>from && at<to && !drag_beside(lane,at)) return 0;
    }
    for(unsigned j=0;j<sizeof(drag_walls)/sizeof(*drag_walls);j++) {
        int at=drag_walls[j][0]*256;
        if(at>from && at<to && !drag_beside(lane,at)) return 0;
    }
    return 1;
}
/* Where slow car 0, 1 or 2 starts, and its lane. It may start up to 300 m
 * earlier than it should. Without a fair place it stays away. */
static int drag_slow(int slow,int *lane) {
    for(int early=0;early<4;early++) {
        int start=(500+325*slow-100*early)*256;
        for(int i=1;i<=4;i++) if(drag_fair(*lane=(slow+i)&3,start)) return start;
    }
    return RUNOUT;
}

static void drag_setup(void) {
    drag.lane=3;
    drag.rpm=NSFU_IDLE;
    drag.hold=drag.grade=drag.flash=drag.shifts=drag.perfect=drag.top=0;
    drag.heat=drag.critical=drag.status=drag.winner=drag.lanes=0;
    drag.launch=drag.dodges=drag.best=0;
    drag.push=(DragPush){0};
    drag_dice=0;
    JOB->laps=1;
#ifdef NSFU_RECORDS
    if(circuit>=0) drag.best=*record_run(RECORDS,circuit,JOB->pro!=0);
#endif
    driver.lateral=drag_center(drag.lane,0);
    driver.place=1;
    PackCar *p=pack_cars+PACK_PLAYER;
    p->distance=p->speed=0;
    p->lateral=driver.lateral;
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        int lane=i+PACK_RIVALS-lineup.rivals, slow=i-PACK_TRAFFIC; // Fewer rivals start next to the player.
        c->distance=0;
        if(slow>=0) {
            c->distance=drag_slow(slow,&lane);
            c->speed=(14+2*slow)*256;
            c->done=c->distance==RUNOUT;
        }
        drag_box[i].lane=lane;
        drag_box[i].gear=drag_box[i].rem=0;
        drag_box[i].tank=lineup.dry?0:120;
        drag_box[i].push=(DragPush){0};
        c->lateral=c->lane=drag_center(lane,c->distance);
    }
    pack_publish();
}

/* How far a car gets in a lane at its speed, and the pace of the car that it
 * then runs into. A car beside it leaves no room at all. */
static int drag_room(int id,int lane,int *pace) {
    const PackCar *c=pack_cars+id;
    int here=id==PACK_PLAYER?drag.lane:drag_box[id].lane;
    int best=drag_open(lane,c->distance,lane!=here), stride=bound(c->speed,16*256,96*256)>>2;
    *pace=0;
    for(int j=0;j<=PACK_PLAYER;j++) {
        const PackCar *o=pack_cars+j;
        int gap=o->distance-c->distance, closing=(c->speed-o->speed)>>2, way=0;
        if(j==id || o->done || gap<=-8*256 || (gap>8*256 && closing<=0)) continue;
        if(mag(o->lateral-drag_center(lane,o->distance))>=600) continue;
        for(gap-=8*256;gap>0 && way<best;gap-=closing) way+=stride;
        if(way<best) { best=way; *pace=o->speed; }
    }
    return best;
}
/* Where a lane ends, one of two cars side by side has to let the other in. The
 * one behind lifts. The player goes first in a tie. */
static int drag_merge(int id) {
    const PackCar *c=pack_cars+id;
    int lane=drag_box[id].lane, ends=drag_open(lane,c->distance,1)<DRAG_SIGHT;
    for(int j=0;j<=PACK_PLAYER;j++) {
        const PackCar *o=pack_cars+j;
        int other=j==PACK_PLAYER?drag.lane:drag_box[j].lane, ahead=o->distance-c->distance+(j<id);
        if(j==id || o->done || (j>=PACK_RIVALS && j<PACK_PLAYER) || mag(other-lane)!=1) continue;
        if(ahead>(j==PACK_PLAYER?-256:0) && ahead<9*256 && (ends || drag_open(other,o->distance,1)<DRAG_SIGHT))
            return bound(o->speed-6*256,10*256,96*256);
    }
    return 96*256;
}
/* At 10 Hz a rival picks a lane next to its own and decides if it must brake. */
static void drag_think(int i) {
    PackCar *c=pack_cars+i;
    int lane=drag_box[i].lane, pick=lane, pace, best=drag_room(i,lane,&pace);
    if(best<3*c->speed || best<20*256) for(int side=-1;side<=1;side+=2) {
        int next=lane+side, other;
        if((unsigned)next>=4 || drag_wall(side<0?next:lane,c->distance,(3*c->speed)>>2)) continue;
        int room=drag_room(i,next,&other);
        if(room>best+8*256) { best=room; pace=other; pick=next; }
    }
    drag_box[i].lane=pick;
    c->goal=drag_merge(i);
    // The brakes take 20 m/s in a second.
    int over=(c->speed-pace)>>8;
    if(best<DRAG_SIGHT && over>0 && over*(c->speed>>8)>40*((best>>8)-8)) c->goal=bound(pace,6*256,c->goal);
}
/* Q8 m/s per second behind the engine's force. A good upshift and the first
 * half second of nitrous push harder. A hot engine gives less. */
static int drag_push(DragPush *p,int force,int gear,int boost,int heat) {
    if(p->bonus) {
        if(p->quality>0) force+=force*p->quality*p->bonus/1500;
        else if(p->quality<0 && gear>1) force=force*35/100;
        --p->bonus;
    }
    p->shot=boost?p->shot+1:0;
    int kick=boost && p->shot<=30;
    if(kick) force+=force>>1;
    if(heat>840) force=force*(1200-heat)/396;
    return bound(force,0,kick?15*256:12*256);
}
/* Where a rival gives up its gear. */
static void drag_point(int i) {
    int gear=drag_box[i].gear;
    drag_dice=drag_dice*1664525u+1013904223u;
    drag_box[i].point=drive_target_rpm[gear]-
        (int)(((drag_dice>>16)*(unsigned)rival_blend(DRAG_CLUB_MISS,DRAG_PRO_MISS,lineup.skill[i]))>>16);
}
static int drag_drive(int i,int speed) {
    static Drive car;
    int gear=drag_box[i].gear, rpm=gear?(speed*drive_spin_q5[gear-1]+4096)>>13:NSFU_REDLINE;
    if(!gear) drag_point(i);
    if(gear<NSFU_GEARS && rpm>=drag_box[i].point) {
        drag_box[i].push.quality=drag_quality(drag_box[i].point,gear,JOB->pro);
        drag_box[i].push.bonus=30;
        drag_box[i].gear=++gear;
        drag_point(i);
    }
    car.gear=gear;
    car.speed=speed;
    int boost=gear>=3 && drag_box[i].tank;
    if(boost) --drag_box[i].tank;
    int force=drag_push(&drag_box[i].push,drive_force(&car,1,boost),gear,boost,0);
    return (force*DRAG_GAS)>>8;
}
static void drag_rivals(void) {
    // All decide before anyone moves, or two cars side by side both see the other ahead.
    if(driver.ticks%6==1) for(int i=0;i<PACK_RIVALS;i++) if(!pack_cars[i].done) drag_think(i);
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        if(pack_absent(i) || c->distance>=RUNOUT) continue;
        int before=drag_center(drag_box[i].lane,c->distance);
        if(c->done) c->speed-=bound(c->speed-20*256,0,28); // It rolls on behind the line.
        else if(i<PACK_RIVALS) {
            int push=drag_drive(i,c->speed)-drive_air(c->speed);
            if(c->speed>c->goal) c->speed-=bound(c->speed-c->goal,0,85);
            else c->speed=bound(c->speed+drive_integral(push,&drag_box[i].rem),0,96*256);
            c->side=bound((before-c->lateral)*5,-6*256,6*256);
            c->lateral+=drive_integral(c->side,&c->side_rem);
        }
        c->distance+=drive_integral(c->speed,&c->forward_rem);
        c->lane=drag_center(drag_box[i].lane,c->distance);
        c->lateral+=c->lane-before;
        if(!c->done && c->distance>=LENGTH) {
            c->done=i<PACK_RIVALS?pack_home():1;
            if(i<PACK_RIVALS && !drag.winner) drag.winner=driver.ticks;
        }
    }
}

static void drag_lane_input(int turn) {
    if(!turn || driver.speed<2*256) { drag.hold=0; return; }
    if(turn*drag.hold<=0) drag.hold=0;
    // Tap for one lane. Repeat a held direction after 400 ms.
    if(!drag.hold || mag(drag.hold)>=24) {
        int lane=bound(drag.lane+turn,0,3);
        if(lane!=drag.lane && drag_wall(turn<0?lane:drag.lane,driver.distance,(3*driver.speed)>>2)) lane=drag.lane;
        if(lane!=drag.lane) ++drag.lanes;
        drag.lane=lane;
        drag.hold=0;
    }
    drag.hold+=turn;
}
/* Without the wheels the engine turns as fast as the pedal says. */
static int drag_revs(int gas) {
    int to=NSFU_IDLE+((NSFU_REDLINE-NSFU_IDLE)*drive_part(&driver,DRIVE_GAS,gas)>>8);
    return drag.rpm<to?bound(drag.rpm+145,NSFU_IDLE,to):bound(drag.rpm-100,to,NSFU_REDLINE);
}
static void drag_player(int gas,int brake,int turn,int boost) {
    int prev=driver.distance;
    drag_lane_input(turn);
    int middle=drag_center(drag.lane,prev), want=bound(6*(middle-driver.lateral),-7*256,7*256);
    driver.side_speed+=bound(want-driver.side_speed,-118,118);
    driver.lateral+=drive_integral(driver.side_speed,&driver.side_rem);
    // Along its lane the car also follows the way that the lane itself drifts.
    driver.steer=driver.side_speed*2+(drag_center(drag.lane,prev+2048)-middle)*7;
    driver.heading=driver.steer-(driver.steer>>3);
    driver.roll=-(driver.side_speed>>2);
    gas=drive_part(&driver,DRIVE_GAS,gas);
    int force=drag_push(&drag.push,driver.gear?drive_pull(&driver,gas,boost):0,driver.gear,boost,drag.heat);
    int resist=(((driver.speed*driver.speed)>>12)*NSFU_DRAG_Q20)>>16;
    if(brake) resist+=256+11*drive_part(&driver,DRIVE_STOP,brake);
    else resist+=256-gas;
    driver.speed=bound(driver.speed+drive_integral(force-resist,&driver.speed_rem),0,96*256);
    driver.distance+=drive_integral(driver.speed,&driver.distance_rem);
    driver.lateral+=drag_center(drag.lane,driver.distance)-middle;
    drag.rpm=driver.gear?drag_wheel_rpm():drag_revs(gas);
    drag_temperature();
    int kmh=drive_kmh(&driver);
    if(kmh>drag.top) drag.top=kmh;
    if(drag_shut(drag_lane(driver.lateral,driver.distance),driver.distance)) drag.status=DR_TOTAL;
    for(unsigned j=0;j<sizeof(drag_closures)/sizeof(*drag_closures);j++) {
        int end=drag_closures[j][1]*256;
        if(prev<end && driver.distance>=end) ++drag.dodges;
    }
    drive_score(&driver,prev,LENGTH,1,-1);
}

static void drag_contact(void) {
    PackCar *p=pack_cars+PACK_PLAYER;
    p->distance=driver.distance; p->lateral=driver.lateral;
    p->speed=driver.speed; p->side=driver.side_speed;
    int barrier=drag.status==DR_TOTAL;
    unsigned active=0;
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        if(c->done || mag(c->distance-p->distance)>=1088 || mag(c->lateral-p->lateral)>=448) continue;
        if(mag(p->speed-c->speed)>=35*256) drag.status=DR_TOTAL;
        pack_hit(i,PACK_PLAYER,&active);
    }
    pack_touch=active;
    driver.speed=bound(p->speed,0,96*256);
    driver.lateral=bound(p->lateral,drag_center(0,driver.distance)-156,drag_center(3,driver.distance)+156);
    driver.side_speed=p->side;
    driver.place=1;
    for(int i=0;i<lineup.rivals;i++) if(pack_cars[i].distance>driver.distance || pack_cars[i].done) ++driver.place;
    if(drag.status) {
        driver.finish=2;
        driver.place=1+lineup.rivals;
        if(barrier) { ++driver.hits; ++JOB->collisions; }
        if(drag.status==DR_TOTAL) driver.speed=0;
    } else if(driver.lap) {
        driver.finish=driver.place==1?1:2;
        if(!drag.best || driver.ticks<drag.best) {
            drag.best=driver.ticks; new_record=1;
#ifdef NSFU_RECORDS
            if(circuit>=0) *record_run(RECORDS,circuit,JOB->pro!=0)=drag.best;
#endif
        }
    }
}

// Once per displayed frame. A new press shifts at the start of that frame.
static void drag_frame(int down,int gas,int brake,int turn) {
    if(drive_part(&driver,DRIVE_WHEEL,turn)<128) turn=0; // A stick picks a lane from halfway on.
    if(!driver.countdown && (down&512)) drag_shift(brake);
    for(int i=0;i<FRAME_STEPS && !driver.finish;i++) {
        if(driver.countdown) {
            drag.rpm=drag_revs(gas);
            drag_dice=drag_dice*31+(unsigned)drag.rpm; // Another start brings other rivals.
            if(!--driver.countdown) drag_shift(0);
            continue;
        }
        ++driver.ticks;
        if(drag.flash) --drag.flash;
        drag_rivals();
        drag_player(gas,brake,turn,JOB->boosting);
        drag_contact();
#ifdef NSFU_HUB
        style_step(1,0);
        smoke_step(gas,brake,0);
        sounds_step();
#endif
    }
    pack_publish();
}
