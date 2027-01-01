/* SPDX-License-Identifier: Apache-2.0
 * 30 Hz camera and field poses, taken directly from the 60 Hz physics.
 * The camera lags the steering wheel and backs off while under boost. The one
 * at the bumper is fixed to the car. While the player looks back, each of them
 * stands on the other side of the car and looks the other way.
 */
#pragma once
static int camera_pan,camera_lift,camera_pull;
static void camera_reset(void) {
    camera_pan=camera_lift=camera_pull=0;
    JOB->drift_ticks=JOB->peak_slip=JOB->peak_roll=JOB->peak_pitch=JOB->peak_heave=0;
    JOB->four_frames=0;
    for(int i=0;i<6;i++) JOB->draws[i]=0;
}
static int follow(int x,int goal,int rate) {
    int step=(mag(goal-x)+((1<<rate)-1))>>rate;
    return goal>x?x+step:x-step;
}
#ifdef COURSE_HILLS
#include "jumps.h"
#else
/* How far the camera is above its place over the road, and the player's car above its own in the picture, in Q10 metres. */
#define camera_up() 0
#define car_up() 0
#define car_flies() 0
#define jumps_slow() 0
#define jumps_rest 0
#define jumps_first(down) 0
#endif
/* Integrate only the interpolated change of direction, so the skyline goes on across the borders of the sectors. */
static void towers_turn(void) {
    static int last,yaw,shown;
    int here=JOB->segment,front=JOB->distance&2047;
#ifdef HOLD_VIEW
    here=0; front=0;
#endif
    int away=0;
#if defined(COURSE_HILLS) && defined(NSFU_HUB)
    if(JOB->view==VIEW_JUMP) for(int j=here;j!=JOB->eye_segment;) {
        away+=course[j].bend;
        if(++j==COURSE_COUNT) j=0;
    }
#endif
    if(JOB->phase==1) yaw=shown=0;
    else if(here!=last && (last+1==here || (!here && last==COURSE_COUNT-1))) yaw+=course[last].bend;
    else if(here!=last && (here+1==last || (!last && here==COURSE_COUNT-1))) yaw-=course[here].bend;
    last=here;
    shown+=(yaw+((course[here].bend*front)>>11)-shown)>>2;
    JOB->towers=(shown+away)>>2;
}
/* Where the sky and the towers are in this picture. They lie on two other chips than the street. The towers go by faster than the
 * clouds, and when the camera tips with the road, they go up or down by half a row for each centimetre. */
