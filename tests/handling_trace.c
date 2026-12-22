/* SPDX-License-Identifier: Apache-2.0
 * Host measurements of the 60 Hz guest driving model. scripts/handling_trace.py
 * builds this against two revisions of driving.h and rival.h, so it only uses
 * what both have. Reads manoeuvres on stdin and prints one row per step. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "driving.h"

#define COURSE_COUNT 64
static struct { int bend; } course[COURSE_COUNT];
#include "rival.h"

static Drive start(double kmh) {
    Drive d;
    drive_init(&d);
    d.countdown = 0;
    d.speed = (int)lround(kmh*256/3.6);
    return d;
}

static void step(Drive *d, int gas, int brake, int key, int bend, double width) {
    drive_road(d,0);
    drive_step(d,gas,brake,key,bend,0,(int)(width*256),60000*256,1,0,0);
}

/* Kilometres per hour at which a car can still be held within three metres of
 * its line for four seconds, round a bend of this radius. The throttle keeps
 * the speed, or stays down on full power. */
static double fastest(double radius, int power) {
    double low = 20, high = 340;
    int bend = (int)lround(8000/radius);
    for (int round=0; round<12; round++) {
        double kmh = (low+high)/2;
        Drive d = start(kmh);
        int speed = d.speed, i;
        for (i=0; i<240 && d.lateral > -3*256; i++) {
            if (power) d.speed = speed;
            step(&d,power || d.speed < speed,0,d.lateral < 77,bend,60);
        }
        if (i == 240 && d.speed*20 > speed*19) low = kmh; else high = kmh;
    }
    return low;
}

int main(void) {
    static const double radius[] = {250,160,100,63,36};
    char name[32];
    double kmh, width;
    int parts;
    puts("move,step,gas,brake,key,bend,speed_kmh,distance_m,across_m,across_ms,slip_deg,steer_deg,roll_deg,pitch_deg,hits");
    while (scanf("%31s %lf %lf %d",name,&kmh,&width,&parts) == 4) {
        Drive d = start(kmh);
        for (int row=0; parts--; ) {
            int steps, gas, brake, key, bend;
            if (scanf("%d %d %d %d %d",&steps,&gas,&brake,&key,&bend) != 5) return 1;
            while (steps--) {
                step(&d,gas,brake,key,bend,width);
                printf("%s,%d,%d,%d,%d,%d,%.2f,%.3f,%.3f,%.3f,%.2f,%.2f,%.2f,%.2f,%d\n",name,++row,
                       gas,brake,key,bend,d.speed*3.6/256,d.distance/256.0,d.lateral/256.0,
                       d.side_speed/256.0,d.slip_angle/256.0,d.steer/256.0,d.roll/256.0,d.pitch/256.0,d.hits);
            }
        }
    }
    for (unsigned i=0; i<sizeof radius/sizeof *radius; i++)
        fprintf(stderr,"corner %.0f %.1f\n",radius[i],fastest(radius[i],0));
    fprintf(stderr,"power 100 %.1f\n",fastest(100,1));
    for (int i=0; i<COURSE_COUNT; i++) course[i].bend = 80;
    for (int pro=0; pro<2; pro++)
        fprintf(stderr,"rival %d %.1f\n",pro,drive_ai_plan(41*256,0,pro)*3.6/256);
    return 0;
}
