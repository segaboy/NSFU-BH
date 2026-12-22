/* SPDX-License-Identifier: Apache-2.0
 * Test driver for the race checks and the recorded drift events.
 * scripts/line.py builds it with NSFU_LINE. No package contains it. It
 * presses the same digital buttons as a player, once per displayed frame,
 * and records them for a replay on the real game.
 */
#pragma once
#ifndef LINE_LOG
#define LINE_LOG ((volatile uint16_t *)0x190000)
#endif
#define LINE_FRAMES 8192
#define LINE_GRIP 98 /* Five sixths of what the tyres hold, on the scale of RIVAL_PRO_GRIP. */

// The speed that still makes every bend ahead, however fast the rivals are.
static int line_speed(const Drive *d) {
    return drive_plan(d->speed,section(d->distance),SKILL_PRO,LINE_GRIP*(NSFU_GRIP_FRONT+NSFU_GRIP_REAR));
}

// Follow the rivals' apex line, then move beside anything slower ahead.
static int line_target(void) {
    int here=section(driver.distance), next=section(driver.distance+16*256);
    int outer=section(driver.distance+48*256);
    int edge=bound(pack_edge(next),320,pack_edge(here))-160;
    int lane=bound((course[here].bend+course[next].bend)*4-course[outer].bend*3,-760,760);
    lane=bound(lane,-edge,edge);
#ifdef NSFU_DRIFT
    if(solo) return lane;
#endif
    int nearest=1<<30;
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        int gap=pack_gap(c->distance-driver.distance), closing=driver.speed-c->speed;
        if(c->done || gap<-6*256 || gap>=nearest) continue;
        if(gap>12*256+bound(closing*2,0,70*256) || mag(c->lateral-lane)>=640) continue;
        nearest=gap;
        int left=c->lateral-780, right=c->lateral+780;
        if(left<-edge) lane=right;
        else if(right>edge) lane=left;
        else lane=mag(left-driver.lateral)<mag(right-driver.lateral)?left:right;
    }
    return bound(lane,-edge,edge);
}
// Where the car will be across the road, lead/64 s ahead, if its tyres keep
// pushing as they do now and the road bends as it does halfway there.
static int line_ahead(int lead) {
    int v=driver.speed;
    int bend=course[section(driver.distance+((v*lead)>>7))].bend;
    int push=(((v*driver.path)>>8)*286)>>14;
    int need=((((v*v)>>12)*bend>>6)*131)>>10;
    int half=(lead*lead)>>7;
    return driver.lateral+((driver.side_speed*lead)>>6)+(((push-need)*half)>>6);
}
static int line_race(int over) {
    static int turn;
    int error=line_target()-line_ahead(LINE_LEAD);
    int wide=mag(driver.lateral)>pack_edge(section(driver.distance))-300;
    turn=error>(turn>0?80:200)?1:error<(turn<0?-80:-200)?-1:0;
    int keys=over>300?2:over<0 && !wide?1:0;
    if(turn) return keys|(turn>0?8:4);
    return keys==1 && mag(course[section(driver.distance+32*256)].bend)<60?129:keys;
}
// In the drift events, brake and steer into every bend, then hold the slide
// with power and the key while the car stays outside the rivals' line. In
// Drift Attack, drive with grip for a moment to bank a chain before a hit
// takes it.
#ifndef LINE_SWING
#define LINE_SWING 24  /* Look-ahead in 1/64 s while the car slides. */
#define LINE_BAND 280  /* Q8 metres off the line before the key changes. */
#define LINE_LOOSE 200 /* Brake again below this much looseness. */
#define LINE_BEND 10   /* Milliradians per 8 m that are worth a slide. */
#define LINE_BANK 6000 /* Points worth banking. */
#endif
static int line_slide(int over) {
    static int turn, brake;
    int k=section(driver.distance), edge=pack_edge(k);
    int bend=course[section(driver.distance+((driver.speed*20)>>6))].bend;
    int error=line_target()-line_ahead(LINE_SWING);
    turn=error>(turn>0?-LINE_BAND:LINE_BAND)?1:error<(turn<0?LINE_BAND:-LINE_BAND)?-1:turn;
    if(mag(bend)<LINE_BEND && mag(error)<LINE_BAND && driver.loose<60) turn=0;
    if(turn*bend<=0 || driver.speed<14*256 || driver.loose>=250) brake=0;
    else if(driver.loose<LINE_LOOSE && mag(bend)>=LINE_BEND) brake=1;
    int keys=brake || over>300?2:over>0 || mag(driver.lateral)>edge-200?0:1;
    return turn?keys|(turn>0?8:4):keys;
}
static int line_keys(int pressed) {
    int keys=1, slide=driver.drifting;
#ifdef NSFU_DRIFT
    static int banking;
    if(attack) banking=event.chain && (banking || event.chain>=LINE_BANK);
    else banking=0;
    slide=slide && !banking;
#endif
    if(JOB->phase==2) {
        int over=driver.speed-line_speed(&driver)-LINE_MARGIN*64;
        keys=slide?line_slide(over):line_race(over);
    }
    keys|=pressed&~1;
    if((unsigned)JOB->frame<LINE_FRAMES) LINE_LOG[JOB->frame]=keys;
    return keys;
}
