/* SPDX-License-Identifier: Apache-2.0
 * The ARM60 sends the drag tree, lane radar and barriers to the PS1 GPU.
 * Distances are signed, so a car crossing the line never appears at the start.
 */
#pragma once
enum { H_GREEN=0x368055 };

// Use the same protected circular aperture as the circuit map. Outside
// this area the Dreamcast depth-tested cars can cover foreground artwork.
static int h_drag_x(int lane) { return 46+16*lane; }

static void h_strip(void) {
    h_sprite(16,356,148,0,108,108,H_WHITE);
    for(int i=0;i<4;i++) {
        int x=h_drag_x(i);
        h_line(x-7,385,14,57,i==drag.lane?0x13476a:0x101f30);
        h_char(x-6,369,'1'+i,i==drag.lane?H_GOLD:H_COOL);
    }
    int m=JOB->distance>>8;
    for(int j=0;j<2;j++) {
        const int *z=drag_closures[j];
        int top=bound(431-((z[1]-m)/3),385,442);
        int bottom=bound(431-((z[0]-m)/3),385,442);
        if(bottom>top) for(int i=0;i<4;i++) if(z[2]&(1<<i)) {
            int x=h_drag_x(i);
            h_line(x-7,top,14,bottom-top,0xaa3023);
            for(int y=top;y<bottom-2;y+=5) h_slash(x-7,y,13,2,0xffc044);
        }
    }
    int finish=431-(((LENGTH>>8)-m)/3);
    if(finish>=385 && finish<442) h_line(39,finish,62,2,0xffffff);
    int risk=0;
    for(int i=0;i<PACK_PLAYER;i++) {
        PackCar *c=pack_cars+i;
        int dz=(c->distance-JOB->distance)>>8;
        int y=431-dz/3;
        if(c->done || y<387 || y>438) continue;
        int x=70+((c->lateral*18)>>10);
        if(i>=PACK_TRAFFIC && drag_lane(c->lateral)==drag.lane && dz>0 &&
           dz*256<2*(driver.speed-c->speed)) risk=1;
        h_line(x-4,y-5,9,11,0x030912);
        h_line(x-3,y-4,7,9,i<3?h_paint[i]:0xe1e3e7);
        h_line(x-2,y-2,5,2,0x192936);
    }
    int x=70+((JOB->lateral*18)>>10);
    tri(rawxy(x,423),rawxy(x-7,438),rawxy(x+7,438),0x091a2a);
    tri(rawxy(x,425),rawxy(x-5,436),rawxy(x+5,436),0x60faff);
    if(JOB->phase==2 && (risk || JOB->warning)) {
        h_slash(16,119,91,19,0x161d2d);
        h_text(29,121,"TRAFFIC",risk?H_HOT:H_GOLD);
    }
}

// Project across the same flat road plane and chase camera as the strip.
// Posts repeat beyond the first row so turning into a closed lane is visible.
static void h_drag_road(void) {
    int cy=JOB->camera_y,cx=JOB->camera_x;
    int base=670+((JOB->camera_z*100)>>10);
    int x=(JOB->lateral*100)>>8;
    int ahead=LENGTH-JOB->distance;
    if(ahead>0 && ahead<145*256) {
        int z=base+((ahead*100)>>8);
        int scale=(inverse[bound(z>>3,1,2047)]*400)>>11;
        int step=bound((90*scale)>>8,2,64), y=cy-((255*scale)>>8);
        int left=cx-((x*scale)>>8)-8*step;
        h_line(left,y,16*step,step*2,0x131d26);
        for(int i=0;i<16;i++) h_line(left+i*step,y+(i&1)*step,step,step,0xe8fdff);
    }
    for(int j=0;j<2;j++) {
        const int *zone=drag_closures[j];
        int gap=zone[0]-(JOB->distance>>8);
        if(gap>235 || JOB->distance>=zone[1]*256) continue;
        int lane=(zone[2]&1)?0:3;
        int risk=drag_lane(JOB->lateral)==lane || drag.lane==lane;
        if(risk || gap<110) {
            h_slash(215,150,205,21,0x101d2d);
            h_text(226,153,lane?"RIGHT CLOSED":"LEFT CLOSED",risk?H_GOLD:H_COOL);
            if(gap>0) {
                h_number(388,153,gap,3,H_WHITE);
                h_char(389,153,'M',H_WHITE);
            }
        }
        if(gap>128) continue;
        for(int at=zone[1]-1;at>=zone[0]-7;at-=8) {
            int dz=(at<zone[0]?zone[0]:at)*256-JOB->distance;
            if(dz<0 || dz>126*256) continue;
            int z=base+((dz*100)>>8);
            int scale=(inverse[bound(z>>3,1,2047)]*400)>>11;
            int sx=cx+((((drag_center(lane)*100>>8)-x)*scale)>>8);
            int ground=cy+((260*scale)>>8), w=bound((160*scale)>>8,5,128);
            int h=bound((50*scale)>>8,2,40),y=ground-2*h;
            if(sx+w<0 || sx-w>=640) continue;
            h_line(sx-(w>>1),y,h>>1,2*h,0xa4b0ae);
            h_line(sx+(w>>1),y,h>>1,2*h,0xa4b0ae);
            h_line(sx-w,y,2*w,h,0x1c2024);
            for(int k=0;k<4;k++) h_slash(sx-w+((k*w)>>1),y,w>>2,h,0xffad19);
            h_line(sx-w,y,2*w,1,0xfff2ac);
            if((JOB->frame&8)==0) h_line(sx-(h>>1),y-h,h,h,0xff3e0e);
        }
    }
}

