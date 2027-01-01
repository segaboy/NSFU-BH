/* SPDX-License-Identifier: Apache-2.0
 * Host regression of the 60 Hz guest driving model, using synthetic inputs.
 * tests/test_handling.py compiles it once for every chassis. */
#include <stdio.h>
#include <stdlib.h>
#include "driving.h"

#define CHECK(test) do { if (!(test)) { \
    fprintf(stderr, "handling.c line %d: %s\n", __LINE__, #test); exit(1); \
} } while (0)
enum { DEGREE = 256, METRE = 256, WIDTH = 20*256 };

static void start(Drive *d, int speed) {
    drive_init(d);
    d->countdown = 0;
    d->speed = speed*256;
}

static void on_bend(Drive *d, int gas, int brake, int turn, int bend) {
    drive_road(d,0);
    drive_step(d,gas,brake,turn,bend,0,400*256,5000*256,1,0,0);
}

static void step(Drive *d, int gas, int brake, int turn, int slope) {
    drive_road(d,slope);
    drive_step(d,gas,brake,turn,0,0,WIDTH,5000*256,1,0,0);
}

/* A held key turns the car promptly, and it straightens on release. Full
 * power takes grip from driven front wheels, but the car still turns. */
static void steering(void) {
    for (int turn=-1; turn<=1; turn+=2) {
        Drive d, tap, power;
        start(&d,33);
        tap = power = d;
        for (int i=0; i<6; ++i) step(&d,d.speed < 33*256,0,turn,0);
        CHECK(d.heading*turn > DEGREE/2 && d.spin*turn > 8*DEGREE);
        CHECK(d.roll*turn < 0);
        for (int i=6; i<30; ++i) step(&d,d.speed < 33*256,0,turn,0);
        CHECK(d.lateral*turn > METRE && d.lateral*turn < 5*METRE/2);
        for (int i=0; i<30; ++i) step(&power,1,0,turn,0);
        CHECK(power.lateral*turn > METRE/2 && power.lateral*turn < 5*METRE/2);
        CHECK(power.heading*turn > 4*DEGREE && !power.drift);
        CHECK(!d.drift && drive_mag(d.slip_angle) < 5*DEGREE);
        for (int i=0; i<120; ++i) step(&d,1,0,0,0);
        CHECK(drive_mag(d.heading) < DEGREE && drive_mag(d.side_speed) < METRE);
        CHECK(!d.hits);
        for (int i=0; i<2; ++i) step(&tap,1,0,turn,0);
        for (int i=0; i<120; ++i) step(&tap,1,0,0,0);
        CHECK(tap.lateral*turn > METRE/50 && tap.lateral*turn < 2*METRE/5);
        CHECK(!tap.side_speed && !tap.heading && !tap.spin);
    }
}

/* The tyres hold about 11 m/s² round a bend and let go well before 19. A car
 * without steering follows a gentle bend, but no more than that. */
static void bends(void) {
    for (int turn=-1; turn<=1; turn+=2) {
        int bend = turn*80;
        Drive held, wide, easy, loose;
        start(&held,33);
        wide = easy = loose = held;
        easy.speed = 22*256;
        for (int i=0; i<300; ++i) {
            wide.speed = 44*256;
            int ahead = held.lateral + held.side_speed/2;
            on_bend(&held,held.speed < 33*256,0,ahead*turn < 0 ? turn : 0,bend);
            CHECK(drive_mag(held.lateral) < 5*METRE/2 && !held.drift);
            CHECK(held.speed > 31*256);
            if (i < 120) on_bend(&wide,1,0,turn,bend);
            on_bend(&easy,easy.speed < 22*256,0,0,bend);
            if (i < 120) {
                loose.speed = 33*256;
                on_bend(&loose,1,0,0,bend);
            }
        }
        CHECK(wide.lateral*turn < -3*METRE);
        CHECK(drive_mag(easy.lateral) < 3*METRE/2);
        CHECK(loose.lateral*turn < -3*METRE);
    }
}

/* Round a bend, brake and steer to unsettle the rear, then hold the slide
 * with power and the key. */
