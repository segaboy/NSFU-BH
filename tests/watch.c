/* SPDX-License-Identifier: Apache-2.0
 * Let the player's car fly over a made-up road and watch the cameras, for tests/test_jumps.py. stdin has the number of sectors and of
 * jumps, the bend, the rise and the width of each sector, and the rows of course_jumps. Then each line is a drive: the speed in Q8 m/s,
 * the place beside the middle of the road and along it, which jumps have a camera of their own, how many pictures it lasts, and a
 * pedal: 1 the throttle, -1 the brake, 0 none, and 2 when the car keeps its speed.
 * Prints for each picture the steps of the race before it, the numbers that the chips draw it with, how steep the car goes, where the
 * sky and the ground begin, and how much the cars lean. Two others drive some way in front. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define NSFU_PACK
#define NSFU_HUB
#define NATIVE_480
static uintptr_t base;
#define BASE base
#define PS1_GPU_BASE 0u
#include "board.h"
static RaceBus bus;

#define COURSE_HILLS 1
#define COURSE_JUMPS jumps
#define COURSE_COUNT sectors
static int sectors, jumps;
static struct Road { short bend,slope,width; unsigned short scenery; } course[512];
static short course_jumps[16][3];
static int section(int distance) { return (distance>>11)%sectors; }
static int inverse[2048];

/* A made-up car. Only its speed matters here. */
#define NSFU_GEARS 5
#define NSFU_IDLE 1000
#define NSFU_REDLINE 8000
#define NSFU_DRAG_Q20 250
#define NSFU_RPM_SCALE 2100
#define NSFU_NITRO_SCALE 2300
#define NSFU_STEER_Q8 256
#define FLAT(x) x,x,x,x,x,x,x,x,x
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wunused-variable"
static const int drive_spin_q5[]={12800,8000,5600,4000,3200};
static const int drive_shift_kmh[]={70,110,155,210,1024};
static const int drive_nitro_q8[]={800,700,600,500,400};
static const int drive_force_q8[]={FLAT(2450),FLAT(2150),FLAT(1800),FLAT(1500),FLAT(1300)};
#include "driving.h"
static Drive driver;
static int crash;
static struct { int worn; } hub={1};
static struct { unsigned options; } records;
#define HUB (&hub)
#define RECORDS (&records)
static int hub_live(void) { return 1; }
#include "options.h"
static int option(unsigned n) { return !!(records.options&n); }
enum { PACK_PLAYER=6 };
#define looks_back (bus.back)
static int facing(int n) { return looks_back?-n:n; }
#include "flight.h"
#include "motion.h"
#pragma GCC diagnostic pop

int main(void) {
    int speed,lateral,at,choice,pictures,pedal,rest=0;
    (void)crash; /* Only the race reads it. */
    base=(uintptr_t)&bus-STATE;
    bus.phase=2;
    if(scanf("%d %d",&sectors,&jumps)!=2 || sectors>512 || jumps>16) return 1;
    for(int i=0;i<sectors;i++) if(scanf("%hd %hd %hd",&course[i].bend,&course[i].slope,&course[i].width)!=3) return 1;
    for(int i=0;i<3*jumps;i++) if(scanf("%hd",&course_jumps[i/3][i%3])!=1) return 1;
    for(int i=0;i<2048;i++) inverse[i]=65536/(i?i:1);
    bus.count=sectors;
    while(scanf("%d %d %d %d %d %d",&speed,&lateral,&at,&choice,&pictures,&pedal)==6) {
        memset(&driver,0,sizeof driver);
        driver.speed=speed; driver.lateral=lateral; driver.distance=at;
        records.options=jumps_turn(0,choice-JUMPS_USUAL);
        bus.segment=section(at); bus.phase=1; towers_turn(); bus.phase=2; /* As at the start, where the sky belongs to the road. */
        bus.keys=bus.back=0; bus.speed=(speed*3690)>>18;
        camera_reset();
        jumps_restart();
        player_flight.rise=fly_climb(fly_slope(at),speed); /* It is on its way already. */
        while(pictures--) {
            const int steps=jumps_slow()?1:2;
            for(int i=0;i<steps;i++) {
                jumps_pull();
                if(pedal<2 && !driver.aloft) drive_pedals(&driver,256*(pedal>0),256*(pedal<0),0,0);
                driver.distance+=drive_integral(driver.speed,&rest);
                jumps_step();
            }
            bus.distance=driver.distance; bus.lateral=driver.lateral; bus.segment=section(driver.distance);
            for(int i=0;i<2;i++) bus.field[i]=(RaceCar){.distance=driver.distance+5000*(i+1),.speed=driver.speed};
            camera_step();
            towers_turn();
            sky_step();
            printf("%d %d %d %d %d %d %d %d %d %d %d %d %d %d ",steps,bus.view,bus.back,driver.distance,driver.aloft?player_high():0,
                   bus.eye_distance,bus.eye_lateral,bus.focal,bus.camera_x,bus.camera_y,bus.lift,bus.tilt,driver.climb,driver.speed);
            printf("%d %d %d %d %d %d %d;",bus.sky,bus.towers,bus.roofs,bus.ground>>16,bus.pitch,bus.lean[0],bus.lean[1]);
        }
        printf("\n");
    }
    return 0;
}