static void h_drag_rev(int y) {
    static const char *const label[]={"","SHORT","GOOD","PERFECT","OVER REV","DOWN"};
    int gear=driver.gear, pos=bound(drag.rpm*200/DRAG_REDLINE,0,200);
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
        int t=drag_target[gear], span=drag_window(gear,JOB->pro);
        int start=(t-span*38/40)*200/DRAG_REDLINE;
        int green=(t-span*19/40)*200/DRAG_REDLINE;
        int end=bound((t+span/20)*200/DRAG_REDLINE,0,200);
        h_line(218+start,y+19,green-start,8,0xf8bf2e);
        h_line(218+green,y+19,end-green,8,0x45ed75);
        if(end<200) h_line(218+end,y+19,200-end,8,0xfa492b);
    }
    h_line(217+pos,y+17,3,12,0xffffff);
}

static void h_drag(void) {
    h_corner(14,171,0);
    h_sprite(20,19,56,188,34,16,H_COOL);
    h_big(56,16,JOB->place,H_WHITE);
    h_text(76,21,"/4",H_WHITE);
    h_text(114,20,"DRAG",H_GOLD);
    h_standings();
    h_sprite(220,18,56,240,200,16,H_WHITE);
    h_line(253,40,133,2,0x2c475f);
    if(JOB->progress) h_line(253,40,JOB->progress,2,0x66cfed);
    h_corner(467,158,1);
    h_sprite(477,19,128,188,44,16,H_COOL);
    h_clock(540,19,JOB->elapsed,H_WHITE);
    glow(238,22,73,38,0x02091a);
    glow(238,22,73,38,0x02091a);
    h_text(481,45,"TO GO",H_COOL);
    h_number(598,45,bound((LENGTH-JOB->distance+255)>>8,0,9999),4,H_WHITE);
    h_char(599,45,'M',H_WHITE);
    h_text(481,63,"PERFECT",H_COOL);
    h_number(583,63,drag.perfect%10,1,H_GREEN);
    h_char(583,63,'/',H_COOL);
    h_number(607,63,drag.shifts%10,1,H_WHITE);
    h_text(481,82,"HEAT",drag.heat>840?H_HOT:H_COOL);
    h_line(533,88,75,5,0x30465c);
    if(drag.heat>=16) h_line(533,88,drag.heat>>4,5,drag.heat>840?0xff431d:0xffb829);
    if(JOB->phase==1) h_drag_rev(221);
    if(JOB->phase==2) {
        h_drag_road();
        h_drag_rev(111);
        // The original NES gearbox suggests a ratio while the player
        // retains manual control. Highlight a mismatch after a short shift.
        h_text(483,101,"AUTO GEAR",H_COOL);
        h_number(608,101,w.gear,1,w.gear==driver.gear?H_WHITE:H_GOLD);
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
           drag.status==DR_TOTAL?"TOTALLED":title[JOB->place-1],drag.status?H_HOT:H_WHITE);
    h_text(393,66,JOB->pro?"PRO":"CLUB",H_GOLD);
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
        h_number(394,140,drag.top,3,H_WHITE);
        h_text(403,140,"KM/H",H_WHITE);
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
