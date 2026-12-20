/* SPDX-License-Identifier: Apache-2.0
 * Adapted from Michael Malura's re-nfsu, engine/game/drift_scoring.cpp
 * at 7587ed4545e868df5ebd21ecae57d0c695b1506e. NSFU-BH changes:
 * ARM60 C11, 60 Hz integer clock, Q8 motion and Q12 score arithmetic.
 * The caller owns the course, leaderboard, recovery and impact filtering.
 * The reduced chassis supplies signed forward speed and slip. A falling
 * absolute slip approximates counter-yaw. No per-wheel bonus is inferred.
 */
#pragma once

#define DRIFT_SCORE_GRACE 19  /* First 60 Hz sample strictly past 0.3 s. */

typedef struct {
    int score, chain, multiplier, best_chain, banked, lost;
    int grace, flash, message, valid, gaining;
    int car_class, furthest, prior_angle, age, hold, rearm, finished;
    int raw_q12, chain_fraction, score_fraction, last_add;
} DriftScore;

static inline void drift_score_reset(DriftScore *d, int car_class) {
    d->score=d->chain=d->best_chain=d->banked=d->lost=0;
    d->multiplier=1;
    d->grace=d->flash=d->message=d->valid=d->gaining=0;
    d->car_class=car_class<0 ? 0 : car_class>3 ? 3 : car_class;
    d->furthest=d->prior_angle=d->age=d->hold=d->rearm=d->finished=0;
    d->raw_q12=d->chain_fraction=d->score_fraction=d->last_add=0;
}

/* 120 pts/s * (v / (121/12 m/s))^2 * abs(slip radians) / 60.
 * For Q8 speed and degrees the Q12 coefficient is 44.99964 / 2^29.
 * Split the shifts to stay within unsigned 32-bit ARM multiplies.
 * At 96 m/s and 90 degrees the intermediates peak at 3397386240
 * and 2388787200. Even a 30 minute x5 run fits a signed point count. */
static inline int drift_score_gain(unsigned speed, unsigned angle) {
    unsigned scale=((speed*speed+4)>>3)*45u;
    unsigned weight=(scale+16384)>>15;
    return (int)((weight*angle+1024)>>11);
}

static inline void drift_score_close(DriftScore *d, int bank) {
    if (bank) {
        int frac=d->score_fraction+d->chain_fraction;
        d->score+=d->chain+(frac>>12);
        d->score_fraction=frac&4095;
        d->banked=d->chain;
        if (d->chain>d->best_chain) d->best_chain=d->chain;
    } else d->lost=d->chain;
    d->message=bank ? 1 : 2;
    d->flash=45;
    d->grace=d->chain=d->chain_fraction=d->raw_q12=d->age=d->valid=0;
    d->last_add=0;
    d->rearm=1;
}

static inline void drift_score_level(DriftScore *d, int speed) {
    /* Q8 m/s including the original +/-5 km/h hysteresis. */
    static const int down[6]={0,0,2489,3200,3912,4623};
    static const int up[4]={0,1778,2489,3200};
    static const int step[5]={0,1,4,12,32};
    int m=d->multiplier;
    if (d->hold) --d->hold;
    if (m>=2 && speed<down[m]) {
        if (!d->hold) {
            --d->multiplier;
            d->hold=91;
        }
    } else if (!d->hold && d->valid && m<5 && (m>=4 || speed>=up[m])) {
        int threshold=(350-50*d->car_class)*step[m];
        if (d->chain>threshold || (d->chain==threshold && d->chain_fraction))
            ++d->multiplier;
    }
}

/* Call once per active physics tick. Distance is unwrapped across laps.
 * Positive foul means a qualifying impact or a player-initiated reset.
 * The source settles a pending drift before processing the finish sample.
 * message 1 = banked, 2 = lost. Only a valid slide adds to score. */
static inline void drift_score_step(DriftScore *d, int distance_q8, int speed_q8,
                                    int slip_degrees_q8, int foul, int finish) {
    static const int start[4]={3911,3569,3271,2581};
    static const int run[4]={3200,2844,2488,2133};
    if (d->finished) return;
    d->gaining=0;
    if (d->flash && !--d->flash) d->message=0;
    if (finish) {
        if (d->grace) drift_score_close(d,d->valid);
        d->finished=1;
        return;
    }

    int forward=distance_q8>d->furthest;
    if (forward) d->furthest=distance_q8;
    if (speed_q8>96*256) speed_q8=96*256;
    int angle=slip_degrees_q8;
    if (angle>90*256 || angle< -90*256) angle=90*256;
    if (angle<0) angle=-angle;
    /* 0.1 rad/s at 60 Hz is approximately 24.45 Q8 degrees per tick. */
    int counter=d->prior_angle-angle>24;
    d->prior_angle=angle;
    int threshold=(d->valid && !counter ? run : start)[d->car_class];
    drift_score_level(d,speed_q8);
    if (foul) {
        d->multiplier=1;
        if (d->grace) drift_score_close(d,0);
        return;
    }
    if (d->rearm) {
        d->rearm=0;
        return;
    }

    if (d->grace && d->age<7) ++d->age;
    int add=0;
    if (forward && speed_q8>threshold && angle>5*256) {
        d->gaining=1;
        add=drift_score_gain((unsigned)speed_q8,(unsigned)angle);
        d->last_add=add;
        d->grace=DRIFT_SCORE_GRACE;
    } else if (d->grace) {
        /* The continuous style item retains its last sample for t < 2*dt. */
        if (!--d->grace) {
            drift_score_close(d,d->valid);
            return;
        }
        if (d->grace==DRIFT_SCORE_GRACE-1) add=d->last_add;
    }
    if (add) {
        int amount=d->chain_fraction+add*d->multiplier;
        d->chain+=amount>>12;
        d->chain_fraction=amount&4095;
        if (d->raw_q12<=50*4096) d->raw_q12+=add;
    }
    if (d->age>=7 && d->raw_q12>50*4096) d->valid=1;
}
