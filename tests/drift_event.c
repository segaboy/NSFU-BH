/* SPDX-License-Identifier: Apache-2.0
 * Test the event clock, score and real synthetic guest brake slides. */
#include <assert.h>
#include <stdio.h>
#include "driving.h"
#include "drift_event.h"

static void coast(DriftEvent *e,int ticks) {
    for (int i=0;i<ticks;++i) drift_step(e,30*256,0,0,0);
}

static void scoring(void) {
    DriftEvent e;
    drift_reset(&e);
    drift_step(&e,-20*256,12*256,256,0);
    drift_step(&e,10*256-1,12*256,256,0);
    drift_step(&e,30*256,895,256,0);
    drift_step(&e,30*256,12*256,63,0);
    assert(e.ticks==4 && !e.score && !e.chain && !e.grace);
    drift_step(&e,10*256,896,64,0);
    assert(e.chain==2 && e.grace==72 && e.multiplier==1);
    coast(&e,5);
    drift_step(&e,32*256,8*256,128,0);
    assert(e.chain==11 && e.multiplier==1);
    coast(&e,6);
    drift_step(&e,32*256,8*256,128,0);
    assert(e.chain==29 && e.multiplier==2);
    drift_step(&e,32*256,-8*256,128,0);
    assert(e.chain==56 && e.multiplier==3);
    coast(&e,71);
    assert(!e.score && e.grace==1 && !e.best_chain);
    coast(&e,1);
    assert(e.score==56 && e.banked==56 && e.best_chain==56);
    assert(e.message==DRIFT_BANK && e.flash==45 && !e.chain && e.multiplier==1);
    coast(&e,45);
    assert(!e.flash && e.message==DRIFT_NONE);
    for (int i=0;i<6;++i) drift_step(&e,32*256,(i&1)?2048:-2048,160,0);
    assert(e.multiplier==5 && e.chain==180);
    drift_step(&e,32*256,2048,160,1);
    assert(!e.chain && e.lost==180 && e.message==DRIFT_LOST);
    assert(e.score==56 && e.best_chain==56 && e.multiplier==1);
    drift_step(&e,32*256,2048,160,0);
    assert(!e.chain);
    coast(&e,1);
    drift_step(&e,32*256,2048,160,0);
    coast(&e,71);
    drift_step(&e,0,0,0,1);
    assert(e.score==56 && e.lost==9 && !e.chain);
    assert(drift_medal(DRIFT_BRONZE-1)==0 && drift_medal(DRIFT_BRONZE)==1);
    assert(drift_medal(DRIFT_SILVER-1)==1 && drift_medal(DRIFT_SILVER)==2);
    assert(drift_medal(DRIFT_GOLD-1)==2 && drift_medal(DRIFT_GOLD)==3);
}

static void time_up(void) {
    DriftEvent e;
    drift_reset(&e);
    coast(&e,3598);
    drift_step(&e,32*256,2048,160,0);
    assert(e.ticks==3599 && e.chain==9 && !e.score);
    DriftEvent bad=e;
    drift_step(&bad,32*256,2048,160,1);
    assert(!bad.score && !bad.chain && bad.lost==9 && bad.message==DRIFT_LOST);
    drift_step(&e,32*256,2048,160,0);
    assert(e.ticks==3600 && !e.chain && e.score==18 && e.best_chain==18);
    drift_step(&e,32*256,2048,160,1);
    assert(e.ticks==3600 && e.score==18 && !e.lost && e.message==DRIFT_BANK);
    drift_reset(&e);
    for (int i=0;i<3600;i++) drift_step(&e,96*256,(i&1)?3584:-3584,256,0);
    assert(e.score==27*(3600*5-10) && !e.chain);
}

static void drive(Drive *car,DriftEvent *e,int brake,int direction,int ticks) {
    for (int i=0;i<ticks;++i) {
        drive_step(car,!brake,brake,direction,0,0,12*256,5000*256,1,0,0);
        drift_step(e,car->speed,car->slip_angle,car->drift,car->contact);
    }
}

/* Six short slides in turn, each with a fifth of a second on the brakes.
 * They earn bronze. */
static int link(int sign,int drifting) {
    Drive car;
    DriftEvent e;
    drive_init(&car);
    car.countdown=0;
    car.drifting=drifting;
    drift_reset(&e);
    drive(&car,&e,0,0,300);
    assert(car.speed>24*256 && !e.score && !e.chain);
    for (int i=0;i<6;i++) {
        int turn=(i&1)?-sign:sign;
        drive(&car,&e,1,turn,12);
        drive(&car,&e,0,turn,12);
        drive(&car,&e,0,-turn,8);
        drive(&car,&e,0,0,48);
        if (drifting) assert(!car.hits && e.chain && !e.score && e.multiplier==(i<5 ? i+1 : 5));
    }
    drive(&car,&e,0,0,72);
    assert(!e.chain && e.score);
    return e.score;
}

static void brake_slide(void) {
    for (int sign=-1;sign<=1;sign+=2) {
        Drive car;
        DriftEvent e;
        drive_init(&car);
        car.countdown=0;
        car.speed=28*256;
        car.drifting=1;
        drift_reset(&e);
        drive(&car,&e,1,sign,24);
        assert(car.drift>=64 && e.chain>0 && !e.score);
        drive(&car,&e,0,sign,24);
        assert(car.drift==256 && car.slip_angle*sign>8*256);
        drive(&car,&e,0,-sign,18);
        assert(car.slip_angle*sign<3*256);
        drive(&car,&e,0,0,84);
        assert(!car.drift && !car.hits && e.score>0 && e.best_chain==e.score);
        printf("Countersteer %d points\n",e.score);

        int event=link(sign,1), street=link(sign,0);
        printf("Six linked slides %d points, %d on street tyres\n",event,street);
        assert(drift_medal(event)>=1 && street*2<event);
    }
}

int main(void) {
    scoring();
    time_up();
    brake_slide();
    return 0;
}
