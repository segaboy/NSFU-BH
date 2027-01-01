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
#ifdef NSFU_DRAG_COURSE
// On a drag strip, launch and shift in the green band, use nitrous from third
// gear on, and take the lane that is open the longest.
static int line_drag(void) {
    static int before, pressed, rest, spray;
    int gear=driver.gear, rise=drag.rpm-before, keys=1;
    int over=drive_target_rpm[gear]+drag_window(gear,JOB->pro)/20;
    before=drag.rpm;
    if(driver.countdown) { // A waiting engine gains 145 rpm per step.
        pressed=rest=spray=0;
        return driver.countdown*145<over-NSFU_IDLE;
    }
    if(!pressed && gear<NSFU_GEARS && (drag.rpm+rise>=over || drag_quality(drag.rpm,gear,JOB->pro)==100)) keys|=512;
    pressed=keys&512;
    if(JOB->boost<=0) spray=0;
    else if(gear>=3 && JOB->boost>=15) spray=1;
    if(spray) keys|=128;
    int pace, other, room=drag_room(PACK_PLAYER,drag.lane,&pace), pick=0;
    if(rest) --rest;
    else if(room<3*driver.speed) {
        // It also looks for a way through the next lane into the one behind it.
        for(int lane=0;lane<4;lane++) {
            int side=lane<drag.lane?-1:1, next=drag.lane+side, gap=drag_room(PACK_PLAYER,lane,&other);
            if(gap<=room+8*256 || drag_wall(side<0?next:drag.lane,driver.distance,driver.speed)) continue;
            if(mag(lane-drag.lane)>1 && (drag_room(PACK_PLAYER,next,&other)<driver.speed ||
                                         drag_wall(side<0?next-1:next,driver.distance,2*driver.speed))) continue;
            room=gap;
            pick=side;
        }
        // A second before its lane ends, it pushes into an open one, unless a car there is so slow that a touch ends the race.
        for(int side=-1;side<=1 && !pick;side+=2)
            if((unsigned)(drag.lane+side)<4 && drag_open(drag.lane,driver.distance,1)<driver.speed &&
               drag_open(drag.lane+side,driver.distance,1)>2*driver.speed &&
               (drag_room(PACK_PLAYER,drag.lane+side,&other)>driver.speed || driver.speed-other<30*256)) pick=side;
        if(pick) { keys|=pick<0?4:8; rest=8; }
        else if(room<driver.speed && pace<driver.speed) keys=2;
    }
    return keys;
}
#endif
#ifndef has_lever
#define has_lever 0 /* The labs have no options page, */
#endif
#ifndef jumps_rest
#define jumps_rest 0 /* and no slow motion. */
#endif
#if defined(NSFU_GEARS) && !defined(NSFU_DRAG_COURSE)
// With manual gears it shifts up where the car would, and down a little later.
static int line_lever(void) {
    static int pressed;
    int kmh=mag(drive_kmh(&driver)), gear=bound(driver.gear,1,NSFU_GEARS), key=0;
    if(gear<NSFU_GEARS && kmh>=drive_shift_kmh[gear-1]) key=32;
    else if(gear>1 && 8*kmh<7*drive_shift_kmh[gear-2]) key=16;
    return pressed=pressed?0:key; // Each press moves the lever once.
}
#endif
static int line_choice(void) {
    int keys=1, slide=driver.drifting;
#ifdef NSFU_DRIFT
    static int banking;
    if(attack) banking=event.chain && (banking || event.chain>=LINE_BANK);
    else banking=0;
    slide=slide && !banking;
#endif
#ifdef NSFU_DRAG_COURSE
    (void)slide; (void)line_slide; (void)line_race; (void)line_speed;
    if(JOB->phase==1 || JOB->phase==2) keys=line_drag();
#else
    if(JOB->phase==2) {
        int over=driver.speed-line_speed(&driver)-LINE_MARGIN*64;
        keys=slide?line_slide(over):line_race(over);
#ifdef NSFU_GEARS
        if(has_lever) keys|=line_lever();
#endif
    }
#endif
    return keys;
}
static int line_keys(int pressed) {
    static int choice;
    if(!jumps_rest) choice=line_choice(); // The keys count for two pictures in slow motion.
    int keys=choice;
    // Somebody else has to find the way through the menu, and to choose a camera in a pause.
    if(pressed&12) keys=(keys&~15)|(pressed&1); /* Whoever steers by hand has the pedals too. */
    keys=JOB->phase && JOB->phase!=3?keys|(pressed&~1):pressed;
    if((unsigned)JOB->frame<LINE_FRAMES) LINE_LOG[JOB->frame]=keys;
    return keys;
}
