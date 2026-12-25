/* SPDX-License-Identifier: Apache-2.0
 * The ARM60 sends the drag tree and the lane radar to the PS1 GPU.
 * Distances are signed, so a car crossing the line never appears at the start.
 */
#pragma once
enum { H_GREEN=0x368055 };

// Use the same protected circular aperture as the circuit map. Outside
// this area the Dreamcast depth-tested cars can cover foreground artwork.
// The four lanes are 16 pixels apart, however the street spreads them.
static int h_drag_x(int lane) { return 46+16*lane; }
static int h_drag_at(int lateral,int distance) {
    int lane=drag_lane(lateral,distance);
    return h_drag_x(lane)+bound(((lateral-drag_center(lane,distance))*18)>>10,-8,8);
}
static int h_drag_y(int at) { return bound(431-(at-(JOB->distance>>8))/3,385,442); }

static void h_strip_road(void) {
    h_sprite(16,356,148,0,108,108,H_WHITE);
    for(int i=0;i<4;i++) {
        int x=h_drag_x(i);
        h_line(x-7,385,14,57,i==drag.lane?0x13476a:0x101f30);
        h_char(x-6,369,'1'+i,i==drag.lane?H_GOLD:H_COOL);
    }
    for(unsigned j=0;j<sizeof(drag_closures)/sizeof(*drag_closures);j++) {
        const short *z=drag_closures[j];
        int top=h_drag_y(z[1]), bottom=h_drag_y(z[0]);
        if(bottom>top) for(int i=0;i<4;i++) if(z[2]>>i&1) {
            int x=h_drag_x(i);
            h_line(x-7,top,14,bottom-top,0xaa3023);
            for(int y=top;y<bottom-2;y+=5) h_slash(x-7,y,13,2,0xffc044);
        }
    }
    for(unsigned j=0;j<sizeof(drag_walls)/sizeof(*drag_walls);j++) {
        const short *z=drag_walls[j];
        int top=h_drag_y(z[1]), bottom=h_drag_y(z[0]);
        if(bottom>top) for(int i=0;i<3;i++) if(z[2]>>i&1)
            h_line(h_drag_x(i)+7,top,2,bottom-top,0xffc044);
    }
    int finish=431-((LENGTH-JOB->distance)>>8)/3;
    if(finish>=385 && finish<442) h_line(39,finish,62,2,0xffffff);
}
/* The lanes in place of the map. Without it, there is still the warning. */
static void h_strip(void) {
    const int map=!option(OPTION_NO_MAP);
    int risk=0;
    if(map) h_strip_road();
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        int dz=(c->distance-JOB->distance)>>8;
        int y=431-dz/3;
        if(c->done || y<387 || y>438) continue;
        int x=h_drag_at(c->lateral,c->distance);
        if(i>=PACK_TRAFFIC && drag_lane(c->lateral,c->distance)==drag.lane && dz>0 &&
           dz*256<2*(driver.speed-c->speed)) risk=1;
        if(!map) continue;
        h_line(x-4,y-5,9,11,0x030912);
        h_line(x-3,y-4,7,9,i<3?h_paint(i):0xe1e3e7);
        h_line(x-2,y-2,5,2,0x192936);
    }
    if(map) {
        int x=h_drag_at(JOB->lateral,JOB->distance);
        tri(rawxy(x,423),rawxy(x-7,438),rawxy(x+7,438),0x091a2a);
        tri(rawxy(x,425),rawxy(x-5,436),rawxy(x+5,436),0x60faff);
    }
    if(JOB->phase==2 && (risk || JOB->warning)) {
        h_slash(16,119,91,19,0x161d2d);
        h_text(29,121,"TRAFFIC",risk?H_HOT:H_GOLD);
    }
}

