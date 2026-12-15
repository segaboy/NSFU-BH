/*
 * NSFU-BH guest simulation. Adapted from re-nfsu by Michael Malura.
 * Apache-2.0, see LICENSE and NOTICE. Changes documented in docs/upstream.md.
 * Fixed-point, route-relative ARM implementation with an external gearbox.
 * Coordinates are Q8 metres, velocities Q8 m/s and time is in 60 Hz ticks.
 * Signed right shifts on this target are arithmetic.
 */
#ifndef NSFU_DRIVING_H
#define NSFU_DRIVING_H

#ifndef COURSE_SPLIT1_Q24
#define COURSE_SPLIT1_Q24 5536481
#define COURSE_SPLIT2_Q24 11072963
#endif

typedef struct Drive {
    int distance, lateral, speed, steer;
    int ticks, countdown, checkpoint, lap, wrong_way, place, finish, hits, cooldown;
    int gear; /* 1-based worker reply. Zero requests automatic shifts. */
    int side_speed, prev_turn, reverse_latch;
    int speed_rem, distance_rem, side_rem;
    int lap_start, lap_time, best_lap, split_time, max_checkpoint;
    int contact, missed;
} Drive;

static inline int drive_mag(int n) { return n < 0 ? -n : n; }
static inline int drive_clamp(int n, int lo, int hi) { return n < lo ? lo : n > hi ? hi : n; }
static inline int drive_kmh(const Drive *d) {
    int n = (drive_mag(d->speed)*1843 + 65536) >> 17;
    return d->speed < 0 ? -n : n;
}

static inline void drive_init(Drive *d) {
    d->distance = d->lateral = d->speed = d->steer = 0;
    d->ticks = d->checkpoint = d->lap = d->wrong_way = 0;
    d->finish = d->hits = d->cooldown = d->gear = 0;
    d->side_speed = d->prev_turn = d->reverse_latch = 0;
    d->speed_rem = d->distance_rem = d->side_rem = 0;
    d->lap_start = d->lap_time = d->best_lap = d->split_time = d->max_checkpoint = 0;
    d->contact = d->missed = 0;
    d->place = 1;
    d->countdown = 3*54; /* RaceConfig::countdown_step = 0.9 s */
}

static inline int drive_digit(const Drive *d) {
    return (d->countdown > 108) + (d->countdown > 54) + (d->countdown > 0);
}

/* Exact truncation of a signed 60 Hz integral for |v + remainder| <= 65535.
 * The nearest reciprocal above 1/60 needs at most one downward correction.
 * Keeping the residual stops low speed drift and avoids ARM division helpers. */
static inline int drive_integral(int v, int *remainder) {
    v += *remainder;
    int n = drive_mag(v);
    int q = (n * 1093) >> 16;
    if (q*60 > n) --q;
    if (v < 0) q = -q;
    *remainder = v - q*60;
    return q;
}

/* dyn::UniformTable, restricted to a clamped, nonnegative Q8 index. */
static inline int drive_lookup(const int *table, int last, int t) {
    int i = t >> 8;
    if (i >= last) return table[last];
    return table[i] + (((table[i+1] - table[i]) * (t & 255) + 128) >> 8);
}

/* Vehicle::steering and dynamics_tables.h, street mode, digital steering.
 * Positive turns point right in the guest. RPM and steering use separate axes. */
static inline int drive_steering(Drive *d, int turn, int gas, int brake) {
    static const int limit_q8[] = {11520,5888,2816,1408,1024,794,742,742,742,742};
    static const int rate_q8[] = {256,236,200,164,138,123,108,97,87,82};
    int pos = d->speed > 0 ? (d->speed * 922 + 8192) >> 14 : 0;
    int rate = drive_lookup(rate_q8, 9, pos);
    int limit = drive_lookup(limit_q8, 9, pos);
    int pedals4 = 2 - 2*gas + brake;
    int mix = 256 + ((pedals4*51*rate + 128) >> 8);
    limit = (limit * mix * 371 + 32768) >> 16; /* full input gain 1.45 */
    if (limit > 45*256) limit = 45*256;
#ifdef NSFU_GEARS
    limit = (limit*NSFU_STEER_Q8 + 128) >> 8;
    if (limit > 45*256) limit = 45*256;
#endif
    /* 110 degrees/s, 1.65 at full lock, 4.5 on an input edge. */
    int step = turn ? 774 : 469;
    if (turn != d->prev_turn) step = (step*9) >> 1;
    step = (step*rate + 128) >> 8;
    d->prev_turn = turn;
    int next = drive_clamp(turn*limit, d->steer - step, d->steer + step);
    if (drive_mag(next) < 256) return 0;
    /* Truncate the driver angle to 65536 units per turn and back to Q8. */
    int units = (drive_mag(next)*93207) >> 17;
    int magnitude = (units*45 + 16) >> 5;
    return next < 0 ? -magnitude : magnitude;
}

