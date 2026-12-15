/* SPDX-License-Identifier: Apache-2.0
 * 30 Hz pose interpolation between the two halves of a 60 Hz substep batch.
 * The camera lags the steering wheel and backs off while under boost.
 */
#pragma once
static RaceCar old_field[6];
static int old_roll,old_pitch,old_heave,old_slip;
static int camera_pan,camera_lift,camera_pull;
static void camera_save(void) {
    for(int i=0;i<6;++i) {
        old_field[i].distance=JOB->field[i].distance;
        old_field[i].lateral=JOB->field[i].lateral;
        old_field[i].yaw=JOB->field[i].yaw;
    }
    old_roll=driver.roll; old_pitch=driver.pitch;
    old_heave=driver.heave; old_slip=driver.slip_angle;
}
static void camera_reset(void) {
    camera_pan=camera_lift=camera_pull=0;
    JOB->drift_ticks=JOB->peak_slip=JOB->peak_roll=JOB->peak_pitch=JOB->peak_heave=0;
    JOB->four_frames=0;
    for(int i=0;i<6;i++) JOB->draws[i]=0;
    camera_save();
}
static int blend(int a,int b,int half) { return half?(a+b)>>1:b; }
static int follow(int x,int goal,int rate) {
    int step=(mag(goal-x)+((1<<rate)-1))>>rate;
    return goal>x?x+step:x-step;
}
static void camera_step(void) {
    int half=!(JOB->frame&1) && driver.ticks && driver.cooldown<117 && JOB->phase==2;
    for(int i=0;i<6;++i) {
        RaceCar *old=old_field+i;
        volatile RaceCar *now=JOB->field+i, *draw=JOB->scene+i;
        // A recycled traffic car must not fly through the camera.
        int mix=half && mag(old->distance-now->distance)<8*256;
        draw->distance=blend(old->distance,now->distance,mix);
        draw->lateral=blend(old->lateral,now->lateral,mix);
        draw->yaw=blend(old->yaw,now->yaw,mix);
        draw->speed=now->speed;
    }
    JOB->drift=driver.drift;
    JOB->roll=blend(old_roll,driver.roll,half);
    JOB->pitch=blend(old_pitch,driver.pitch,half);
    JOB->heave=blend(old_heave,driver.heave,half);
    JOB->slip_angle=blend(old_slip,driver.slip_angle,half);
    int yaw=((JOB->steer*(512-driver.drift))>>9)+JOB->slip_angle;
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
