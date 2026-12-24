/* SPDX-License-Identifier: Apache-2.0
 * Whole drag races on this PC with the guest's own driving, rival and shift
 * code. scripts/race_lab.py writes course.h and car.h and reads one row per
 * driver and difficulty. A stand-in replaces the worker with the bottle. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NSFU_PACK 1
#define NSFU_DRAG_COURSE 1
#define NSFU_DRIFT 1
#define PS1_GPU_BASE 0x10000u
#define BASE 0u /* physical_gap is unused in this standalone harness. */
#include "board.h"
#undef JOB
static volatile RaceBus bus;
#define JOB (&bus)
#include "course.h"
#include "street.h"
#ifndef NSFU_GEARS
/* A made-up car with a peak of torque in the middle of its range. */
#define NSFU_GEARS 5
#define NSFU_IDLE 900
#define NSFU_REDLINE 7800
#define NSFU_DRAG_Q20 260
#define NSFU_RPM_SCALE 2100
#define NSFU_NITRO_SCALE 2300
#define NSFU_STEER_Q8 256
#define NSFU_DRAG_CLASS 1
static const int drive_target_rpm[] = {4700,7400,7400,7400,7400,7800};
static const int drive_spin_q5[] = {12200,7440,5150,3890,3050};
static const int drive_shift_kmh[] = {63,103,149,197,1024};
static const int drive_nitro_q8[] = {820,680,560,470,400};
#define PULL(x) x*5/8,x*3/4,x*7/8,x*15/16,x,x,x*15/16,x*13/16,x*5/8
static const int drive_force_q8[] = {PULL(2300),PULL(1950),PULL(1420),PULL(1060),PULL(830)};
#endif
#include "driving.h"
#include "rival.h"
static Drive driver;
static struct { unsigned lane,turn,pace,rival,avoidance; } w;
static int section(int distance) { return bound(distance>>11,0,COURSE_COUNT-1); }
#include "knockout.h"
static Knockout knockout;
enum { DRAG = 4 };
static int mode = DRAG, attack, solo, elimination, new_record;
#include "pack.h"
#include "drag.h"
static uint16_t presses[8192];
#define LINE_LOG presses
static struct { int chain; } event;
#include "line.h"

/* error is the spread of the key presses in seconds, or -1 for src/line.h, and
 * lapse the chance of a bigger miss. habit 0 never uses nitrous, 1 empties the
 * bottle once in some gear and 2 does so from third gear on whenever half of it
 * is back. */
typedef struct { double error, lapse; int habit; } Person;
static struct { double late; int gear, rpm, pressed, spray, first, hold; } mind;
static struct { int level, clock, boost; } bottle;
static unsigned dice;
static double chance(void) {
    dice = 1664525u*dice+1013904223u;
    return (dice >> 8)/16777216.0;
}
/* The next key press is this many steps late, or early. */
static void decide(const Person *who) {
    double sum = -6;
    for (int i=0; i<12; i++) sum += chance();
    mind.late = 60*sum*who->error;
    if (chance() < who->lapse) mind.late += chance() < .5 ? 24 : -24;
}
/* They aim at the last part of the green band. */
static double aim(int gear) {
    return drive_target_rpm[gear]-(gear < NSFU_GEARS ? .15*drag_window(gear,JOB->pro) : 0);
}

