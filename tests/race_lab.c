/* SPDX-License-Identifier: Apache-2.0
 * Whole races and drift events on this PC with the guest's own driving, rival,
 * contact and scoring code. scripts/race_lab.py writes course.h and car.h and
 * reads one row per run. Stand-ins replace the worker replies: pursuit,
 * caution and a nitrous tank. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NSFU_PACK 1
#define NSFU_DRIFT 1
#define PS1_GPU_BASE 0x10000u
#define BASE 0u /* physical_gap is unused in this standalone harness. */
#include "board.h"
#undef JOB
static volatile RaceBus bus;
#define JOB (&bus)
#include "course.h"
#include "street.h"
#include "driving.h"
#include "rival.h"
#include "drift_event.h"
#include "drift_score.h"
#include "knockout.h"
static Knockout knockout;
enum { DRAG = 4 };
static int mode, attack, solo, elimination;
static DriftEvent event;
static Drive driver;
static struct { unsigned lane,turn,pace,rival,avoidance; } w;
static int section(int distance) {
    int k = (distance >> 11)%COURSE_COUNT;
    return k < 0 ? k+COURSE_COUNT : k;
}
#include "pack.h"
#ifdef COURSE_HILLS
static int crash;
#define looks_back 0
#define facing(n) (n)
static int follow(int x, int goal, int rate) { return x+(goal-x)/(1<<rate); } /* Only for cameras. */
#include "jumps.h"
#else
#define jumps_pull() drive_road(&driver,course[section(driver.distance)].slope)
#define jumps_step()
#endif
static uint16_t presses[8192];
#define LINE_LOG presses
#include "line.h"

enum { STEPS = 64, GRACE = 60*60 }; /* A stuck car has a minute more than the field. */
static Drive past[STEPS];          /* What the driver sees, some steps late. */
static double pushed[STEPS];       /* Sideways m/s² the car felt. */
static int lane[STEPS];
static struct { int boost, tank, used, batch; double push; } run;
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
    int keys = (v < allowed-.4 && (!wide || v < 5)) | (v > allowed+1.2 ? 2 : 0) | (turn > 0 ? 8 : turn < 0 ? 4 : 0);
    if (keys == 1 && mag(course[section(seen->distance+32*256)].bend) < 60) keys |= 128;
    return keys;
}

/* The same person in a drift event. They look for a bend 0.7 s ahead, brake
 * and steer into it for 0.3 s, hold the slide for a while with power and the
 * key, catch it and rest until the next one. */
static int drifter(int step, double hold, double rest, int late) {
    static int turn, phase;
    static double until;
    const Drive *seen = past+(step < late ? 0 : (step-late)%STEPS);
    double now = step/60.0, v = metres(seen->speed);
    int bend = course[section(seen->distance+(int)(v*.7*256))].bend;
    if (driver.ticks < 2) until = phase = 0;
    if (!phase) {
        if (v < 21 || now < until || mag(bend) < 25) return person(step,12,late)&~128;
        phase = 1;
        turn = bend > 0 ? 1 : -1;
        until = now+.3;
    }
    double across = (metres(seen->lateral)+metres(seen->side_speed)*.8)*turn;
    if (phase == 1 && now > until) {
        phase = 2;
        until = now+hold;
    } else if (phase == 2 && (now > until || v < 14 || across > 1.8)) {
        phase = 3;
        until = now+.6;
    } else if (phase == 3 && (now > until || seen->slip_angle*turn < 4*256)) {
        phase = 0;
        until = now+rest;
    }
    if (phase == 1) return 2|(turn > 0 ? 8 : 4);
    if (phase == 2) return (metres(seen->speed-line_speed(seen)) > 3 ? 2 : 1)|(turn > 0 ? 8 : 4);
    return 1|(turn > 0 ? 4 : 8);
}

static void begin(int pro, int laps) {
    drive_init(&driver);
    memset(&w,0,sizeof w);
    memset((void *)&bus,0,sizeof bus);
    memset(&run,0,sizeof run);
    run.tank = 30;
    w.lane = 4; w.pace = 3;
    JOB->laps = laps; JOB->pro = pro; JOB->phase = 2;
    lineup_quick(pro);
#ifdef COURSE_HILLS
    jumps_restart();
#endif
#ifdef LAB_SKILL /* 0 to 256 for all three rivals, like in a career. */
    for (int i=0; i<PACK_RIVALS; i++) lineup.skill[i] = LAB_SKILL;
#endif
    pack_start();
}

static void look(int step) {
    past[step%STEPS] = driver;
    pushed[step%STEPS] = run.push;
    lane[step%STEPS] = line_target();
}

/* The order of the guest's update(): two steps per frame, workers and rival
 * plans on every second frame. The race goes on after anyone's finish. */
