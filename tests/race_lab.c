/* SPDX-License-Identifier: Apache-2.0
 * Whole races on this PC with the guest's own driving, rival and contact code.
 * scripts/race_lab.py writes course.h and car.h and reads one row per race.
 * Stand-ins replace the worker replies: pursuit, caution and a nitrous tank. */
#include <math.h>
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
#include "course.h"
#define LENGTH (COURSE_COUNT*2048)
#include "driving.h"
#include "rival.h"
static Drive driver;
static struct { unsigned lane,turn,pace,rival,avoidance; } w;
static int section(int distance) {
    int k = (distance >> 11)%COURSE_COUNT;
    return k < 0 ? k+COURSE_COUNT : k;
}
#include "pack.h"
static uint16_t presses[8192];
#define LINE_LOG presses
#include "line.h"

enum { STEPS = 64, GRACE = 60*60 }; /* A stuck car has a minute more than the field. */
static Drive past[STEPS];          /* What the driver sees, some steps late. */
static double pushed[STEPS];       /* Sideways m/s² the car felt. */
static int lane[STEPS];
static double metres(int n) { return n/256.0; }

/* A person at the keyboard. They see the car late, trust a cornering speed,
 * brake at 8 m/s² for it and press a key when the car will be 0.8 m off its
 * line in 0.8 s. */
static int person(int step, double trust, int late) {
    static int turn;
    const double ahead = .8;
    int then = step < late ? 0 : (step-late)%STEPS;
    const Drive *seen = past+then;
    double v = metres(seen->speed), allowed = 95;
    int k = section(seen->distance);
    for (int i=0; i<40; i++) {
        double bend = mag(course[(k+i)%COURSE_COUNT].bend), distance = i*8-metres(seen->distance & 2047);
        double corner = sqrt(trust*8000/(bend > 1 ? bend : 1)), brake = sqrt(corner*corner+16*fmax(0,distance));
        if (brake < allowed) allowed = brake;
    }
    int soon = section(seen->distance+(int)(v*(ahead*.6+late/60.0)*256));
    double need = v*v*course[soon].bend/8000;
    double off = metres(seen->lateral-lane[then]) + metres(seen->side_speed)*ahead
        + .5*(pushed[then]-need)*ahead*ahead;
    double edge = turn && turn*off < 0 ? .32 : .8;
    turn = off > edge ? -1 : off < -edge ? 1 : 0;
    int wide = fabs(metres(seen->lateral)) > metres(pack_edge(k))-1.2;
    int keys = (v < allowed-.4 && !wide) | (v > allowed+1.2 ? 2 : 0) | (turn > 0 ? 8 : turn < 0 ? 4 : 0);
    if (keys == 1 && mag(course[section(seen->distance+32*256)].bend) < 60) keys |= 128;
    return keys;
}

/* The order of the guest's update(): two steps per frame, workers and rival
 * plans on every second frame. trust 0 only holds the throttle and a negative
 * one is the test driver of line.h. */
static void race(double trust, int late, int pro, int laps) {
    int keys = 0, boost = 0, tank = 30, used = 0, batch = 0, place = 0, finished = 0, alone = 0;
    double time = 0, slip = 0, push = 0, top = 0, rival[PACK_RIVALS] = {0};
    drive_init(&driver);
    memset(&w,0,sizeof w);
    memset((void *)&bus,0,sizeof bus);
    w.lane = 4; w.pace = 3;
    JOB->laps = laps; JOB->pro = pro; JOB->phase = 2;
    pack_start();
    for (int step=0; (!place && alone < GRACE) || finished < PACK_RIVALS; step++) {
        past[step%STEPS] = driver;
        pushed[step%STEPS] = push;
        lane[step%STEPS] = line_target();
        if (!(step&1)) keys = driver.countdown || !trust ? 1 : trust < 0 ? line_keys(0) : person(step,trust,late);
        if (!(step&3)) {
            boost = (keys&129) == 129 && !driver.countdown && tank;
            if (boost && !(++used&7)) --tank;
            if (!(++batch&3)) w.rival = bound((int)w.rival+(driver.distance > JOB->opponent ? 1 : -1),0,3);
            int bend = mag(course[section(driver.distance+24*256)].bend) >> 3;
            w.turn = bound((bend*bend) >> 4,0,15);
            pack_plan();
        }
        if (!driver.countdown) {
            pack_step();
            if (pro && driver.scrape > DRIVE_SCRAPE-8 && driver.speed > 256) driver.speed -= 24;
        }
        int k = section(driver.distance), across = driver.side_speed;
        double v = metres(driver.speed);
        drive_road(&driver,course[k].slope);
        drive_step(&driver,keys&1,!!(keys&2),!!(keys&8)-!!(keys&4),course[k].bend,0,pack_edge(k),
                   LENGTH,laps,-1,boost && keys&1);
        push += (metres(driver.side_speed-across)*60+v*v*course[k].bend/8000-push)*.25;
        /* The race goes on for the clock of everyone else. */
        driver.finish = 0;
        pack_rank();
        driver.finish = 0;
        if (!place && driver.lap >= laps) {
            place = driver.place;
            time = driver.ticks/60.0;
        }
        finished = 0;
        for (int i=0; i<PACK_RIVALS; i++) {
            if (pack_cars[i].distance < LENGTH*laps) continue;
            if (!rival[i]) rival[i] = driver.ticks/60.0;
            ++finished;
        }
        alone += finished == PACK_RIVALS;
        pack_publish();
        top = fmax(top,v*3.6);
        if (v > 12) slip = fmax(slip,fabs(metres(driver.slip_angle)));
    }
    if (!place) {
        place = 4;
        time = driver.ticks/60.0;
    }
    printf("%d %d %.2f %.2f %.2f %.2f %d %d %.0f %.1f\n",pro,place,time,rival[0],rival[1],rival[2],
           driver.hits-(int)JOB->collisions,(int)JOB->collisions,top,slip);
}

int main(int count, char **args) {
    int laps = atoi(args[1]);
    for (int i=2; i+1<count; i+=2)
        for (int pro=0; pro<2; pro++) race(atof(args[i]),atoi(args[i+1]),pro,laps);
    return 0;
}