static inline int drive_force(const Drive *d, int gas, int boost) {
#ifdef NSFU_GEARS
    /* Vehicle::engine_torque_now and compute_performance_class. The private
     * header bakes effective torque * ratio * final drive / (mass * radius).
     * Use current wheel speed to look up torque in the selected gear. */
    static const int nitro_q8[] = {77,102,115,128,141,154,179,256,179};
    int i = drive_clamp(d->gear - 1, 0, NSFU_GEARS - 1);
    if (!d->gear) {
        int kmh = drive_kmh(d);
        while (i+1 < NSFU_GEARS && kmh >= drive_shift_kmh[i]) ++i;
    }
    int rpm = (drive_mag(d->speed)*drive_spin_q5[i] + 4096) >> 13;
    if (rpm > NSFU_REDLINE + 50) return 0;
    int x = rpm > NSFU_IDLE ? rpm - NSFU_IDLE : 0;
    int a = gas ? drive_lookup(drive_force_q8 + 9*i, 8, (x*NSFU_RPM_SCALE) >> 13) : 0;
    if (boost) {
        int k = drive_lookup(nitro_q8, 8, (x*NSFU_NITRO_SCALE) >> 13);
        a += (k*drive_nitro_q8[i] + 128) >> 8;
    }
    return drive_clamp(a, 0, 12*256);
#else
    /* Synthetic fixture without any retail tables or car specifications. */
    int a = 1664 - ((drive_mag(d->speed)*17) >> 8);
    return (gas ? a : 0) + (boost ? 1536 : 0);
#endif
}

/* Vehicle::step, automatic pedal / reverse latch, reduced longitudinal model. */
static inline void drive_pedals(Drive *d, int gas, int brake, int turn, int boost) {
    int v = d->speed, reverse = 0, braking = brake;
    if (brake) d->reverse_latch = 1;
    else if (v > -2*256) d->reverse_latch = 0;
    if (v <= 128) {
        braking = 0;
        if (v < -30*256 || (d->reverse_latch && v < -2*256)) {
            braking = gas;
            gas = 0;
        }
        reverse = brake && !gas;
    }
    d->steer = drive_steering(d, turn, gas || reverse, braking);
    int force = reverse ? -4*256 : drive_force(d, gas, boost && v >= 0);
#ifdef NSFU_GEARS
    int drag_k = NSFU_DRAG_Q20;
#else
    int drag_k = 700;
#endif
    int resist = (((v*v) >> 12) * drag_k) >> 16;
    if (braking) resist += 12*256;
    else if (!force) resist += 256;
    if (v > 0) force -= resist;
    if (v < 0) force += resist;
    int next = v + drive_integral(force, &d->speed_rem);
    if (braking && ((v >= 0 && next < 0) || (v <= 0 && next > 0))) next = 0;
    if (!gas && !reverse && !boost && drive_mag(next) < 5) next = 0;
    d->speed = drive_clamp(next, -12*256, 96*256);
}

/* Wall response projects onto a road edge. Reduced contact_impulse with
 * restitution .1, minimum normal delta-v .3 and sliding friction .3. */