static void advance(int step, int keys, int laps) {
    if (!(step&3)) {
        run.boost = (keys&129) == 129 && !driver.countdown && run.tank;
        if (run.boost && !(++run.used&7)) --run.tank;
        if (!(++run.batch&3)) w.rival = bound((int)w.rival+(driver.distance > JOB->opponent ? 1 : -1),0,3);
        int bend = mag(course[section(driver.distance+24*256)].bend) >> 3;
        w.turn = bound((bend*bend) >> 4,0,15);
        pack_plan();
    }
    if (!driver.countdown) pack_step();
    int k = section(driver.distance), across = driver.side_speed;
    double v = metres(driver.speed);
    jumps_pull();
    drive_step(&driver,keys&1,!!(keys&2),!!(keys&8)-!!(keys&4),course[k].bend,0,pack_edge(k),
               LENGTH,laps,-1,run.boost && keys&1);
    jumps_step();
    run.push += (metres(driver.side_speed-across)*60+v*v*course[k].bend/8000-run.push)*.25;
    driver.finish = 0;
    pack_rank();
    driver.finish = 0;
    pack_publish();
}

/* trust 0 only holds the throttle, a negative one is the test driver of line.h. */
static int race_keys(int step, double trust, int late) {
    look(step);
    return driver.countdown || !trust ? 1 : trust < 0 ? line_keys(0) : person(step,trust,late);
}

static void race(double trust, int late, int pro, int laps) {
    int keys = 0, place = 0, finished = 0, waited = 0;
    double time = 0, slip = 0, top = 0, rival[PACK_RIVALS] = {0};
    begin(pro,laps);
    for (int step=0; (!place && waited < GRACE) || finished < PACK_RIVALS; step++) {
        int wanted = race_keys(step,trust,late);
        if (!(step&1)) keys = wanted;
        advance(step,keys,laps);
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
        waited += finished == PACK_RIVALS;
        top = fmax(top,metres(driver.speed)*3.6);
        if (driver.speed > 12*256) slip = fmax(slip,fabs(metres(driver.slip_angle)));
    }
    if (!place) {
        place = 4;
        time = driver.ticks/60.0;
    }
    int rails = driver.hits-(int)JOB->collisions, cars = (int)JOB->collisions;
    /* The same driver on an empty road. */
    solo = 1;
    begin(pro,laps);
    for (int step=0; driver.lap < laps && step < 60*600; step++) {
        int wanted = race_keys(step,trust,late);
        if (!(step&1)) keys = wanted;
        advance(step,keys,laps);
    }
    solo = 0;
    printf("%d %d %.2f %.2f %.2f %.2f %d %d %.0f %.1f %.2f\n",pro,place,time,rival[0],rival[1],rival[2],
           rails,cars,top,slip,driver.ticks/60.0);
}

/* A minute of Drift Attack in traffic, or a lap alone for the scorer of Drift
 * Track 2. A negative hold is the test driver. */
static void slides(int track, double hold, double rest, int late) {
    DriftScore score;
    int keys = 0, sliding = 0;
    attack = !track; solo = track;
    begin(0,1);
    driver.drifting = 1;
    drift_reset(&event);
    drift_score_reset(&score,0);
    for (int step=0; track ? !score.finished && step < 60*120 : event.ticks < DRIFT_DURATION; step++) {
        look(step);
        if (!(step&1)) keys = driver.countdown ? 1 : hold < 0 ? line_keys(0) : drifter(step,hold,rest,late);
        int hits = driver.hits, live = !driver.countdown;
        advance(step,keys,1);
        int foul = driver.hits != hits || driver.contact;
        if (live && track) drift_score_step(&score,driver.distance,driver.speed,driver.slip_angle,foul,driver.lap > 0);
        else if (live) drift_step(&event,driver.speed,driver.slip_angle,driver.drift,foul);
        sliding += mag(driver.slip_angle) > 5*256;
    }
    attack = solo = 0;
    printf("%d %d %d %d %d %.2f %.2f\n",track ? score.score : event.score,track ? 0 : drift_medal(event.score),
           track ? score.best_chain : event.best_chain,driver.hits-(int)JOB->collisions,(int)JOB->collisions,
           (double)sliding/driver.ticks,driver.ticks/60.0);
}

int main(int count, char **args) {
    int laps = atoi(args[2]);
    if (!strcmp(args[1],"race")) {
        for (int i=3; i+1<count; i+=2)
            for (int pro=0; pro<2; pro++) race(atof(args[i]),atoi(args[i+1]),pro,laps);
    } else {
        for (int i=3; i+2<count; i+=3)
            slides(!strcmp(args[1],"track"),atof(args[i]),atof(args[i+1]),atoi(args[i+2]));
    }
    return 0;
}