static void sky_step(void) {
    const int relative=facing(FROM(lateral));
    int steer=JOB->body_yaw>>8, ground=bound(JOB->camera_y-207,-8,8);
    if(VIEW->field<0) steer=(320-JOB->camera_x)*3>>3; // The sky keeps to the far end of the road.
#ifdef COURSE_HILLS
    ground+=JOB->tilt>>1;
#endif
    JOB->sky=bound(96+steer+((relative*3)>>8),0,192)*4;
    JOB->towers=(192+JOB->towers+steer*3+((relative*7)>>8)+(looks_back?512:0))&1023;
    JOB->roofs=-ground&255;
    JOB->ground=(216+ground)<<16;
    JOB->horizon=JOB->camera_y;
}
/* The menu and the results always show the car. */
static int camera_view(void) {
#ifdef NSFU_HUB
    if(driver.finish && hub_live()) return VIEW_BACK;
#ifdef COURSE_HILLS
    if(watch.shot && JOB->phase==2) return VIEW_JUMP;
#endif
    if(JOB->phase && hub_live() && camera_choice(RECORDS->options)==CAMERA_BUMPER) return VIEW_BUMPER;
    // The mesh of a car that is not made of blocks has no front. So nobody sees it.
    if(looks_back && !HUB->worn) return VIEW_BUMPER;
#endif
    return option(OPTION_CLOSE)?VIEW_CLOSE:VIEW_FAR;
}
static void camera_step(void) {
    for(int i=0;i<6;++i) {
        volatile RaceCar *now=JOB->field+i, *draw=JOB->scene+i;
        draw->distance=now->distance;
        draw->lateral=now->lateral;
        draw->yaw=now->yaw;
        draw->speed=now->speed;
    }
    if(JOB->view==VIEW_BUMPER) camera_pan=camera_lift=0; // The others begin behind the car.
#ifdef NSFU_HUB
    int looked=JOB->back, back=!!(JOB->keys&PRESS_BACK);
#ifdef COURSE_HILLS
    if(JOB->phase==2) { watch_step(); back|=watch.shot; }
#endif
    JOB->back=hub_live() && (JOB->phase==1 || JOB->phase==2) && back;
#endif
    JOB->view=camera_view();
    JOB->eye_distance=JOB->distance; JOB->eye_lateral=JOB->lateral; JOB->eye_segment=JOB->segment; JOB->focal=400;
    JOB->drift=driver.drift;
    JOB->roll=driver.roll;
    JOB->pitch=driver.pitch;
    JOB->heave=driver.heave;
    JOB->slip_angle=driver.slip_angle;
    // The body turns with the chassis. A trace of the steering wheel shows a
    // tap at once, before the nose has had time to move.
    int yaw=driver.heading+(JOB->steer>>3);
    JOB->body_yaw=bound(yaw,-6144,6144);
    if(JOB->view==VIEW_BUMPER) {
        // Seven pixels for each degree, which is 256 here. The skyline moves by eight rows at most.
        camera_pan=bound(7*yaw,-160*256,160*256);
        camera_lift=bound(7*JOB->pitch>>3,-8*32,8*32);
        camera_pull=0;
    } else if(JOB->phase==2) {
        int corner=bound(course[section(JOB->distance+4096)].bend,-100,100);
        int speed=bound(JOB->speed,0,320);
        int look=(corner*bound(speed,0,120))>>4;
        int pull=speed+(JOB->boosting?576:0)+(driver.drift>>1);
        camera_pan=follow(camera_pan,bound((yaw>>1)+look,-4700,4700),2);
        camera_pull=follow(camera_pull,pull,2);
        camera_lift=follow(camera_lift,bound((JOB->pitch>>2)-(speed>>1),-320,256),2);
    }
    int pan=camera_pan, lift=camera_lift;
#ifdef NSFU_HUB
    // Half a circle around the car changes the side of the next bend and the direction in which the nose dives. The
    // yaw of the car stays the same in the picture. The camera behind the car goes on meanwhile.
    if(looks_back) {
        static int behind_pan,behind_lift;
        if(JOB->view==VIEW_BUMPER) lift=-lift;
        else {
            int corner=bound(course[section(JOB->distance-4096)].bend,-100,100), speed=bound(JOB->speed,0,320);
            int side=bound((yaw>>1)-((corner*bound(speed,0,120))>>4),-4700,4700);
            int down=bound(-(JOB->pitch>>2)-(speed>>1),-320,256);
            if(JOB->phase==1) side=down=0;
            behind_pan=pan=looked?follow(behind_pan,side,2):side;
            behind_lift=lift=looked?follow(behind_lift,down,2):down;
        }
    }
#endif
    if(JOB->phase==2) {
        if(driver.drift>32) ++JOB->drift_ticks;
#define PEAK(a,b) do { if(mag(b)>JOB->a) JOB->a=mag(b); } while(0)
        PEAK(peak_slip,JOB->slip_angle); PEAK(peak_roll,JOB->roll);
        PEAK(peak_pitch,JOB->pitch); PEAK(peak_heave,JOB->heave);
#undef PEAK
    }
    JOB->camera_x=320-(pan>>8);
    JOB->camera_y=207+(lift>>5)+JOB->shake*((JOB->frame&1)?1:-1);
    JOB->camera_z=camera_pull&~31;
#ifdef COURSE_HILLS
    jumps_camera();
#endif
}