static int person(const Person *who) {
    int press = 1, rise = drag.rpm-mind.rpm;
    mind.rpm = drag.rpm;
    if (driver.countdown) return driver.countdown <= (aim(0)-NSFU_IDLE)/145-mind.late;
    if (driver.gear != mind.gear) {
        mind.gear = driver.gear;
        mind.pressed = 0;
        decide(who);
    }
    if (driver.gear < NSFU_GEARS && drag.flash < 30) {
        double steps = (aim(driver.gear)-drag.rpm)/(rise > 0 ? rise/2.0 : 1);
        /* The red lamp of a waiting engine wakes everyone. */
        if (steps <= -mind.late || drag.heat > 300) press |= 512;
        if (mind.pressed) press &= ~512;
        mind.pressed = !!(press&512);
    }
    if (who->habit && driver.gear >= mind.first) {
        if (bottle.level >= 15 && (who->habit > 1 || !mind.spray)) mind.spray = 1;
        if (!bottle.level && mind.spray == 1) mind.spray = who->habit > 1 ? 0 : 2;
        if (mind.spray == 1) press |= 128;
    }
    /* Three seconds ahead they see a closed lane or a slow car. In the last
     * second they push into an open lane, whoever drives there, or brake. */
    int pace, other, room = drag_room(PACK_PLAYER,drag.lane,&pace);
    if (mind.hold) --mind.hold;
    else if (room < 3*driver.speed && driver.speed > 4*256) {
        int pick = 0;
        for (int side=-1; side<=1; side+=2) {
            int next = drag.lane+side;
            if ((unsigned)next >= 4 || drag_wall(side < 0 ? next : drag.lane,driver.distance,driver.speed)) continue;
            int gap = drag_room(PACK_PLAYER,next,&other);
            if (gap > room+8*256) {
                room = gap;
                pick = side;
            }
        }
        for (int side=-1; side<=1 && !pick; side+=2)
            if ((unsigned)(drag.lane+side) < 4 && drag_open(drag.lane,driver.distance,1) < driver.speed &&
                drag_open(drag.lane+side,driver.distance,1) > 2*driver.speed) pick = side;
        if (pick) {
            press |= pick < 0 ? 4 : 8;
            mind.hold = 8;
        } else if (room < driver.speed && pace < driver.speed) press = 2;
    }
    return press;
}

static void race(const Person *who, int pro, int runs) {
    int wins = 0, lost = 0;
    double place = 0, time = 0, rival = 0, perfect = 0, top = 0;
    for (int run=0; run<runs; run++) {
        int previous = 0;
        dice = run*7919u+17;
        for (int i=0; i<4; i++) chance();
        memset((void *)&bus,0,sizeof bus);
        memset(&w,0,sizeof w);
        memset(&mind,0,sizeof mind);
        memset(&bottle,0,sizeof bottle);
        bottle.level = 30;
        mind.first = who->habit == 1 ? 2+(int)(chance()*4) : 3;
        decide(who);
        drive_init(&driver);
        JOB->pro = pro;
        lineup_quick(pro);
#ifdef LAB_SKILL /* 0 to 256 for all three rivals, like in a career. */
        for (int i=0; i<PACK_RIVALS; i++) lineup.skill[i] = LAB_SKILL;
#endif
        w.lane = 4; w.pace = 3;
        pack_start();
        drag_setup();
        for (int frame=0; frame<60*60 && !driver.finish; frame++) {
            PackCar *p = pack_cars+PACK_PLAYER;
            p->distance = driver.distance; p->lateral = driver.lateral; p->speed = driver.speed;
            JOB->phase = driver.countdown ? 1 : 2;
            JOB->boost = bottle.level;
            int now = who->error < 0 ? line_keys(0) : person(who), down = now&~previous;
            previous = now;
            if (!(frame&1)) {
                /* Two seconds of nitrous, and sixteen to fill the bottle. */
                if (now&128) bottle.level -= bottle.level > 0;
                else if (!(++bottle.clock&7) && bottle.level < 30) ++bottle.level;
                bottle.boost = now&128 && bottle.level && driver.gear;
            }
            JOB->boosting = bottle.boost;
            drag_frame(down,now&1,0,!!(now&8)-!!(now&4));
        }
        double clock = driver.ticks/60.0;
        while (!drag.winner) { ++driver.ticks; drag_rivals(); }
        wins += driver.finish == 1;
        lost += drag.status != 0;
        place += driver.place;
        time += clock;
        rival += drag.winner/60.0;
        perfect += drag.shifts ? (double)drag.perfect/drag.shifts : 0;
        top += drag.top;
    }
    printf("%d %d %d %.2f %.2f %.2f %.2f %d %.0f\n",pro,runs,wins,place/runs,time/runs,rival/runs,
           perfect/runs,lost,top/runs);
}

int main(int count, char **args) {
    (void)pack_plan; (void)pack_step; (void)pack_rank;
    for (int i=2; i+2<count; i+=3) {
        Person who = {atof(args[i]),atof(args[i+1]),atoi(args[i+2])};
        for (int pro=0; pro<2; pro++) race(&who,pro,atoi(args[1]));
    }
    return 0;
}