static void slide(void) {
    for (int turn=-1; turn<=1; turn+=2) {
        int bend = turn*120;
        Drive d;
        start(&d,30);
        for (int i=0; i<12; ++i) on_bend(&d,0,1,turn,bend);
        CHECK(d.slip_angle*turn < 4*DEGREE && !d.drift);
        CHECK(d.pitch < -256 && d.roll*turn < 0);
        for (int i=12; i<27; ++i) on_bend(&d,0,1,turn,bend);
        CHECK(d.slip_angle*turn > 6*DEGREE && d.drift && d.loose == 256);
        CHECK(d.speed < 25*256 && d.speed > 20*256);
        int peak = 0, slowest = d.speed;
        Drive event = d, coast = d, counter;
        for (int i=0; i<42; ++i) {
            on_bend(&d,1,0,turn,bend);
            if (d.slip_angle*turn > peak) peak = d.slip_angle*turn;
        }
        CHECK(peak > 9*DEGREE && peak < 17*DEGREE && d.drift == 256);
        CHECK(d.slip_angle*turn > 6*DEGREE && d.speed > (slowest*9)/10);
        /* The opposite key catches the slide without swinging it over. */
        counter = d;
        for (int i=0; i<27; ++i) on_bend(&counter,1,0,-turn,bend);
        CHECK(drive_mag(counter.slip_angle) < 4*DEGREE && !counter.loose);
        for (int i=0; i<60; ++i) {
            on_bend(&counter,1,0,0,0);
            CHECK(drive_mag(counter.slip_angle) < 5*DEGREE);
        }
        CHECK(!counter.drift);
        /* Without a key it ends by itself. */
        for (int i=0; i<90; ++i) {
            on_bend(&coast,0,0,0,0);
            on_bend(&d,1,0,0,0);
        }
        CHECK(!d.drift && !d.loose && drive_mag(d.slip_angle) < 3*DEGREE);
        CHECK(!coast.drift && !coast.loose && drive_mag(coast.slip_angle) < 3*DEGREE);
        CHECK(d.speed > coast.speed);
        /* A drift event keeps the same slide going, and lets it swing over. */
        event.drifting = 1;
        for (int i=0; i<120; ++i) on_bend(&event,1,0,turn,bend);
        CHECK(event.slip_angle*turn > 8*DEGREE && event.loose == 256 && event.drift == 256);
        int over = 0;
        for (int i=0; i<60; ++i) {
            on_bend(&event,1,0,-turn,0);
            if (event.slip_angle*turn < over) over = event.slip_angle*turn;
        }
        CHECK(over < -5*DEGREE);
    }
}

/* The hand brake turns the car in sooner than the brake and costs less speed. Power and the key hold the slide afterwards, and
 * without a key it ends by itself. */
