/* SPDX-License-Identifier: Apache-2.0
 * 30 Hz camera and field poses, taken directly from the 60 Hz physics.
 * The camera lags the steering wheel and backs off while under boost.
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
static void camera_step(void) {
    for(int i=0;i<6;++i) {
        volatile RaceCar *now=JOB->field+i, *draw=JOB->scene+i;
        draw->distance=now->distance;
        draw->lateral=now->lateral;
        draw->yaw=now->yaw;
        draw->speed=now->speed;
    }
    JOB->view=option(OPTION_CLOSE)?VIEW_CLOSE:VIEW_FAR;
#ifdef NSFU_HUB
    if(driver.finish && hub_live()) JOB->view=VIEW_BACK;
#endif
    JOB->drift=driver.drift;
    JOB->roll=driver.roll;
    JOB->pitch=driver.pitch;
    JOB->heave=driver.heave;
    JOB->slip_angle=driver.slip_angle;
    // The body turns with the chassis. A trace of the steering wheel shows a
    // tap at once, before the nose has had time to move.
    int yaw=driver.heading+(JOB->steer>>3);
    JOB->body_yaw=bound(yaw,-6144,6144);
    if(JOB->phase==2) {
        int corner=bound(course[section(JOB->distance+4096)].bend,-100,100);
        int speed=bound(JOB->speed,0,320);
        int look=(corner*bound(speed,0,120))>>4;
        int pull=speed+(JOB->boosting?576:0)+(driver.drift>>1);
        camera_pan=follow(camera_pan,bound((yaw>>1)+look,-4700,4700),2);
        camera_pull=follow(camera_pull,pull,2);
        camera_lift=follow(camera_lift,(JOB->pitch>>2)-(speed>>1),2);
        if(driver.drift>32) ++JOB->drift_ticks;
#define PEAK(a,b) do { if(mag(b)>JOB->a) JOB->a=mag(b); } while(0)
        PEAK(peak_slip,JOB->slip_angle); PEAK(peak_roll,JOB->roll);
        PEAK(peak_pitch,JOB->pitch); PEAK(peak_heave,JOB->heave);
#undef PEAK
    }
    JOB->camera_x=320-(camera_pan>>8);
    JOB->camera_y=207+(camera_lift>>5)+JOB->shake*((JOB->frame&1)?1:-1);
    JOB->camera_z=camera_pull&~31;
}
