/* SPDX-License-Identifier: Apache-2.0
 * Adapted from Michael Malura's re-nfsu, engine/game/ai_driver.cpp.
 * Fixed-point sector samples, bounded integer square root and board-supplied
 * difficulty corrections for one rival. Include after course.h and driving.h.
 */
#ifndef NSFU_RIVAL_H
#define NSFU_RIVAL_H

/* The guest player brakes at 12 m/s², or 51/256 m/s per step. Its tyres hold
 * their grip in Q12 m/s per step. Round a long bend a player can use five
 * sixths of that. Pro rivals use two thirds. */
#define RIVAL_PRO_BRAKE 12
#define RIVAL_PRO_STOP 51
#ifndef RIVAL_PRO_GRIP
#define RIVAL_PRO_GRIP 76
#endif
#ifndef RIVAL_CLUB_LATERAL
#define RIVAL_CLUB_LATERAL 54000
#endif
#ifdef NSFU_PACK
#define RIVAL_PRO_LATERAL (RIVAL_PRO_GRIP*(NSFU_GRIP_FRONT+NSFU_GRIP_REAR))
#else
#define RIVAL_PRO_LATERAL 104000
#endif

/* Club rivals leave some of their car's top speed unused. They go 41 m/s,
 * and a sixth of what the player's car can do above 52 on top, which pack.h
 * adds in a race. */
#ifndef RIVAL_CLUB_SHARE
#define RIVAL_CLUB_SHARE 43
#endif
#define RIVAL_CLUB_TOP (41*256)
static int rival_club_top = RIVAL_CLUB_TOP;

/* AiDriver::corner_speed evaluates
 *   min(v_max², lateral_accel / curvature(x) + 2 * brake_decel * x).
 * An eight-metre bend of b milliradians gives v_corner² = lateral / abs(b).
 * Work in Q4 squared speeds. At 60 m/s the largest candidate fits 16 bits.
 * Pro rivals brake as hard as the player's car can. */
static inline int drive_plan(int speed, int sector, int pro, int lateral) {
    int maximum=pro?60*256:rival_club_top;
    int allowed = (maximum*maximum) >> 12;
    int gain=pro?RIVAL_PRO_BRAKE*2:20;
    int limit = (speed*speed >> 16) + 30*gain;
    for (int x = 0; x <= 216 && gain*x <= limit; x += 8) {
        int braking = (gain*16)*x;
        if (braking >= allowed) break;
        int bend = drive_mag(course[sector].bend);
        if (++sector >= COURSE_COUNT) sector = 0;
        if ((allowed - braking)*bend <= lateral*16) continue;
        /* Only divide when this sample imposes a tighter bound. */
        int q = 0;
        for (int bit = 32768; bit; bit >>= 1) {
            int trial = q | bit;
            if (trial*bend <= lateral*16) q = trial;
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

static inline int drive_ai_plan(int speed, int sector, int pro) {
    return drive_plan(speed,sector,pro,pro?RIVAL_PRO_LATERAL:RIVAL_CLUB_LATERAL);
}

static inline int drive_ai_target(int speed,int sector) {
    return drive_ai_plan(speed,sector,0);
}

/* 60 Hz longitudinal controller. Retain the upstream throttle gain .5,
 * brake gain .3, and 0.5 m/s braking threshold. The two worker corrections
 * are km/h and apply after the geometric limit has been evaluated. */
static inline int drive_ai_controller(int speed, int catch_up, int sector, int caution, int pro) {
    int goal = drive_ai_plan(speed, sector, pro) + (catch_up - caution)*71;
    int diff = drive_clamp(goal,3*256,pro?61*256:42*256) - speed;
    if (diff > 0) return speed + drive_clamp((17*diff+256) >> 9,1,pro?34:17);
    if (diff < -128) return speed - drive_clamp((13*(-diff)+128) >> 8,1,pro?RIVAL_PRO_STOP:43);
    return speed - (diff < 0);
}
static inline int drive_ai_speed(int speed, int catch_up, int sector, int caution) {
    return drive_ai_controller(speed,catch_up,sector,caution,0);
}
#endif