static inline void drive_wall(Drive *d, int width) {
    if (drive_mag(d->lateral) <= width) {
        /* Debounce one long scrape. Count another hit only after separation. */
        if (drive_mag(d->lateral) + 64 < width) d->contact = 0;
        return;
    }
    int side = d->lateral < 0 ? -1 : 1;
    d->lateral = side*width;
    d->side_rem = 0;
    int vn = d->side_speed*side;
    if (vn <= 0) return;
    int impulse = (vn*282 + 128) >> 8;
    if (impulse < 77) impulse = 77;
    d->side_speed -= impulse*side;
    int loss = (77*impulse + 128) >> 8;
    int vt = drive_mag(d->speed);
    if (vt < 256) loss = (loss*vt) >> 8;
    if (loss > vt) loss = vt;
    d->speed += d->speed < 0 ? loss : -loss;
    if (d->contact != side) ++d->hits;
    d->contact = side;
}

/* Q24 fractions split into 12-bit limbs to stay inside single ARM MUL. */
static inline int drive_fraction(int length, int factor) {
    int x = length >> 12, y = length & 4095, a = factor >> 12, b = factor & 4095;
    return x*a + ((x*b + y*a + ((y*b) >> 12) + 2048) >> 12);
}

/* Race::count_crossings, Race::rank, Race::finish_laps. Unwrapped distances
 * avoid aliasing a reverse crossing to a fresh lap. Only the next split is
 * eligible. A missed gate blocks further progress until crossed correctly. */
static inline void drive_score(Drive *d, int prev, int length, int laps, int rival) {
    int base = length * d->lap;
    int gate = base + (d->checkpoint == 2 ? length :
                       drive_fraction(length, d->checkpoint ? COURSE_SPLIT2_Q24 : COURSE_SPLIT1_Q24));
    if (prev < gate && d->distance >= gate && d->distance - gate <= (length >> 2)) {
        ++d->checkpoint;
        d->split_time = d->ticks;
        if (d->checkpoint == 3) {
            ++d->lap;
            d->checkpoint = 0;
            d->lap_time = d->ticks - d->lap_start;
            if (!d->best_lap || d->lap_time < d->best_lap) d->best_lap = d->lap_time;
            d->lap_start = d->ticks;
        }
        d->max_checkpoint = 5*d->lap + d->checkpoint;
        d->missed = 0;
    } else {
        d->missed = d->distance >= gate;
    }
    d->place = d->distance >= rival ? 1 : 2;
    if (d->lap >= laps) d->finish = d->place;
    else if (rival >= length*laps) d->finish = d->place = 2;
}

/* One RaceSimulation::kStep. Keep width and length in Q8 metres, with
 * 32..65536 m laps and 1..16 laps. Bend is signed mrad per 8 m segment. */
static inline void drive_step(Drive *d, int throttle, int brake, int turn, int bend, int recover,
                              int width, int length, int laps, int rival, int boost) {
    if (d->finish) return;
    if (d->countdown) {
        --d->countdown;
        return;
    }
    ++d->ticks;
    if (d->cooldown) --d->cooldown;
    int prev = d->distance;
    if (recover && !d->cooldown) {
        d->lateral = d->speed = d->side_speed = d->steer = d->prev_turn = 0;
        d->speed_rem = d->distance_rem = d->side_rem = d->reverse_latch = 0;
        d->contact = d->wrong_way = 0;
        d->cooldown = 120;
    } else {
        drive_pedals(d, !!throttle, !!brake, drive_clamp(turn,-1,1), !!boost);
        int v = d->speed;
        d->distance += drive_integral(v, &d->distance_rem);
        if (d->distance < -length) d->distance = -length;
        /* Relax toward the steered velocity in the moving route frame.
         * Heading follows the route, leaving a speed-squared corner load. */
        int target = (v*d->steer) >> 13;
        target -= (drive_clamp(bend,-127,127)*((v*v)>>16)) >> 9;
        target = drive_clamp(target,-10*256,10*256);
        d->side_speed += (target - d->side_speed + 4) >> 3;
        if (drive_mag(d->side_speed) < 5 && !target) d->side_speed = 0;
        d->lateral += drive_integral(d->side_speed, &d->side_rem);
        drive_wall(d, width);
        /* Route-relative proxy for Race::test_wrong_way. Preserve the speed
         * threshold of 10 mph and the sticky warning while reversing slowly. */
        if (d->speed >= 0) d->wrong_way = 0;
        else if (d->speed < -1144) d->wrong_way = 1;
    }
    drive_score(d, prev, length, laps, rival);
}
#endif
