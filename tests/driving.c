/* Host-only checks of the same header the board executes. Synthetic inputs.
 * Adapted test scenarios from Michael Malura's re-nfsu. See NOTICE. */
#include <stdio.h>
#include <stdlib.h>
#include "driving.h"
#define COURSE_COUNT 64
static struct { int bend; } course[COURSE_COUNT];
#include "rival.h"

#define CHECK(e) do { if (!(e)) { fprintf(stderr, "check failed at %d: %s\n", __LINE__, #e); exit(1); } } while(0)

static void tick(Drive *d, int gas, int brake, int steer, int recover, int boost) {
    drive_step(d, gas, brake, steer, 0, recover, 6*256, 5000*256, 1, 0, boost);
}

static void start(Drive *d) {
    drive_init(d);
    for (int i=0; i<162; ++i) {
        CHECK(drive_digit(d)==3-i/54);
        tick(d,1,0,1,0,1);
    }
    CHECK(!drive_digit(d) && !d->ticks && !d->speed && !d->distance && !d->lateral);
}

static void crossing(Drive *d, int metres, int t) {
    int prev = d->distance;
    d->distance = metres*256;
    d->ticks = t;
    drive_score(d,prev,1000*256,2,0);
}

static void score_tests(void) {
    Drive d;
    start(&d);
    crossing(&d,800,1); /* jump well beyond first split */
    CHECK(!d.max_checkpoint && d.missed);
    crossing(&d,1000,2);
    CHECK(!d.lap && !d.finish && d.missed);
    crossing(&d,320,3);
    CHECK(!d.max_checkpoint && !d.missed);
    crossing(&d,330,4);
    CHECK(d.max_checkpoint==1 && d.split_time==4);
    crossing(&d,660,5);
    CHECK(d.max_checkpoint==2);
    crossing(&d,1000,6);
    CHECK(d.max_checkpoint==5 && d.lap==1 && d.lap_time==6);
    crossing(&d,990,7);
    crossing(&d,1010,8);
    CHECK(d.max_checkpoint==5 && d.lap==1 && d.lap_time==6);
    crossing(&d,1330,9);
    CHECK(d.max_checkpoint==6);
    crossing(&d,1660,10);
    CHECK(d.max_checkpoint==7);
    crossing(&d,2000,11);
    CHECK(d.max_checkpoint==10 && d.lap==2 && d.finish==1 && d.best_lap==5);
    tick(&d,1,0,1,1,1);
    CHECK(d.ticks==11 && d.finish==1);
    start(&d);
    drive_step(&d,0,0,0,0,0,6*256,1000*256,1,1000*256,0);
    CHECK(d.finish==2 && d.place==2 && d.ticks==1);
    tick(&d,1,0,0,0,0);
    CHECK(d.ticks==1 && d.finish==2);
}

static void fixed_tests(void) {
    for (int n=-65535; n<=65535; ++n) {
        int residual=0;
        CHECK(drive_integral(n,&residual)==n/60 && residual==n%60);
    }
    for (int n=32*256; n<=65536*256; n+=907) {
        CHECK(abs(drive_fraction(n,5536481) - (33*n+50)/100)<=1);
        CHECK(abs(drive_fraction(n,11072963) - (66*n+50)/100)<=1);
    }
    Drive d;
    start(&d);
    d.speed=40*256;
    d.side_speed=4*256;
    d.lateral=6*256+1;
    drive_wall(&d,6*256);
    CHECK(d.hits==1 && d.lateral==6*256);
    /* Normal impulse 4.4 m/s, tangential loss 1.32 m/s. */
    CHECK(abs(d.side_speed+102)<=2 && abs(d.speed-9902)<=3);
    /* Upstream digital steering at 35.556 m/s has a max of 11 * 1.45.
     * The initial edge is capped by 110 * 1.65 * 4.5 * 0.78 / 60. */
    start(&d);
    d.speed=9102;
    d.steer=drive_steering(&d,1,256,0);
    CHECK(abs(d.steer-2718)<12);
    for(int i=0;i<20;++i) d.steer=drive_steering(&d,1,256,0);
#ifdef NSFU_GEARS
    CHECK(abs(d.steer-4083*NSFU_STEER_Q8/256)<32);
#else
    CHECK(abs(d.steer-4083)<32);
#endif
}

