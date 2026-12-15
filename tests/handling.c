/* SPDX-License-Identifier: Apache-2.0
 * Host regression of the 60 Hz guest driving model, using synthetic inputs. */
#include <stdio.h>
#include <stdlib.h>
#include "driving.h"

#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "handling.c line %d: %s\n", __LINE__, #test); exit(1); \
} } while (0)

static void start(Drive *d, int speed) {
    drive_init(d);
    d->countdown = 0;
    d->speed = speed*256;
}

static void step(Drive *d, int gas, int brake, int turn, int slope) {
    drive_road(d,slope);
    drive_step(d,gas,brake,turn,0,0,20*256,5000*256,1,0,0);
}

static void slide(void) {
    for (int direction=-1; direction<=1; direction+=2) {
        Drive d;
        start(&d,30);
        for (int i=0; i<12; ++i) step(&d,0,1,direction,0);
        CHECK(d.drift==256 && d.slip_angle==direction*14*256);
        CHECK(d.pitch < -256 && d.roll*direction < -256);
        CHECK(d.side_speed*direction>256 && d.lateral*direction>0);
        CHECK(d.speed<30*256 && d.speed>26*256);
        int initial=d.speed;
        Drive coast=d, counter=d;
        for (int i=0; i<8; ++i) {
            step(&coast,0,0,0,0);
            step(&d,1,0,0,0);
            step(&counter,1,0,-direction,0);
        }
        CHECK(!counter.drift && !counter.slip_angle);
        CHECK(d.drift>0 && d.drift<coast.drift);
        CHECK(d.side_speed*direction>counter.side_speed*direction);
        CHECK(d.speed>initial && d.pitch>0);
        for (int i=0; i<12; ++i) step(&d,1,0,0,0);
        CHECK(!d.drift && !d.slip_angle && d.speed>coast.speed);
        for (int i=0; i<120; ++i) step(&d,1,0,0,0);
        CHECK(!d.side_speed && !d.roll);
    }
}

static void load_transfer(void) {
    Drive gas, brake, turn, both;
    start(&gas,30);
    brake=turn=both=gas;
    for (int i=0; i<12; ++i) {
        step(&gas,1,0,0,0);
        step(&brake,0,1,0,0);
        step(&turn,1,0,1,0);
        step(&both,1,1,0,0);
    }
    CHECK(gas.pitch>0 && brake.pitch<0 && !gas.roll && !brake.roll);
    CHECK(brake.speed==both.speed);
    CHECK(turn.roll<0 && turn.side_speed>0 && turn.side_speed<4*256);
    CHECK(!turn.drift && !brake.drift);
    for (int i=0; i<240; ++i) step(&both,1,1,0,0);
    CHECK(!both.speed && !both.reverse_latch && !both.pitch);
    start(&brake,-9);
    step(&brake,1,1,0,0);
    CHECK(brake.speed>-9*256 && brake.speed<-8*256);
    start(&brake,11);
    for (int i=0; i<20; ++i) step(&brake,0,1,1,0);
    CHECK(!brake.drift && !brake.slip_angle);
}

static void suspension(void) {
    Drive flat, climb;
    start(&flat,30);
    climb=flat;
    step(&flat,1,0,0,0);
    step(&climb,1,0,0,20);
    CHECK(!flat.heave && climb.heave<0);
    for (int i=0; i<30; ++i) {
        step(&flat,1,0,0,0);
        step(&climb,1,0,0,20);
    }
    CHECK(climb.speed==flat.speed && climb.pitch>flat.pitch);
    CHECK(!climb.heave);
    step(&climb,1,0,0,-10);
    CHECK(climb.heave>0);
    for (int i=0; i<60; ++i) step(&climb,1,0,0,0);
    CHECK(!climb.heave && !climb.heave_rate);
}

static void recovery(void) {
    Drive d;
    start(&d,35);
    for (int i=0; i<12; ++i) step(&d,0,1,1,0);
    d.lateral=20*256;
    step(&d,0,1,1,32);
    CHECK(d.hits==1 && d.contact==1 && d.side_speed<0);
    CHECK(d.drift<=128 && d.drift>0);
    int prior=d.distance;
    drive_step(&d,0,0,0,0,1,20*256,5000*256,1,0,0);
    CHECK(d.distance==prior && d.cooldown==120 && !d.lateral);
    CHECK(!d.drift && !d.slip_angle && !d.roll && !d.pitch && !d.heave);
    CHECK(!d.roll_rate && !d.pitch_rate && !d.heave_rate && !d.grade);
}

static void stress(void) {
    Drive d;
    start(&d,90);
    unsigned state=1227;
    for (int i=0; i<30000; ++i) {
        if (!(i&7)) state=state*1664525u+1013904223u;
        int slope=(int)(state>>16)-32768;
        int width=(int)(state%5300)+320;
        drive_road(&d,slope);
        drive_step(&d,!!(state&3),!!(state&4),(int)((state>>8)%3)-1,
                   ((int)state%3100),0,width,60000*256,2,0,!!(state&8));
        CHECK(!d.finish && drive_mag(d.lateral)<=width);
        CHECK(d.drift>=0 && d.drift<=256 && drive_mag(d.slip_angle)<=14*256);
        CHECK(drive_mag(d.roll)<=768 && drive_mag(d.pitch)<=768);
        CHECK(drive_mag(d.heave)<=48 && drive_mag(d.grade)<=55);
    }
}

int main(void) {
    slide();
    load_transfer();
    suspension();
    recovery();
    stress();
    return 0;
}