// The next thing that ends a lane or parts the road, and how far away it is.
static void h_drag_ahead(void) {
    static const char *const label[]={"ROAD SPLITS","LEFT CLOSED","RIGHT CLOSED","LANES CLOSED"};
    int best=235, kind=0, risk=0, here=drag_lane(JOB->lateral,JOB->distance), at=JOB->distance>>8;
    for(unsigned j=0;j<sizeof(drag_walls)/sizeof(*drag_walls);j++) {
        const short *z=drag_walls[j];
        if(z[2] && z[0]>at && z[0]-at<best) best=z[0]-at;
    }
    for(unsigned j=0;j<sizeof(drag_closures)/sizeof(*drag_closures);j++) {
        const short *z=drag_closures[j];
        int gap=z[0]-z[3]-at, mine=(z[2]>>here&1) || (z[2]>>drag.lane&1);
        // The wall that belongs to a closure starts with it.
        if(!z[2] || at>=z[1] || gap>best+8 || (gap>=110 && !mine)) continue;
        best=bound(gap,0,235);
        risk=mine;
        kind=z[2]==1?1:z[2]==8?2:3;
    }
    if(best>=235 || (!kind && best>=110)) return;
    h_slash(215,150,205,21,0x101d2d);
    h_text(226,153,label[kind],risk?H_GOLD:H_COOL);
    if(best) {
        h_number(388,153,best,3,H_WHITE);
        h_char(389,153,'M',H_WHITE);
    }
}

// 200 pixels up to the redline. The ARM60 has no divide, and this comes with the car.
static int h_drag_revs(int rpm) { return bound((rpm*NSFU_RPM_RATIO/3*10)>>16,0,200); }
static void h_drag_rev(int y) {
    static const char *const label[]={"","SHORT","GOOD","PERFECT","OVER REV","DOWN"};
    int gear=driver.gear, pos=h_drag_revs(drag.rpm);
    int grade=gear<NSFU_GEARS?drag_quality(drag.rpm,gear,JOB->pro):0;
    h_slash(202,y,224,32,0x061625);
    h_text(226,y+1,"RPM",H_COOL);
    h_number(303,y+1,drag.rpm,4,H_WHITE);
    unsigned ink=grade<0?H_HOT:grade>50?H_GREEN:H_GOLD;
    if(drag.flash) {
        h_text(320,y+1,label[drag.grade],drag.grade==DR_PERFECT?H_GREEN:
               drag.grade==DR_OVER?H_HOT:H_GOLD);
    } else if(gear==NSFU_GEARS) h_text(326,y+1,"TOP GEAR",H_COOL);
    else if(grade<0) h_text(326,y+1,gear?"OVER REV":"LIFT",H_HOT);
    else if(grade) h_text(326,y+1,gear?"SHIFT":"HOLD",ink);
    else h_text(326,y+1,gear?"BUILD":"LAUNCH",H_COOL);
    h_line(218,y+19,201,8,0x263747);
    if(pos) h_line(218,y+20,pos,6,0x32c5ed);
    if(gear<NSFU_GEARS) {
        int t=drive_target_rpm[gear], span=drag_window(gear,JOB->pro);
        int start=h_drag_revs(t-span*38/40), green=h_drag_revs(t-span*19/40), end=h_drag_revs(t+span/20);
        h_line(218+start,y+19,green-start,8,0xf8bf2e);
        h_line(218+green,y+19,end-green,8,0x45ed75);
        if(end<200) h_line(218+end,y+19,200-end,8,0xfa492b);
    }
    h_line(217+pos,y+17,3,12,0xffffff);
}

