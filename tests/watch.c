/* SPDX-License-Identifier: Apache-2.0
 * Let the player's car fly over a made-up road and watch the cameras, for tests/test_jumps.py. stdin has the number of sectors and of
 * jumps, the bend, the rise and the width of each sector, and the rows of course_jumps. Then each line is a drive: the speed in Q8 m/s,
 * the place beside the middle of the road and along it, which jumps have a camera of their own, and how many pictures it lasts.
 * Prints for each picture the steps of the race before it, and the numbers that the chips draw it with. */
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

#define COURSE_JUMPS jumps
#define COURSE_COUNT sectors
static int sectors, jumps;
static struct Road { short bend,slope,width; unsigned short scenery; } course[512];
static short course_jumps[16][4];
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
#include "flight.h"
#include "motion.h"
#pragma GCC diagnostic pop

int main(void) {
    int speed,lateral,at,choice,pictures,rest=0;
    base=(uintptr_t)&bus-STATE;
    bus.phase=2;
    if(scanf("%d %d",&sectors,&jumps)!=2 || sectors>512 || jumps>16) return 1;
    for(int i=0;i<sectors;i++) if(scanf("%hd %hd %hd",&course[i].bend,&course[i].slope,&course[i].width)!=3) return 1;
    for(int i=0;i<4*jumps;i++) if(scanf("%hd",&course_jumps[i/4][i%4])!=1) return 1;
    for(int i=0;i<2048;i++) inverse[i]=65536/(i?i:1);
    bus.count=sectors;
    while(scanf("%d %d %d %d %d",&speed,&lateral,&at,&choice,&pictures)==5) {
        memset(&driver,0,sizeof driver);
        driver.speed=speed; driver.lateral=lateral; driver.distance=at;
        records.options=jumps_turn(0,choice-JUMPS_USUAL);
        bus.keys=bus.back=0; bus.speed=(speed*3690)>>18;
        camera_reset();
        jumps_restart();
        while(pictures--) {
            const int steps=jumps_slow()?1:2;
            for(int i=0;i<steps;i++) {
                const int was=driver.distance;
                driver.distance+=drive_integral(driver.speed,&rest);
                jumps_step(was);
            }
            bus.distance=driver.distance; bus.lateral=driver.lateral; bus.segment=section(driver.distance);
            camera_step();
            printf("%d %d %d %d %d %d %d %d %d %d %d;",steps,bus.view,bus.back,driver.distance,player_flight.air,
                   bus.eye_distance,bus.eye_lateral,bus.focal,bus.camera_x,bus.camera_y,bus.lift);
        }
        printf("\n");
    }
    return 0;
}