static void hand_brake(void) {
    for (int turn=-1; turn<=1; turn+=2) {
        int bend = turn*100;
        Drive d, pedal;
        start(&d,25);
        pedal = d;
        d.hand = 1;
        int early = 0;
        for (int i=0; i<24; ++i) {
            on_bend(&d,0,0,turn,bend);
            on_bend(&pedal,0,1,turn,bend);
            if (!early && d.slip_angle*turn > 6*DEGREE) early = i+1;
            CHECK(early || pedal.slip_angle*turn < 6*DEGREE);
        }
        CHECK(early && early < 24 && d.loose == 256 && d.drift == 256);
        CHECK(d.slip_angle*turn > 6*DEGREE && d.slip_angle*turn < DRIVE_NOSE);
        CHECK(d.speed > pedal.speed+METRE && d.speed < 24*256);
        d.hand = 0;
        Drive coast = d;
        /* For more than a second. Front wheels with a strong engine pull the car straight sooner than others. */
        for (int i=0; i<36; ++i) on_bend(&d,1,0,turn,bend);
        CHECK(d.slip_angle*turn > 6*DEGREE && d.drift == 256);
        for (int i=0; i<90; ++i) on_bend(&coast,0,0,0,0);
        CHECK(!coast.drift && !coast.loose && drive_mag(coast.slip_angle) < 3*DEGREE);
    }
    /* On a straight it only slows the car down, less than the brake and never better together with it. */
    Drive roll, hand, brake, both, back, still;
    start(&roll,30);
    hand = brake = both = roll;
    hand.hand = both.hand = 1;
    for (int i=0; i<60; ++i) {
        step(&roll,0,0,0,0);
        step(&hand,0,0,0,0);
        step(&brake,0,1,0,0);
        step(&both,0,1,0,0);
    }
    CHECK(hand.speed < roll.speed-2*METRE && brake.speed < hand.speed-2*METRE && both.speed >= brake.speed);
    CHECK(!hand.lateral && !hand.heading && !hand.slip_angle && hand.drift == 256);
    for (int i=0; i<900; ++i) step(&hand,0,0,0,0);
    CHECK(!hand.speed && !hand.drift && !hand.loose);
    /* It holds the car, also against an engine that drives the rear wheels, and stops one that rolls back. */
    still = hand;
    still.hand = 1;
    for (int i=0; i<60; ++i) step(&still,NSFU_DRIVE_REAR == 256,0,0,0);
    CHECK(!still.speed);
    start(&back,-8);
    back.hand = 1;
    for (int i=0; i<240; ++i) step(&back,0,0,0,0);
    CHECK(!back.speed);
    /* The clutch is open in a drift event, so power changes nothing. */
    start(&roll,30);
    roll.hand = roll.drifting = 1;
    hand = roll;
    for (int i=0; i<60; ++i) {
        step(&roll,0,0,0,0);
        step(&hand,1,0,0,0);
    }
    CHECK(roll.speed == hand.speed);
}

/* A stick or a trigger asks for a part of what a key does, down to nothing. The answer grows with it without a jump, both sides
 * are alike, and all the way is the key. */