static void h_drag(void) {
    const int laps=!option(OPTION_NO_LAPS), gauges=!gauges_off;
    const int top=laps?44:81, below=gauges?120:81;
    if(!option(OPTION_NO_POSITION)) {
        h_corner(14,171,0);
        if(lineup.rivals) h_place();
        else h_text(26,20,"TRIAL",H_COOL);
        h_text(114,20,"DRAG",H_GOLD);
    }
    h_standings();
    h_title();
    if(below>top) h_shade(476,top,146,below-top);
    if(laps) {
        h_corner(467,158,1);
        h_sprite(477,19,128,188,44,16,H_COOL);
        h_clock(540,19,JOB->elapsed,H_WHITE);
        h_text(481,45,"TO GO",H_COOL);
        h_metres(598,45,(LENGTH-JOB->distance+255)>>8,H_WHITE);
        h_char(599,45,'M',H_WHITE);
        h_text(481,63,"PERFECT",H_COOL);
        h_number(583,63,drag.perfect%10,1,H_GREEN);
        h_char(583,63,'/',H_COOL);
        h_number(607,63,drag.shifts%10,1,H_WHITE);
    }
    if(gauges) {
        h_text(481,82,"HEAT",drag.heat>840?H_HOT:H_COOL);
        h_line(533,88,75,5,0x30465c);
        if(drag.heat>=16) h_line(533,88,drag.heat>>4,5,drag.heat>840?0xff431d:0xffb829);
        if(JOB->phase==1) h_drag_rev(221);
    }
    if(JOB->phase==2) {
        h_drag_ahead();
        if(gauges) {
            h_drag_rev(111);
            // The original NES gearbox suggests a ratio while the player
            // retains manual control. Highlight a mismatch after a short shift.
            h_text(483,101,"AUTO GEAR",H_COOL);
            h_number(608,101,w.gear,1,w.gear==driver.gear?H_WHITE:H_GOLD);
        }
        if(drag.heat>840) h_text(242,177,"ENGINE OVERHEAT",H_HOT);
    }
}

static void h_drag_results(void) {
    static const char *const title[]={"FIRST PLACE","SECOND PLACE","THIRD PLACE","FOURTH PLACE"};
    int pause=JOB->phase==3;
    glow(89,29,142,95,0x061325);
    glow(89,29,142,95,0x061325);
    h_line(178,58,284,2,drag.status?0xed4718:0x6bd9ff);
    h_text(191,66,pause?"DRAG":drag.status==DR_BLOWN?"BLOWN ENGINE":
           drag.status==DR_TOTAL?"TOTALLED":lineup.rivals?title[JOB->place-1]:"FINISHED",drag.status?H_HOT:H_WHITE);
    if(JOB->pro || !lineup.skill[0]) h_text(393,66,JOB->pro?"PRO":"CLUB",H_GOLD);
    else h_text(369,66,"SEMI PRO",H_GOLD);
    h_line(190,87,260,1,0x43617c);
    if(pause) {
        h_text(192,93,"F    NEXT RACE",H_COOL);
        h_text(393,93,JOB->next_pro?"PRO":"CLUB",H_GOLD);
        h_text(192,115,"A/D    PAINT",H_COOL);
        h_char(394,115,'1'+JOB->style,H_WHITE);
        h_text(192,140,"SPACE     SHIFT UP",H_WHITE);
        h_text(192,159,"S/SPACE   SHIFT DOWN",H_WHITE);
        h_text(192,178,"A/D LANES    F NITROUS",H_COOL);
        h_text(351,217,"E  RESUME",H_WHITE);
    } else {
        h_text(192,94,"RACE TIME",H_COOL);
        if(drag.status) h_text(376,94,"DNF",H_HOT);
        else h_clock(372,94,driver.ticks,H_WHITE);
        h_text(192,115,new_record?"NEW BEST":"BEST",new_record?H_GOLD:H_COOL);
        if(drag.best) h_clock(372,115,drag.best,H_WHITE);
        else h_text(372,115,"--:--.--",H_WHITE);
        h_text(192,140,"TOP SPEED",H_COOL);
        int miles=option(OPTION_MILES);
        h_number(394,140,miles?in_miles(drag.top):drag.top,3,H_WHITE);
        h_text(403,140,miles?"MPH":"KM/H",H_WHITE);
        h_text(192,161,"PERFECT SHIFTS",H_COOL);
        h_number(410,161,drag.perfect,2,H_GREEN);
        h_char(411,161,'/',H_COOL);
        h_number(444,161,drag.shifts,2,H_WHITE);
        h_text(192,184,"LANE CHANGES",H_COOL);
        h_number(444,184,drag.lanes,2,H_WHITE);
    }
    h_line(190,208,260,1,0x43617c);
    h_text(192,217,"R  RACE AGAIN",H_GOLD);
}
