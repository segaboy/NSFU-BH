/* SPDX-License-Identifier: Apache-2.0
 * Adapted from Michael Malura's re-nfsu, engine/game/ai_driver.cpp.
 * Fixed-point sector samples, bounded integer square root and board-supplied
 * difficulty corrections for one rival. Include after course.h and driving.h.
 */
#ifndef NSFU_RIVAL_H
#define NSFU_RIVAL_H

/* AiDriver::corner_speed evaluates
 *   min(v_max², lateral_accel / curvature(x) + 2 * brake_decel * x).
 * An eight-metre bend of b milliradians gives v_corner² = 72000 / abs(b).
 * Work in Q4 squared speeds. At 41 m/s the largest candidate fits 15 bits. */
static inline int drive_ai_target(int speed, int sector) {
    int allowed = (10496*10496) >> 12;
    int limit = (speed*speed >> 16) + 600;
    for (int x = 0; x <= 216 && 20*x <= limit; x += 8) {
        int braking = 320*x;
        if (braking >= allowed) break;
        int bend = drive_mag(course[sector].bend);
        if (++sector >= COURSE_COUNT) sector = 0;
        if ((allowed - braking)*bend <= 72000*16) continue;
        /* Only divide when this sample imposes a tighter bound. */
        int q = 0;
        for (int bit = 16384; bit; bit >>= 1) {
            int trial = q | bit;
            if (trial*bend <= 72000*16) q = trial;
        }
        allowed = q + braking;
    }
    int root = 0;
    for (int bit = 8192; bit; bit >>= 1) {
        int trial = root | bit;
        if (trial*trial <= (allowed << 12)) root = trial;
    }
    return root;
}

/* 60 Hz longitudinal controller. Retain the upstream throttle gain .5,
 * brake gain .3, and 0.5 m/s braking threshold. The two worker corrections
 * are km/h and apply after the geometric limit has been evaluated. */
static inline int drive_ai_speed(int speed, int catch_up, int sector, int caution) {
    int goal = drive_ai_target(speed, sector) + (catch_up - caution)*71;
    int diff = drive_clamp(goal,3*256,42*256) - speed;
    if (diff > 0) return speed + drive_clamp((17*diff+256) >> 9,1,17);
    if (diff < -128) return speed - drive_clamp((13*(-diff)+128) >> 8,1,43);
    return speed - (diff < 0);
}
#endif
