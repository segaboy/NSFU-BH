/* SPDX-License-Identifier: Apache-2.0
 * Let cars drive over a made-up road with hills, for tests/test_jumps.py. stdin has the number of sectors and of gaps, the rise of
 * each sector and the rows of course_jumps. Then each line is a car: its speed in Q8 m/s, where it starts and how many steps it goes.
 * Prints where it is after each step, what fly_step() says, how high it is in Q12 cm, and how fast it came down. */
#include <stdint.h>
#include <stdio.h>
#define COURSE_HILLS 1
#define COURSE_JUMPS jumps
#define COURSE_COUNT sectors
enum { PACK_PLAYER=6 };
static int sectors, jumps;
static struct { short bend,slope,width; unsigned short scenery; } course[512];
static short course_jumps[16][3];
static int section(int distance) { return (distance>>11)%sectors; }
#include "flight.h"

int main(void) {
    int speed,at,steps,n;
    if(scanf("%d %d",&sectors,&jumps)!=2 || sectors>512 || jumps>16) return 1;
    for(int i=0;i<sectors;i++) { if(scanf("%d",&n)!=1) return 1; course[i].slope=(short)n; }
    for(int i=0;i<3*jumps;i++) { if(scanf("%d",&n)!=1) return 1; course_jumps[i/3][i%3]=(short)n; }
    while(scanf("%d %d %d",&speed,&at,&steps)==3) {
        Flight *f=flights+PACK_PLAYER;
        int rest=0;
        fly_reset(f);
        f->rise=fly_climb(fly_slope(at),speed);
        printf("%d %d %d;",jumps_ahead(at),jumps_clear(at),fly_beyond(at,at+20*2048));
        while(steps--) {
            const int sum=speed+rest;
            at+=sum/60; rest=sum%60;
            printf("%d %d %d %d;",at,fly_step(f,at,speed),f->air,f->hit);
        }
        printf("\n");
    }
    return 0;
}
