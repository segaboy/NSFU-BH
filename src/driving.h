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
    int ease[3]; /* How much less than a key the driver asks for, in Q8: the wheel, the throttle and the brake. */
    int side_speed, prev_turn, reverse_latch;
    int speed_rem, distance_rem, side_rem;
    int lap_start, lap_time, best_lap, split_time, max_checkpoint;
    int contact, missed;
#ifdef NSFU_PACK
    /* Signed Q8 degrees: roll right down, pitch nose up, slip nose right.
     * Suspension travel is Q10 metres up. Rates are per 60 Hz step. */
    int roll, pitch, slip_angle, heave, drift;
    int roll_rate, pitch_rate, heave_rate, grade;
    /* Heading is the nose relative to the road in Q8 degrees. Spin and path
     * are the yaw rates of the nose and of the way it travels, in Q8 degrees
     * per second. All are positive to the right. */
    int heading, spin, spin_rem, path, force_rem;
    /* Rear grip lost to a held brake and steering key in Q8, and the steps
     * for which the last touch of a rail still counts. */
    int loose, scrape;
    int drifting; /* Set in the drift events. Slides reach farther and last. */
    int hand;     /* The hand brake is held. It locks the rear wheels. */
    /* How much the hardest hit has changed the speed, in Q8 m/s: any, one by
     * a car and one by the traffic. sounds.h clears them after each step. */
    int knock[3];
    /* In the air, the slope of the way that the car goes, in centimetres per 8 m, and what the hill adds to the speed, in Q8 m/s2.
     * See jumps.h. */
    int aloft, climb, pull;
    int fetch;    /* Somebody who did not reach the other side of a gap is put on the road so far ahead, in Q8 metres. */
#endif
} Drive;

/* Chassis of the synthetic car. scripts/chassis.py works out the values of the
 * selected car. A push is sideways and per unit of mass, in Q12 m/s per 60 Hz
 * step. The front axle sits 1.0 m ahead of the centre of mass, the rear axle
 * 1.5 m behind it. */
#if defined NSFU_PACK && !defined NSFU_GRIP_FRONT
#define NSFU_GRIP_FRONT 640    /* The most an axle can push at its resting load. */
#define NSFU_GRIP_REAR 432
#define NSFU_ARM_FRONT 286     /* Q14, from yaw rate to the axle's speed across. */
#define NSFU_ARM_REAR 429
#define NSFU_LEVER 458         /* Q4, from a push one metre off centre to yaw rate. */
#define NSFU_LEVER_FRONT 458   /* The same for a push on either axle. */
#define NSFU_LEVER_REAR 688
#define NSFU_HOLD_FRONT 143    /* 65536 over each lever. */
#define NSFU_HOLD_REAR 95
#define NSFU_SHARE_FRONT 154   /* Q8 of the weight on the front axle. */
#define NSFU_DRIVE_REAR 256    /* Q8 of the engine's force on the rear axle. */
#define NSFU_BRAKE 3072        /* Q8 m/s per second with the pedal held. */
#define NSFU_LEAN 256          /* Q8 of the roll that a car has as delivered. */
#define NSFU_SLIDE_REAR 360    /* What the rear axle pushes while its wheels are locked. */
#endif
#define DRIVE_LOCKED ((NSFU_SLIDE_REAR*15) >> 2) /* The same as a brake, in Q8 m/s per second. */

/* A key takes the wheel and the pedals all the way. A stick or a trigger may ask for less. */
enum { DRIVE_WHEEL, DRIVE_GAS, DRIVE_STOP };
static inline int drive_part(const Drive *d, int which, int held) { return held ? 256 - d->ease[which] : 0; }

static inline int drive_mag(int n) { return n < 0 ? -n : n; }
static inline int drive_clamp(int n, int lo, int hi) { return n < lo ? lo : n > hi ? hi : n; }
static inline int drive_kmh(const Drive *d) {
    int n = (drive_mag(d->speed)*1843 + 65536) >> 17;
    return d->speed < 0 ? -n : n;
}

