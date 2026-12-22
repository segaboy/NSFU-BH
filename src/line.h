/* SPDX-License-Identifier: Apache-2.0
 * Test driver for the duel check. scripts/line.py builds it with NSFU_LINE.
 * No package contains it. It presses the same digital buttons as a player,
 * once per displayed frame, and records them for a replay on the real game.
 */
#pragma once
#ifndef LINE_LOG
#define LINE_LOG ((volatile uint16_t *)0x190000)
#endif
#define LINE_FRAMES 8192

// Follow the rivals' apex line, then move beside anything slower ahead.
static int line_target(void) {
    int here=section(driver.distance), next=section(driver.distance+16*256);
    int outer=section(driver.distance+48*256);
    int edge=bound(pack_edge(next),320,pack_edge(here))-160;
    int lane=bound((course[here].bend+course[next].bend)*4-course[outer].bend*3,-760,760);
    lane=bound(lane,-edge,edge);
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
// Where the car will be across the road, LINE_LEAD/64 s ahead, if its tyres
// keep pushing as they do now and the road bends as it does halfway there.
static int line_ahead(void) {
    int v=driver.speed;
    int bend=course[section(driver.distance+((v*LINE_LEAD)>>7))].bend;
    int push=(((v*driver.path)>>8)*286)>>14;
    int need=((((v*v)>>12)*bend>>6)*131)>>10;
    int half=(LINE_LEAD*LINE_LEAD)>>7;
    return driver.lateral+((driver.side_speed*LINE_LEAD)>>6)+(((push-need)*half)>>6);
}
static int line_keys(int pressed) {
    static int turn;
    int keys=1;
    if(JOB->phase==2) {
        int k=section(driver.distance);
        int over=driver.speed-drive_ai_plan(driver.speed,k,1)-LINE_MARGIN*64;
        int error=line_target()-line_ahead();
        int wide=mag(driver.lateral)>pack_edge(k)-300;
        turn=error>(turn>0?80:200)?1:error<(turn<0?-80:-200)?-1:0;
        keys=over>300?2:over<0 && !wide?1:0;
        if(turn) keys|=turn>0?8:4;
        else if(keys==1 && mag(course[section(driver.distance+32*256)].bend)<60) keys|=128;
    }
    keys|=pressed&~1;
    if((unsigned)JOB->frame<LINE_FRAMES) LINE_LOG[JOB->frame]=keys;
    return keys;
}
