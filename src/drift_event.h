/* SPDX-License-Identifier: Apache-2.0
 * Drift Attack. One call per live 60 Hz physics step on the ARM60.
 * The caller owns countdown, pause, course progress and saved records.
 */
#pragma once

#define DRIFT_DURATION 3600
#define DRIFT_GRACE 72
#define DRIFT_MAX_MULTIPLIER 5
#define DRIFT_BRONZE 3000
#define DRIFT_SILVER 8000
#define DRIFT_GOLD 16000
enum { DRIFT_NONE, DRIFT_BANK, DRIFT_LOST };

typedef struct {
    int ticks, score, chain, multiplier, best_chain;
    int banked, lost, flash, message, grace;
    int direction, blocked;
} DriftEvent;

static inline void drift_reset(DriftEvent *e) {
    e->ticks=e->score=e->chain=e->best_chain=0;
    e->multiplier=1;
    e->banked=e->lost=e->flash=e->message=e->grace=0;
    e->direction=e->blocked=0;
}

static inline int drift_medal(int score) {
    return (score>=DRIFT_BRONZE)+(score>=DRIFT_SILVER)+(score>=DRIFT_GOLD);
}

static inline void drift_close(DriftEvent *e, int foul) {
    if (foul) {
        e->lost=e->chain;
        e->message=DRIFT_LOST;
    } else {
        e->score+=e->chain;
        e->banked=e->chain;
        if (e->chain>e->best_chain) e->best_chain=e->chain;
        e->message=DRIFT_BANK;
    }
    e->flash=45;
    e->multiplier=1;
    e->chain=e->grace=e->direction=0;
}

static inline void drift_step(DriftEvent *e, int speed_q8, int slip_q8, int drift, int foul) {
    if (e->ticks>=DRIFT_DURATION) return;
    ++e->ticks;
    if (e->flash && !--e->flash) e->message=DRIFT_NONE;
    if (foul) {
        if (e->chain) drift_close(e,1);
        e->blocked=1;
        return;
    }
    /* Enter at 3.5 degrees of slip and 36 km/h. After an impact, a
     * residual slide must settle before another chain can start. */
    if (slip_q8 < -14*256) slip_q8=-14*256;
    if (slip_q8 > 14*256) slip_q8=14*256;
    int angle=slip_q8<0 ? -slip_q8 : slip_q8;
    if (speed_q8>=10*256 && angle>=896 && drift>=64) {
        if (e->blocked) return;
        int direction=slip_q8<0 ? -1 : 1;
        /* An actual direction change or 100 ms of grip links two slides.
         * A one-tick dip under the angle threshold earns no extra tier. */
        if (e->chain && e->multiplier<DRIFT_MAX_MULTIPLIER &&
            (direction!=e->direction || e->grace<=DRIFT_GRACE-6))
            ++e->multiplier;
        e->direction=direction;
        e->grace=DRIFT_GRACE;
        /* Both inputs are Q8. Award 1 + floor(m/s * degrees / 32).
         * At most 27 * 5 * 3600 = 486000 points in a minute. */
        if (speed_q8>60*256) speed_q8=60*256;
        e->chain+=(1+((speed_q8*angle)>>21))*e->multiplier;
    } else {
        e->blocked=0;
        if (e->grace) --e->grace;
    }
    if (e->chain && (!e->grace || e->ticks==DRIFT_DURATION)) drift_close(e,0);
}