static int pushed(int speed, int part, int turn, int bend) {
    Drive d;
    start(&d,speed);
    if (part) d.ease[DRIVE_WHEEL] = 256-part;
    for (int i=0; i<60; ++i) {
        d.speed = speed*256;
        on_bend(&d,1,0,part ? turn : 0,bend);
    }
    return d.lateral;
}
static int pressed(int speed, int part, int pedal) {
    Drive d;
    start(&d,speed);
    if (part) d.ease[pedal] = 256-part;
    for (int i=0; i<60; ++i) step(&d,part && pedal == DRIVE_GAS,part && pedal == DRIVE_STOP,0,0);
    return d.speed;
}
static void parts(void) {
    for (int speed=8; speed<=60; speed+=13) for (int bend=0; bend<=60; bend+=30) {
        int last = pushed(speed,0,1,bend), none = last, half = 0;
        for (int part=4; part<=256; part+=4) {
            int now = pushed(speed,part,1,bend);
            CHECK(now == -pushed(speed,part,-1,-bend));
            CHECK(now > last-METRE/32 && now < last+METRE/2);
            last = now;
            /* On a straight a quarter is enough to change the lane slowly: five centimetres in two seconds at a town speed. */
            if (part == 64) CHECK(bend || (now > none+METRE/20 && now < none+METRE/2));
            if (part == 128) half = now-none;
        }
        CHECK(last-none > 2*half && half > 0);
    }
    int last = pressed(20,0,DRIVE_GAS), slow = pressed(40,0,DRIVE_STOP);
    for (int part=16; part<=256; part+=16) {
        int faster = pressed(20,part,DRIVE_GAS), slower = pressed(40,part,DRIVE_STOP);
        CHECK(faster > last && slower < slow);
        last = faster;
        slow = slower;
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
    CHECK(!gas.heading && !brake.heading && !gas.lateral && !brake.lateral);
    for (int i=0; i<240; ++i) step(&both,1,1,0,0);
    CHECK(!both.speed && !both.reverse_latch && !both.pitch);
    start(&brake,-9);
    step(&brake,1,1,0,0);
    CHECK(brake.speed>-9*256 && brake.speed<-8*256);
    /* Too slow for a slide. */
    start(&brake,11);
    for (int i=0; i<40; ++i) step(&brake,0,1,1,0);
    CHECK(!brake.drift && !brake.loose);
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

/* A hard hit turns the car along the rail, costs about a fifth of its speed
 * and counts once. */
static void rail(void) {
    for (int side=-1; side<=1; side+=2) {
        Drive d;
        start(&d,44);
        d.heading = side*12*DEGREE;
        d.side_speed = side*9*256;
        d.lateral = side*(WIDTH-2*METRE);
        int slowest = d.speed;
        for (int i=0; i<90; ++i) {
            step(&d,1,0,0,0);
            CHECK(drive_mag(d.lateral) <= WIDTH);
            if (d.speed < slowest) slowest = d.speed;
        }
        CHECK(d.hits == 1 && slowest > 33*256 && slowest < 38*256);
        CHECK(drive_mag(d.heading) < 3*DEGREE && drive_mag(d.side_speed) < 2*METRE);
        CHECK(d.lateral*side > 0);
    }
}

/* Without a key a car follows an easy bend. Once it touches the rail outside
 * it leans on it and slows down until the driver steers off, but no further
 * than to a town speed. In a drift event the help goes on. */
static void lean(void) {
    for (int side=-1; side<=1; side+=2) {
        Drive clear, d, event;
        start(&clear,30);
        d = clear;
        d.lateral = side*WIDTH;
        d.side_speed = side*256;
        event = d;
        event.drifting = 1;
        for (int i=0; i<60; ++i) {
            Drive *each[] = {&clear,&d,&event};
            for (int j=0; j<3; ++j) {
                drive_road(each[j],0);
                drive_step(each[j],1,0,0,-side*40,0,WIDTH,5000*256,1,0,0);
            }
        }
        CHECK(!clear.hits && drive_mag(clear.lateral) < METRE && clear.speed > 30*256);
        CHECK(d.hits == 1 && d.contact == side && d.speed*3 < clear.speed*2);
        CHECK(event.speed > d.speed);
        Drive off = d;
        for (int i=0; i<60; ++i) {
            drive_road(&off,0);
            drive_step(&off,1,0,i < 30 ? -side : 0,-side*40,0,WIDTH,5000*256,1,0,0);
        }
        CHECK(!off.contact && !off.scrape && off.speed > d.speed);
        for (int i=0; i<240; ++i) {
            drive_road(&d,0);
            drive_step(&d,1,0,0,-side*40,0,WIDTH,5000*256,1,0,0);
            CHECK(d.contact == side && d.speed > 13*256);
        }
        CHECK(d.speed < 17*256);
    }
}

static void recovery(void) {
    Drive d;
    start(&d,35);
    for (int i=0; i<27; ++i) step(&d,0,1,1,0);
    int loose = d.loose;
    d.lateral = WIDTH;
    step(&d,0,1,1,32);
    CHECK(d.hits==1 && d.contact==1 && d.lateral<WIDTH);
    CHECK(d.drift<=128 && d.loose<loose && d.scrape==DRIVE_SCRAPE);
    int prior=d.distance;
    drive_step(&d,0,0,0,0,1,WIDTH,5000*256,1,0,0);
    CHECK(d.distance==prior && d.cooldown==120 && !d.lateral);
    CHECK(!d.drift && !d.slip_angle && !d.roll && !d.pitch && !d.heave);
    CHECK(!d.roll_rate && !d.pitch_rate && !d.heave_rate && !d.grade);
    CHECK(!d.heading && !d.spin && !d.path && !d.loose && !d.scrape);
}

/* Any keys on any road stay in range, and mirrored inputs mirror the car. So does a stick with triggers, and the hand brake. */
static void stress(int event, int pad) {
    Drive d, other;
    start(&d,90);
    d.drifting = event;
    other = d;
    unsigned state=1227;
    for (int i=0; i<60000; ++i) {
        if (!(i&7)) state=state*1664525u+1013904223u;
        int slope=(int)(state>>16)-32768;
        int width=(int)(state%5300)+320;
        int turn=(int)((state>>8)%3)-1, bend=(int)(state%6200)-3100;
        int gas=!!(state&3), brake=!!(state&4), boost=!!(state&8);
        for (int j=0; pad && j<3; ++j) d.ease[j]=other.ease[j]=(int)(state>>(4+7*j)&255);
        d.hand=other.hand=pad && state%5==2;
        drive_road(&d,slope);
        drive_road(&other,slope);
        drive_step(&d,gas,brake,turn,bend,0,width,60000*256,2,0,boost);
        drive_step(&other,gas,brake,-turn,-bend,0,width,60000*256,2,0,boost);
        CHECK(!d.finish && drive_mag(d.lateral)<=width);
        CHECK(d.drift>=0 && d.drift<=256 && d.loose>=0 && d.loose<=256);
        CHECK(drive_mag(d.slip_angle)<=DRIVE_NOSE && drive_mag(d.heading)<=DRIVE_NOSE);
        CHECK(drive_mag(d.side_speed)<=30*256 && drive_mag(d.spin)<=512*256);
        CHECK(drive_mag(d.roll)<=768 && drive_mag(d.pitch)<=768);
        CHECK(drive_mag(d.heave)<=48 && drive_mag(d.grade)<=400);
        CHECK(d.lateral==-other.lateral && d.speed==other.speed && d.heading==-other.heading);
        CHECK(d.spin==-other.spin && d.slip_angle==-other.slip_angle && d.hits==other.hits);
        /* Slow down now and then, a fast car never uses the low speeds. */
        if (!(state%97)) d.speed=other.speed=(int)(state>>24)*32-1024;
    }
}

/* Figures of this chassis for test_handling.py, all in Q8: the hardest it
 * corners in m/s² and its slip then, its slip on full power out of a tight
 * bend, and what a second on the brakes takes off its speed. */
static void report(void) {
    Drive d;
    int path = 0, slip = 0, power = 0;
    start(&d,30);
    for (int i=0; i<90; ++i) {
        d.speed = 30*256;
        on_bend(&d,0,0,1,130);
        if (i >= 60) {
            path += d.path;
            slip += d.slip_angle;
        }
    }
    start(&d,20);
    for (int i=0; i<60; ++i) {
        drive_road(&d,0);
        drive_step(&d,1,0,1,200,0,400*256,5000*256,1,0,1);
        if (d.slip_angle > power) power = d.slip_angle;
    }
    start(&d,40);
    for (int i=0; i<60; ++i) on_bend(&d,0,1,0,0);
    printf("{\"corner\":%d,\"slip\":%d,\"power\":%d,\"brake\":%d}\n",
           path*10/573,slip/30,power,40*256-d.speed);
}

/* A player who shifts. The engine stops pulling at its limit, and a lower
 * gear waits until the engine can take it. In first gear one step at full power
 * can be worth more than the last 100 revolutions. */
static void lever(void) {
#ifdef NSFU_GEARS
    Drive d;
    int top[NSFU_GEARS+1];
    start(&d,0);
    drive_lever(&d,0,1);
    CHECK(d.gear == 1);
    for (int gear=1; gear<=NSFU_GEARS; ++gear) {
        CHECK(d.gear == gear);
        for (int i=0; i<900; ++i) step(&d,1,0,0,0);
        top[gear] = d.speed;
        CHECK(((d.speed*drive_spin_q5[gear-1] + 4096) >> 13) <= NSFU_REDLINE+150);
        CHECK(gear == 1 || gear == NSFU_GEARS || top[gear] > top[gear-1]);
        drive_lever(&d,1,0);
    }
    CHECK(d.gear == NSFU_GEARS);
    for (int gear=NSFU_GEARS; gear>1; --gear) {
        d.gear = gear;
        d.speed = (NSFU_REDLINE+100)*8192/drive_spin_q5[gear-2];
        drive_lever(&d,0,1);
        CHECK(d.gear == gear);
        d.speed = -d.speed;
        drive_lever(&d,0,1);
        CHECK(d.gear == gear);
        d.speed = (NSFU_REDLINE-100)*8192/drive_spin_q5[gear-2];
        drive_lever(&d,0,1);
        CHECK(d.gear == gear-1);
    }
#endif
}

int main(void) {
    steering();
    bends();
    slide();
    hand_brake();
    parts();
    load_transfer();
    suspension();
    rail();
    lean();
    recovery();
    lever();
    for (int pad=0; pad<2; ++pad) {
        stress(0,pad);
        stress(1,pad);
    }
    report();
    return 0;
}