#ifdef NSFU_PACK
static inline void drive_settle(Drive *d) {
    d->roll = d->pitch = d->slip_angle = d->heave = d->drift = 0;
    d->roll_rate = d->pitch_rate = d->heave_rate = d->grade = 0;
    d->heading = d->spin = d->spin_rem = d->path = d->force_rem = 0;
    d->loose = d->scrape = d->aloft = d->climb = d->pull = d->fetch = 0;
}
#endif

static inline void drive_init(Drive *d) {
    d->distance = d->lateral = d->speed = d->steer = 0;
    d->ticks = d->checkpoint = d->lap = d->wrong_way = 0;
    d->finish = d->hits = d->cooldown = d->gear = 0;
    d->ease[0] = d->ease[1] = d->ease[2] = 0;
    d->side_speed = d->prev_turn = d->reverse_latch = 0;
    d->speed_rem = d->distance_rem = d->side_rem = 0;
    d->lap_start = d->lap_time = d->best_lap = d->split_time = d->max_checkpoint = 0;
    d->contact = d->missed = 0;
#ifdef NSFU_PACK
    drive_settle(d);
    d->drifting = d->hand = 0;
    d->knock[0] = d->knock[1] = d->knock[2] = 0;
#endif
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

/* The share of a full turn of the wheel that a part of the input asks for, with
 * the input gain of the tables below. The middle of a stick is gentle. */
static inline int drive_turned(const Drive *d, int turn) {
    static const int share_q8[] = {0,39,85,132,191,256};
    return drive_lookup(share_q8, 5, drive_part(d,DRIVE_WHEEL,turn)*5);
}

/* Vehicle::steering and dynamics_tables.h, street mode. Positive turns point
 * right in the guest. RPM and steering use separate axes. The pedals are Q8. */
static inline int drive_steering(Drive *d, int turn, int gas, int brake) {
    static const int limit_q8[] = {11520,5888,2816,1408,1024,794,742,742,742,742};
    static const int rate_q8[] = {256,236,200,164,138,123,108,97,87,82};
    static const int step_q8[] = {469,516,587,657,704,774};
    static const int edge_q8[] = {256,282,563,794,947,1152};
    int pos = d->speed > 0 ? (d->speed * 922 + 8192) >> 14 : 0;
    int rate = drive_lookup(rate_q8, 9, pos);
    int limit = drive_lookup(limit_q8, 9, pos);
    int mix = 256 + (((512 - 2*gas + brake)*51*rate + 32768) >> 16);
    limit = (limit * mix * 371 + 32768) >> 16; /* full input gain 1.45 */
    if (limit > 45*256) limit = 45*256;
#ifdef NSFU_GEARS
    limit = (limit*NSFU_STEER_Q8 + 128) >> 8;
    if (limit > 45*256) limit = 45*256;
#endif
    limit = (limit*drive_turned(d,turn) + 128) >> 8;
    /* 110 degrees/s, 1.65 at full lock, and 4.5 for an input that moves as fast
     * as ten full turns in a second, like the edge of a key. */
    int input = drive_part(d,DRIVE_WHEEL,turn);
    int step = drive_lookup(step_q8, 5, input*5);
    input *= turn;
    step = (step*drive_lookup(edge_q8, 5, drive_mag(input - d->prev_turn)*30)) >> 8;
    step = (step*rate + 128) >> 8;
#ifdef NSFU_PACK
    /* A digital countersteer tap unwinds a loaded wheel quickly. End the
     * assist at centre so the opposite lock retains its normal rate. */
    if (turn*d->steer<0 && d->drift)
        step += drive_clamp(drive_mag(d->steer)-step,0,d->drift*4);
#endif
    d->prev_turn = input;
    int next = drive_clamp(turn*limit, d->steer - step, d->steer + step);
    if (drive_mag(next) < 256 && !(turn && d->ease[DRIVE_WHEEL])) return 0;
    /* Truncate the driver angle to 65536 units per turn and back to Q8. */
    int units = (drive_mag(next)*93207) >> 17;
    int magnitude = (units*45 + 16) >> 5;
    return next < 0 ? -magnitude : magnitude;
}

/* The pull of the engine in Q8 m/s per second, with the throttle in Q8. */
static inline int drive_pull(const Drive *d, int gas, int boost) {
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
    int a = gas ? (drive_lookup(drive_force_q8 + 9*i, 8, (x*NSFU_RPM_SCALE) >> 13)*gas) >> 8 : 0;
    if (boost) {
        int k = drive_lookup(nitro_q8, 8, (x*NSFU_NITRO_SCALE) >> 13);
        a += (k*drive_nitro_q8[i] + 128) >> 8;
    }
    return drive_clamp(a, 0, 12*256);
#else
    /* Synthetic fixture without any retail tables or car specifications. */
    int a = 1664 - ((drive_mag(d->speed)*17) >> 8);
    return ((a*gas) >> 8) + (boost ? 1536 : 0);
#endif
}
static inline int drive_force(const Drive *d, int gas, int boost) { return drive_pull(d, gas ? 256 : 0, boost); }

/* The gear lever of a player who shifts. A lower gear has to wait until the
 * engine can take it, and an engine at its limit just stops pulling. */
static inline void drive_lever(Drive *d, int up, int down) {
#ifdef NSFU_GEARS
    int gear = drive_clamp(d->gear, 1, NSFU_GEARS);
    if (up && gear < NSFU_GEARS) ++gear;
    if (down && gear > 1 && ((drive_mag(d->speed)*drive_spin_q5[gear-2] + 4096) >> 13) <= NSFU_REDLINE) --gear;
    d->gear = gear;
#else
    (void)d; (void)up; (void)down;
#endif
}

/* Resistance of the air in Q8 m/s per second. */
static inline int drive_air(int v) {
#ifdef NSFU_GEARS
    return (((v*v) >> 12) * NSFU_DRAG_Q20) >> 16;
#else
    return (((v*v) >> 12) * 700) >> 16;
#endif
}

/* Vehicle::step, automatic pedal / reverse latch, reduced longitudinal model.
 * The pedals are in Q8. */
static inline void drive_pedals(Drive *d, int gas, int brake, int turn, int boost) {
    int v = d->speed, reverse = 0, braking = brake;
#ifdef NSFU_PACK
    /* Keep W held through a brake tap for a clean power-on exit. */
    if (gas && brake && v>=-128) {
        gas = boost = 0;
        if (v <= 128) {
            d->speed = d->speed_rem = d->reverse_latch = 0;
            d->steer = drive_steering(d, turn, 0, brake);
            return;
        }
    }
#endif
    if (brake) d->reverse_latch = 1;
    else if (v > -2*256) d->reverse_latch = 0;
    if (v <= 128) {
        braking = 0;
        if (v < -30*256 || (d->reverse_latch && v < -2*256)) {
            braking = gas;
            gas = 0;
        }
        reverse = gas ? 0 : brake;
    }
    int force = reverse ? -4*reverse : drive_pull(d, gas, boost && v >= 0);
    int resist = drive_air(v), locks = 0;
#ifdef NSFU_PACK
    /* The hand brake counts as much as the pedal for the wheel. The engine only reaches the front wheels then, and
     * none in a drift event, where the clutch stays open. */
    locks = d->hand;
    d->steer = drive_steering(d, turn, gas ? gas : reverse, braking + 256*locks);
    if (locks) force = d->drifting ? 0 : (force*(256-NSFU_DRIVE_REAR)) >> 8;
    /* Braking and cornering share grip. A light foot adds to what the engine holds back. */
    int held = braking ? 256 + (((NSFU_BRAKE - d->drift*3 - 256)*braking) >> 8) : !force ? 256 : gas ? 256 - gas : 0;
    if (locks && held < DRIVE_LOCKED) held = DRIVE_LOCKED;
    resist += held;
    if (locks && !v) force = drive_mag(force) <= resist ? 0 : force < 0 ? force + resist : force - resist;
#else
    d->steer = drive_steering(d, turn, gas ? gas : reverse, braking);
    if (braking) resist += 256 + 11*braking;
    else if (!force) resist += 256;
#endif
    if (v > 0) force -= resist;
    if (v < 0) force += resist;
#ifdef NSFU_PACK
    /* A car that stands on a hill stays there until somebody uses a pedal. */
    if (v || gas || reverse) force += d->pull;
#endif
    int next = v + drive_integral(force, &d->speed_rem);
    if ((braking || locks) && ((v >= 0 && next < 0) || (v <= 0 && next > 0))) next = 0;
    if (!gas && !reverse && !boost && (drive_mag(next) < 5 || (v > 0) != (next > 0))) next = 0;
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

#ifdef NSFU_PACK
/* The road stores centimetres of rise over 8 m. Only a change of grade
 * excites the vertical spring. Carry suspension motion across sectors. */
static inline void drive_road(Drive *d, int slope) {
    if (d->finish || d->countdown) return;
    int grade = drive_clamp(slope,-400,400);
    int kick = ((d->grade-grade)*d->speed + 8192) >> 14;
    d->heave_rate = drive_clamp(d->heave_rate+kick,-16,16);
    d->grade = grade;
}

/* Damped body mode, semi-implicit Euler. Snap only inside the fixed-point
 * dead band, where further acceleration would round to zero. */
static inline int drive_spring(int x, int target, int *rate, int limit) {
    int r = *rate*47 + (target-x)*4;
    *rate = r<0 ? -((-r+32)>>6) : (r+32)>>6;
    if (!*rate && drive_mag(target-x)<8) return target;
    int next = drive_clamp(x+*rate,-limit,limit);
    if (next == limit || next == -limit) *rate = 0;
    return next;
}

/* The nose and the springs. On a course with hills jumps.h adds the angle of the road. Anywhere else the chase camera follows
 * much of it, and the nose shows a third. */
#ifdef COURSE_HILLS
#define DRIVE_GRADE 0
#else
#define DRIVE_GRADE 6
#endif
static inline void drive_nose(Drive *d, int pitch) {
    d->pitch = drive_spring(d->pitch,drive_clamp(pitch,-640,640),&d->pitch_rate,3*256);
    d->heave = drive_spring(d->heave,0,&d->heave_rate,48);
}

enum {
    DRIVE_NOSE = 24*256,       /* Largest angle to the road that is drawn. */
    DRIVE_CORNER = 538,        /* 2.1 m from the centre of mass to a bumper corner. */
    DRIVE_POWER_SLIP = 4*256,  /* Slip that power and steering may build up. */
    DRIVE_SLIDE_SLIP = 10*256, /* Added while the rear axle is fully loose. */
    DRIVE_EVENT_SLIP = 18*256, /* The same in a drift event. */
    DRIVE_CAUGHT = 5*256,      /* Below this the opposite key steers again. */
    DRIVE_SCRAPE = 20          /* Steps in which nose and tail count as one hit. */
};

/* A car that leans on the rail outside a bend stays there until its driver
 * steers off or it has slowed to DRIVE_HOLD. Rubbing along the rail takes
 * DRIVE_LEAN/4096 of its speed in a step, and 32/4096 from any other car. */
#ifndef DRIVE_HOLD
#define DRIVE_HOLD (15*256)
#endif
#ifndef DRIVE_LEAN
#define DRIVE_LEAN 96
#endif

/* Seconds per metre in Q16 over 5 m/s bands. The first entry is capped so
 * that stiff tyres stay stable near a standstill. */
static const int drive_pace_q16[] = {16384,13107,6554,4369,3277,2621,2185,1872,1638,1456,
                                     1311,1192,1092,1008,936,874,819,771,728,690};

/* Shift with rounding away from zero. Mirrored inputs give mirrored cars. */
static inline int drive_scale(int n, int shift) {
    int half = 1 << (shift-1);
    return n < 0 ? -((half-n) >> shift) : (n+half) >> shift;
}

/* Share of its grip in Q10 that a tyre uses against a slip tangent in Q14.
 * It rises smoothly to the limit at seven degrees and stays there. */
static inline int drive_bite(int slip) {
    int x = drive_clamp(drive_scale(slip*131,8),-1024,1024);
    return -drive_scale(x*((3*1024*1024 - x*x) >> 2),19);
}

/* Grip that is left for cornering while an axle drives or brakes. A straight
 * line through the friction circle of Wheel::ForceClampAndWorld, where the
 * driving force counts one and a half times. */
static inline int drive_share(int grip, int push, int least) {
    return drive_clamp((grip*289 - push*95) >> 8,(grip*least) >> 8,grip);
}

/* Yaw rate that keeps the nose on the path a push bends. */
static inline int drive_follow(int push, int pace) {
    return drive_scale(drive_scale(push*pace,6)*215,10);
}

/* The car against a rail. The corner nearest to it touches first, so the
 * nose or the tail is turned along the rail. Restitution and friction follow
 * contact_impulse as in drive_wall. Turning is the yaw rate over the road. */
static inline void drive_rail(Drive *d, int width, int sine, int turning, int lean) {
    int side = d->lateral < 0 ? -1 : 1;
    int edge = width - ((drive_mag(sine)*DRIVE_CORNER) >> 14);
    if (edge < 0) edge = 0;
    /* Rubbing along a rail takes over a third of the speed in a second, and
     * leaning on it three quarters. That is harsher than friction alone, or
     * a rail would replace the brakes. */
    if (d->scrape > DRIVE_SCRAPE-8 && d->speed > 256) d->speed -= (d->speed*(lean ? DRIVE_LEAN : 32)) >> 12;
    if (d->scrape) --d->scrape;
    if (drive_mag(d->lateral) <= edge) {
        /* The tail follows the nose into the rail. Count that once. */
        if (!d->scrape && drive_mag(d->lateral) + 64 < edge) d->contact = 0;
        return;
    }
    d->lateral = side*edge;
    d->side_rem = 0;
    d->scrape = DRIVE_SCRAPE;
    if (d->contact != side) ++d->hits;
    d->contact = side;
    /* The flat side of the car takes the hit without turning it. */
    int arm = drive_clamp(drive_scale(sine*side*DRIVE_CORNER,9),-DRIVE_CORNER,DRIVE_CORNER);
    int vn = d->side_speed*side + drive_scale(drive_scale(turning*286,8)*side*arm,14);
    if (vn <= 0) return;
    int impulse = ((vn*282 >> 8)*(256 - (drive_mag(arm) >> 1))) >> 8;
    if (impulse < 24) impulse = 24;
    if (impulse > d->knock[0]) d->knock[0] = impulse;
    d->side_speed -= impulse*side;
    d->spin -= drive_clamp(drive_scale(drive_scale(impulse*arm,8)*side*NSFU_LEVER,4),-120*256,120*256);
    int loss = (77*impulse + 128) >> 8;
    int vt = drive_mag(d->speed);
    if (vt < 256) loss = (loss*vt) >> 8;
    d->speed += d->speed < 0 ? loss : -loss;
}

/* What a driver wants as the push of the front wheels: a share of the whole
 * push, and the yaw rate that belongs to it. */
static inline int drive_front(const Drive *d, int want, int gain, int pace, int grip, int reach) {
    int front = drive_clamp(drive_scale(want*NSFU_SHARE_FRONT,8),-grip,grip);
    front += drive_scale(drive_clamp(drive_follow(want,pace)-d->spin,-60000,60000)*gain,6);
    return drive_clamp(front,-reach,reach);
}

/* Reduced Vehicle::step on two axles in the road frame. Speed runs along the
 * road and side_speed across it. The body has its own heading and yaw rate,
 * and each axle resists sliding up to its grip. The driver model turns three
 * keys into the push of the front wheels and balances a slide on the rear.
 * A stick asks for what lies between no key and a key. */
static inline void drive_corner(Drive *d, int gas, int brake, int turn, int bend,
                                int width, int previous_speed) {
    int v = d->speed, push = v - previous_speed;
    bend = drive_clamp(bend,-220,220);
    int angle = drive_scale(d->heading*286,8);
    int square = (angle*angle) >> 14;
    int sine = angle - drive_scale(drive_scale(square*angle,14)*2731,14);
    int cosine = 16384 - (square >> 1);
    int ahead = drive_scale(v*cosine + d->side_speed*sine,14);
    int across = drive_scale(d->side_speed*cosine - v*sine,14);
    int pace = drive_lookup(drive_pace_q16,19,(drive_mag(ahead)*205) >> 10);
    /* What the bend asks for: 8000/bend metres of radius. */
    int road_spin = drive_scale(bend*v*117,14);
    int load = drive_scale(((v*v) >> 12)*bend*35,16);

    /* Braking loads the nose, power the tail. Both use up grip, at most three
     * tenths of the front axle's because a key cannot ease the throttle. The
     * rear axle grips harder the farther it slides, as in RearGripAssist. */
    int slid = drive_mag(d->slip_angle);
    int shift = drive_clamp(push,-52,52)*5;
    int pull = push > 0 ? push*24 : 0, stop = push < 0 ? -push : 0;
    int ahead_stop = d->hand && !brake ? drive_clamp(stop - (NSFU_SLIDE_REAR >> 4),0,stop) : stop;
    int front_grip = drive_share(NSFU_GRIP_FRONT - shift,
                                 ((pull*(256-NSFU_DRIVE_REAR)) >> 8) + ahead_stop*10,180);
    int assist = drive_clamp(((((slid >> 4)*(drive_clamp(v,0,64*256) >> 4)) >> 8)*133) >> 8,0,150);
    int rear_grip = NSFU_GRIP_REAR + ((NSFU_GRIP_REAR*assist) >> 8);
    int least_grip = drive_share(rear_grip + shift,((pull*NSFU_DRIVE_REAR) >> 8) + stop*6,115);
    if (shift > 0) rear_grip += shift;

    /* A key asks for more than the tyres have. The wheel eases as soon as the
     * nose keeps up with that. The opposite key first gives up the push that
     * holds a bend. Without a key the wheel lines the car up with the road,
     * a help that fades with the load of the bend and does not take the car
     * off a rail that it leans on. In a drift event the lost points are
     * enough. */
    int lean = d->contact*load < 0 && turn*d->contact >= 0 && v > DRIVE_HOLD && !d->drifting;
    int turned = drive_turned(d,turn), wheel = 0, front = 0, alone = 0;
    if (turned < 256) {
        int help = drive_clamp(704 - ((drive_mag(load)*90) >> 8),128,704);
        int want = drive_clamp((lean ? 0 : load) - drive_scale(d->side_speed*3,2),-help,help);
        front = alone = drive_front(d,want,6,pace,front_grip,
            v >= 6*256 ? front_grip : v < 0 ? 0 : (front_grip*((v*43) >> 8)) >> 8);
    }
    if (turn) {
        int want = turn*(((NSFU_GRIP_FRONT + NSFU_GRIP_REAR)*(300 + ((300*d->loose) >> 8))) >> 8);
        if (turn*load < 0) want += drive_scale(load*3,1);
        front = drive_front(d,want,12,pace,front_grip,front_grip);
    }
    if (turn || v < 0) {
        /* No more than the tyres give at the present steering angle. */
        int lock = drive_scale(drive_clamp(d->steer,-45*256,45*256)*286,8);
        wheel = lock - drive_scale(drive_scale(drive_scale(lock*lock,14)*lock,14)*2731,14);
        int slip = across + drive_scale(d->spin*NSFU_ARM_FRONT,14) - drive_scale(ahead*wheel,14);
        int most = drive_scale(drive_bite(drive_scale(slip*pace,10))*front_grip,10);
        if (v < 0 || (turn > 0 ? most < front : most > front)) front = most;
        /* A stick never takes away what the wheel does alone. */
        if (v >= 0 && turned < 256)
            front = turn*alone > turn*front ? alone : alone + drive_scale((front-alone)*turned,8);
    }

    /* Aim for a slip angle and damp the yaw rate against the path. The rear
     * axle gives any push between its grip under power or brakes and its full
     * grip. A held brake and key work it loose, down to no push at all. */
    int caught = turn*d->slip_angle >= -DRIVE_CAUGHT;
    int reachable = d->drifting || d->hand ? DRIVE_EVENT_SLIP : DRIVE_SLIDE_SLIP;
    int aim = caught ? turn*(((DRIVE_POWER_SLIP + ((reachable*d->loose) >> 8))*turned) >> 8) : 0;
    int twist = aim - d->slip_angle - drive_scale((d->spin-d->path)*3,4);
    int behind = drive_scale((across - drive_scale(d->spin*NSFU_ARM_REAR,14))*pace,10);
    int bite = drive_bite(behind);
    int full = drive_scale(bite*rear_grip,10);
    int least = drive_scale(bite*((least_grip*(256-d->loose)) >> 8),10);
    /* Wheels that the hand brake has locked push against the way they slide, and little of that is across the car. */
    if (d->hand && v > 0) full = least = -drive_scale(drive_clamp(behind,-16384,16384)*NSFU_SLIDE_REAR,14);
    int rear = drive_scale((drive_scale(front*NSFU_LEVER_FRONT,8)-twist)*NSFU_HOLD_REAR,8);
    rear = full < 0 ? drive_clamp(rear,full,least) : drive_clamp(rear,least,full);
    if (turn && (d->loose || slid > DRIVE_POWER_SLIP)) {
        /* The front wheels ease when the rear axle alone cannot hold the angle. */
        int held = drive_scale((drive_scale(rear*NSFU_LEVER_REAR,8)+twist)*NSFU_HOLD_FRONT,8);
        held = drive_clamp(held,-front_grip,front_grip);
        if (!caught || (turn > 0 ? held < front : held > front)) front += drive_scale((held-front)*turned,8);
    }
    /* With the nose at its largest angle neither axle can turn it farther. */
    int still = drive_scale(drive_scale(rear*NSFU_LEVER_REAR,8)*NSFU_HOLD_FRONT,8);
    if (d->heading >= DRIVE_NOSE ? front > still : d->heading <= -DRIVE_NOSE && front < still)
        front = still;

    d->spin += drive_scale(front*NSFU_LEVER_FRONT - rear*NSFU_LEVER_REAR,8);
    d->spin = drive_clamp(d->spin,-200*256,200*256);
    int turning = d->spin - road_spin;
    if ((turning > 0) == (d->heading > 0) && drive_mag(d->heading) > 18*256)
        turning -= drive_scale(turning,3);
    d->heading += drive_integral(turning,&d->spin_rem);
    if (drive_mag(d->heading) >= DRIVE_NOSE) {
        d->heading = d->heading < 0 ? -DRIVE_NOSE : DRIVE_NOSE;
        turning = 0;
    }
    d->spin = turning + road_spin;

    /* Carry the part of the push below one Q8 step. */
    int force = front + rear;
    d->path += drive_scale(drive_follow(force,pace) - d->path,3);
    int gain_q12 = drive_scale(force*cosine + push*16*sine,14) - load + d->force_rem;
    int gained = drive_scale(gain_q12,4);
    d->force_rem = gain_q12 - gained*16;
    d->side_speed = drive_clamp(d->side_speed + gained,-22*256,22*256);
    /* Tyres that push across the road at an angle also hold the car back. */
    int scrub = drive_scale(force*sine,18) + ((drive_mag(front)*drive_mag(wheel)) >> 19);
    if (v > 256 && scrub > 0) d->speed -= scrub;
    if (!turn && !load && drive_mag(d->side_speed) < 12 && drive_mag(d->heading) < 48 &&
        drive_mag(d->spin) < 128)
        d->side_speed = d->heading = d->spin = d->path = d->force_rem = 0;
    d->lateral += drive_integral(d->side_speed,&d->side_rem);

    /* Slip is the angle from the path to the nose. Drift tells the smoke, the
     * sound and the scores that the rear tyres have let go. */
    d->slip_angle = v < 4*256 ? 0 :
        drive_clamp(drive_scale(drive_scale(-across*pace,10)*917,10),-DRIVE_NOSE,DRIVE_NOSE);
    int working = brake && turn && caught && v >= 12*256;
    int against = turn*d->slip_angle < 0;
    /* Power and the key keep a slide going. In a drift event it holds until
     * the key is released, and the opposite key can swing it over. */
    int idle = d->drifting ? -4 : -12, change = idle;
    if (working) change += (24*brake) >> 8;
    else if (against) change = d->drifting ? -6 : -24;
    else if (gas && turn) change = d->drifting ? 0 : -2;
    change = idle + (((change-idle)*turned) >> 8);
    if (d->hand) change = 64; /* It takes a fifteenth of a second. */
    d->loose = drive_clamp(d->loose + change,0,v < 8*256 ? 0 : 256);
    int sliding = d->hand || (drive_mag(d->slip_angle) > 6*256 && (d->loose || drive_mag(bite) > 920));
    d->drift = v < 8*256 ? 0 : drive_clamp(d->drift + (sliding ? 24 : gas ? -15 : -8),0,256);

    int hits = d->hits;
    drive_rail(d,width,sine,turning,lean);
    if (d->hits != hits) {
        d->roll_rate += d->contact*96;
        d->heave_rate += 8;
        d->drift >>= 1;
        d->loose >>= 1;
    }

    int roll = drive_clamp(-drive_scale(force*NSFU_LEAN,9),-640,640);
    d->roll = drive_spring(d->roll,roll,&d->roll_rate,3*256);
    drive_nose(d,push*9 + d->grade*DRIVE_GRADE);
}

/* In the air neither the engine nor a tyre pushes. The car keeps its way and its turn, and the wheels drop. */
static inline void drive_glide(Drive *d, int width) {
    int loss = drive_integral(drive_air(d->speed),&d->speed_rem);
    d->speed += d->speed < 0 ? loss : -loss;
    d->lateral = drive_clamp(d->lateral + drive_integral(d->side_speed,&d->side_rem),-width,width);
    if (drive_mag(d->lateral) == width) d->side_speed = 0;
    d->loose = d->path = d->force_rem = 0;
    d->drift = drive_clamp(d->drift - 8,0,256);
    d->roll = drive_spring(d->roll,0,&d->roll_rate,3*256);
    drive_nose(d,0);
}
#endif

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
#ifdef NSFU_PACK
    if (d->fetch) {
        d->distance += d->fetch;
        recover = 1;
        d->cooldown = 0;
    }
#endif
    if (recover && !d->cooldown) {
        d->lateral = d->speed = d->side_speed = d->steer = d->prev_turn = 0;
        d->speed_rem = d->distance_rem = d->side_rem = d->reverse_latch = 0;
        d->contact = d->wrong_way = 0;
#ifdef NSFU_PACK
        drive_settle(d);
#endif
        d->cooldown = 120;
    } else {
#ifdef NSFU_PACK
        int previous_speed = d->speed;
#endif
        throttle = drive_part(d,DRIVE_GAS,throttle);
        brake = drive_part(d,DRIVE_STOP,brake);
        turn = drive_clamp(turn,-1,1);
#ifdef NSFU_PACK
        if (d->aloft) drive_glide(d,width);
        else
#endif
        drive_pedals(d, throttle, brake, turn, !!boost);
        int v = d->speed;
        d->distance += drive_integral(v, &d->distance_rem);
        if (d->distance < -length) d->distance = -length;
#ifdef NSFU_PACK
        if (!d->aloft) drive_corner(d,throttle,brake,turn,bend,width,previous_speed);
#else
        /* Relax toward the steered velocity in the moving route frame.
         * Heading follows the route, leaving a speed-squared corner load. */
        int target = (v*d->steer) >> 13;
        target -= (drive_clamp(bend,-127,127)*((v*v)>>16)) >> 9;
        target = drive_clamp(target,-10*256,10*256);
        d->side_speed += (target - d->side_speed + 4) >> 3;
        if (drive_mag(d->side_speed) < 5 && !target) d->side_speed = 0;
        d->lateral += drive_integral(d->side_speed, &d->side_rem);
        drive_wall(d, width);
#endif
        /* Route-relative proxy for Race::test_wrong_way. Preserve the speed
         * threshold of 10 mph and the sticky warning while reversing slowly. */
        if (d->speed >= 0) d->wrong_way = 0;
        else if (d->speed < -1144) d->wrong_way = 1;
    }
    drive_score(d, prev, length, laps, rival);
}
#endif