static void handling_tests(void) {
    Drive d, other;
    start(&d);
    for(int i=0;i<600;++i) tick(&d,0,0,1,0,0);
    CHECK(!d.speed && !d.distance && !d.lateral);
    start(&d);
    start(&other);
    for(int i=0;i<120;++i) {
        tick(&d,1,0,1,0,0);
        tick(&other,1,0,-1,0,0);
    }
    CHECK(d.lateral>0 && other.lateral<0 && d.steer>0 && other.steer<0);
    for(int i=0;i<60;++i) tick(&d,1,0,1,0,0);
    CHECK(d.hits && d.lateral<=6*256);
    int before=d.distance;
    tick(&d,0,0,0,1,0);
    CHECK(!d.speed && !d.lateral && d.distance==before && d.cooldown==120);
    for(int i=0;i<119;++i) tick(&d,1,0,0,1,0);
    CHECK(d.speed && d.cooldown==1);
    tick(&d,1,0,0,1,0);
    CHECK(!d.speed && d.cooldown==120);
    for(int i=0;i<180;++i) tick(&d,0,1,0,0,0);
    CHECK(d.speed<-256 && d.wrong_way && drive_kmh(&d)<0);
    for(int i=0;i<180;++i) tick(&d,1,0,0,0,0);
    CHECK(d.speed>0 && !d.wrong_way);
    start(&d);
    start(&other);
    for(int i=0;i<120;++i) {
        tick(&d,1,0,0,0,0);
        tick(&other,1,0,0,0,1);
    }
    CHECK(other.distance>d.distance);
#ifdef NSFU_GEARS
    start(&d);
    start(&other);
    d.gear=1;
    other.gear=NSFU_GEARS;
    for(int i=0;i<60;++i) {
        tick(&d,1,0,0,0,0);
        tick(&other,1,0,0,0,0);
    }
    CHECK(d.distance>other.distance);
#endif
}

static void speed_tests(void) {
    Drive d;
    start(&d);
    while(d.speed<7112 && d.ticks<1200) tick(&d,1,0,0,0,0);
    int time=d.ticks;
    CHECK(time<1200 && !d.lateral);
    int from=d.distance;
    while(d.speed>0 && d.ticks<time+1200) tick(&d,0,1,0,0,0);
    int metres=d.distance-from;
    CHECK(d.ticks<time+1200 && metres>20*256 && metres<60*256);
    start(&d);
    for(int i=0;i<3600;++i) tick(&d,1,0,0,0,0);
    int top=drive_kmh(&d);
#ifdef NSFU_RX7_REFERENCE
    CHECK(time>3*60 && time<9*60 && top>180 && top<340);
#endif
    printf("0..100 km/h %.2f s, braking %.2f m, 60 s speed %d km/h\n",time/60.,metres/256.,top);
}

static void rival_tests(void) {
    CHECK(drive_ai_target(35*256,0)==41*256);
    course[1].bend=125;
    /* A radius of 64m at 6.75 m/s² yields sqrt(432) = 20.8m/s.
     * Two sectors before the turn the braking envelope is sqrt(432+320). */
    CHECK(abs(drive_ai_target(35*256,1)-5321)<=2);
    CHECK(abs(drive_ai_target(35*256,63)-7020)<=2);
    course[1].bend=-125;
    CHECK(abs(drive_ai_target(35*256,1)-5321)<=2);
    CHECK(drive_ai_speed(21*256,3,1,0)>21*256);
    CHECK(drive_ai_speed(21*256,0,1,10)<21*256);
    CHECK(drive_ai_speed(0,0,1,0)==17);
}

int main(void) {
    fixed_tests();
    score_tests();
    handling_tests();
    speed_tests();
    rival_tests();
    return 0;
}
