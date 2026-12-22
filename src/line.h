/* SPDX-License-Identifier: Apache-2.0
 * Test driver for the duel check. scripts/line.py builds it with NSFU_LINE.
 * No package contains it. It presses the same digital buttons as a player,
 * once per displayed frame, and records them for a replay on the real game.
 */
#pragma once
#define LINE_LOG ((volatile uint16_t *)0x190000)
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
static int line_keys(int pressed) {
    int keys=1;
    if(JOB->phase==2) {
        int k=section(driver.distance);
        // A brake with steering starts a slide. Brake in a straight line.
        int fast=driver.speed-drive_ai_plan(driver.speed,k,1)>LINE_MARGIN*256;
        int error=line_target()-driver.lateral-((driver.side_speed*LINE_LEAD)>>6);
        if(fast) keys=2;
        else {
            if(error>70) keys|=8;
            if(error<-70) keys|=4;
            if(mag(course[section(driver.distance+32*256)].bend)<60) keys|=128;
        }
    }
    keys|=pressed&~1;
    if((unsigned)JOB->frame<LINE_FRAMES) LINE_LOG[JOB->frame]=keys;
    return keys;
}
