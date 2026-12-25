/* SPDX-License-Identifier: Apache-2.0
 * The two motors of a gamepad. The heavy one is for hits and for the rail, the light one for everything else that a driver
 * feels in the wheel. The rules are the port's own. Board v22 stops both a quarter of a second after the last word, so the game
 * writes one for every picture in which they turn. */
#pragma once

#define PLAY_MOTORS 0x05000010u      /* The heavy motor in the low byte, and the light one above it. */
static struct { int hit, gear, shift, racing, busy; } shake;

static void shake_restart(void) { shake.hit=shake.gear=shake.shift=shake.racing=0; }
/* Behind every step of a race, before sounds.h forgets the hit. Less than 1 m/s is no more than a touch. */
static void shake_step(void) {
    int hard=driver.knock[0]<256?0:bound(48+(driver.knock[0]>>4),0,255);
    if(hard>shake.hit) shake.hit=hard;
}
/* Nitrous, a slide, locked wheels, the next gear, and an engine at its limit on the drag strip. */
static int shake_light(void) {
    int moves=driver.speed>5*256, light=JOB->boosting?56:0;
    int slides=!moves?0:driver.hand?80:bound((mag(driver.slip_angle)-896)>>5,0,96);
    if(slides>light) light=slides;
    if(shake.gear && JOB->gear>shake.gear && !driver.countdown) shake.shift=3;
    shake.gear=JOB->gear;
    if(shake.shift) { --shake.shift; light=112; }
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG && drag.rpm>=NSFU_REDLINE && (JOB->frame&2)) light=160;
#endif
    return light;
}
/* Once in every picture. In a pause and in the menu both motors rest. */
static void shake_play(void) {
    int racing=JOB->phase==1 || JOB->phase==2;
    unsigned word=0;
    if(!hub_live()) return;
#ifdef NSFU_DRAG_COURSE
    if(shake.racing && JOB->phase==5 && drag.status) shake.hit=255; /* That was the end of the car. */
#endif
    if(!option(OPTION_STILL) && JOB->phase && JOB->phase!=3) {
        int heavy=shake.hit, light=racing?shake_light():0;
        if(racing && driver.scrape>DRIVE_SCRAPE-9 && driver.speed>3*256) {
            if(heavy<56) heavy=56;
            if(light<40) light=40;
        }
        word=(unsigned)heavy|(unsigned)light<<8;
    }
    shake.hit-=(shake.hit>>2)+(shake.hit>0);
    if(word || shake.busy) PORT(PLAY_MOTORS)=word;
    shake.busy=!!word;
    shake.racing=racing;
}
