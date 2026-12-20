/* SPDX-License-Identifier: Apache-2.0
 * NSFU-BH C11 checks adapted from Michael Malura's re-nfsu tests/test_drift.cpp
 * at 7587ed4545e868df5ebd21ecae57d0c695b1506e, using synthetic inputs. */
#include <assert.h>
#include <limits.h>
#include "drift_score.h"

enum { SPEED=20*256, ANGLE=5867 };  /* 0.4 radians in degrees Q8. */

static void sample(DriftScore *d, int speed, int angle) {
    drift_score_step(d,d->furthest+1,speed,angle,0,0);
}

static void upstream(int sign) {
    DriftScore d;
    drift_score_reset(&d,0);
    int doubled=0;
    for (int frame=1;frame<=180;++frame) {
        sample(&d,SPEED,sign*ANGLE);
        if (d.multiplier==2 && !doubled) doubled=frame;
        if (frame==15) assert(!d.valid);
        if (frame==16) assert(d.valid);
    }
    int running=d.chain;
    assert(d.valid && running>700 && running<850 && doubled>100 && doubled<130);
    assert(d.gaining && !d.score && d.multiplier==2);
    for (int i=0;i<18;i++) sample(&d,SPEED,0);
    assert(!d.gaining && d.grace==1 && !d.score);
    sample(&d,SPEED,0);
    assert(d.score>=running && d.score-running<30 && !d.chain);
    assert(d.best_chain==d.score && d.banked==d.score && d.message==1 && d.flash);
    int total=d.score;
    for (int i=0;i<11;i++) sample(&d,SPEED,0);
    for (int i=0;i<60;i++) sample(&d,SPEED,sign*ANGLE);
    assert(d.valid && d.chain>0);
    drift_score_step(&d,d.furthest+1,SPEED,sign*ANGLE,1,0);
    assert(d.multiplier==1 && d.score==total && d.lost>0 && d.message==2 && !d.chain);
    sample(&d,SPEED,sign*ANGLE);
    assert(!d.chain);
}

static void thresholds(void) {
    const int start[]={3911,3569,3271,2581};
    const int run[]={3200,2844,2488,2133};
    for (int k=0;k<4;k++) {
        DriftScore d;
        drift_score_reset(&d,k);
        sample(&d,-SPEED,ANGLE);
        sample(&d,start[k],ANGLE);
        sample(&d,SPEED,5*256);
        drift_score_step(&d,d.furthest,SPEED,ANGLE,0,0);
        drift_score_step(&d,d.furthest-1,SPEED,ANGLE,0,0);
        assert(!d.grace && !d.gaining);
        sample(&d,start[k]+1,ANGLE);
        assert(d.gaining);
        for (int i=0;i<20;i++) sample(&d,SPEED,ANGLE);
        assert(d.valid);
        sample(&d,run[k]+1,ANGLE);
        assert(d.gaining);
        sample(&d,run[k],ANGLE);
        assert(!d.gaining);
        sample(&d,run[k]+1,ANGLE-50);
        assert(!d.gaining);
        sample(&d,SPEED,ANGLE);
        int earned=d.chain;
        drift_score_step(&d,d.furthest+1,SPEED,ANGLE,0,1);
        assert(d.finished && d.score==earned && !d.chain && d.best_chain==earned);
        drift_score_step(&d,d.furthest+1,SPEED,ANGLE,1,1);
        assert(d.score==earned && !d.lost);
    }
}

static void extremes(void) {
    DriftScore d;
    drift_score_reset(&d,-1);
    assert(d.car_class==0);
    for (int i=0;i<7;i++) sample(&d,INT_MAX,INT_MIN);
    assert(d.chain>50 && !d.valid);
    drift_score_step(&d,d.furthest,0,0,0,1);
    assert(!d.score && d.lost>0);
    drift_score_reset(&d,4);
    assert(d.car_class==3);
    for (int i=0;i<240;i++) sample(&d,96*256,90*256);
    assert(d.multiplier==5 && d.valid);
    sample(&d,0,0);
    assert(d.multiplier==4);
    for (int i=0;i<90;i++) sample(&d,0,0);
    assert(d.multiplier==4 && !d.chain && d.score>0);
    sample(&d,0,0);
    assert(d.multiplier==3);
    drift_score_reset(&d,0);
    sample(&d,SPEED,ANGLE);
    for (int i=0;i<DRIFT_SCORE_GRACE;i++) sample(&d,SPEED,0);
    assert(!d.chain && d.lost>0 && !d.score);
}

int main(void) {
    upstream(1);
    upstream(-1);
    thresholds();
    extremes();
    return 0;
}
