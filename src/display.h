/* SPDX-License-Identifier: Apache-2.0 */
#pragma once
#define ICE 0x6deaff
#define LEMON 0xf4ff70
#define WHITE 0xf4f4ff
#define PINK 0xff668e
#define INK 0x0b1027
// Compact dashboard lettering, five rows of three pixels.
static const unsigned short glyphs[]={
    075557,026227,071747,071717,055711,074717,074757,071111,075757,075717,
    025755,065656,074447,065556,074647,074644,074557,055755,072227,011157,
    055655,044447,057755,057775,075557,075744,075573,075665,074717,072222,
    055557,055552,055775,055255,055722,071247,000700,011244,002020,000002
};
static void word(int x,int y,const char *p,int k,unsigned color) {
    for(;*p;p++,x+=k*4) {
        int c=*p;
        int idx=c>='0'&&c<='9'?c-'0':c>='A'&&c<='Z'?c-'A'+10:
            c=='-'?36:c=='/'?37:c==':'?38:c=='.'?39:-1;
        if(idx<0) continue;
        unsigned g=glyphs[idx];
        for(int j=4;j>=0;j--,g>>=3)
            for(int i=0;i<3;i++) if(g&(4>>i)) rect(x+i*k,y+j*k,k,k,color);
    }
}
static void num(int x,int y,int n,int digits,int k,unsigned color) {
    char s[10];
    s[digits]=0;
    while(digits) { s[--digits]='0'+n%10; n/=10; }
    word(x,y,s,k,color);
}
#ifdef NSFU_CITY
#include "body.h"
#else
static void clock_text(int x,int y,int t,int scale,unsigned color) {
    int seconds=t/60;
    num(x,y,seconds/60,2,scale,color);
    word(x+scale*8,y,":",scale,color);
    num(x+scale*12,y,seconds%60,2,scale,color);
    word(x+scale*20,y,".",scale,color);
    num(x+scale*24,y,((t%60)*5)/3,2,scale,color);
}
static void draw_car(void) {
    int yaw=bound(JOB->steer>>8,-17,17);
    int center=160-yaw;
    int base=JOB->horizon;
    // Project the imported, depth-ordered car surfaces (centimetres).
    int points[3];
    glow(center-34,base+94,68,29,0x020518);
    if(JOB->skid) {
        int size=JOB->skid+2;
        for(int j=-1;j<2;j+=2) {
            int x=center+26*j;
            glow(x-size,base+112,size*2,10+size,0x8186a0);
            rect(x,base+119,3,32,0x131527);
        }
    }
    if(JOB->flame) {
        GP0=0xe1000020;
        for(int j=-1;j<2;j+=2) {
            int x=center+20*j;
            glow(x-4,base+115,9,4+JOB->flame*2,0x2462ff);
            tri(xy(x-3,base+113),xy(x+3,base+113),xy(x,base+116+JOB->flame*3+(JOB->frame&3)),ICE);
        }
        GP0=0xe1000000;
    }
    for(int i=0;i<CAR_FACES;i++) {
        const struct Face *f=car_faces+i;
        for(int v=0;v<3;v++) {
            const short *a=&f->xyz[3*v];
            int x=a[0]+((a[2]*yaw)>>6);
            int z=810+a[2]-((a[0]*yaw)>>6);
            int r=inverse[bound(z,350,1800)];
            points[v]=rawxy(center*RES+((x*r*(200*RES))>>16),base*RES+(((355-a[1])*r*(200*RES))>>16));
        }
        unsigned c=f->color;
        unsigned rgb=((c&31)<<19)|((c&992)<<6)|((c&31744)>>7);
        if(JOB->style && (c&31)<(c>>10) && (c&31)>1)
        {
            rgb=((rgb&255)<<16)|(rgb&65280)|(rgb>>16);
#ifdef NSFU_RECORDS
            if(JOB->style==2) rgb=(rgb&0xff00ff)|((rgb&0xff)<<8);
            if(JOB->style==3) rgb=((rgb&255)<<8)|(rgb>>16);
#endif
        }
        tri(points[0],points[1],points[2],rgb);
    }
    if(JOB->backup) {
        rect(center-yaw-10,base+101,4,2,WHITE);
        rect(center-yaw+6,base+101,4,2,WHITE);
    }
    int light=JOB->lights;
    GP0=0xe1000020;
    for(int j=-1;j<2;j+=2) {
        int x=center+18*j-yaw;
        glow(x-8,base+98,17,6,0x640708+light*0x150403);
        glow(x-5,base+123,10,5+light*3,0x200105+light*0x0c0101);
        if(light>=3) rect(x-5,base+101,10,2,0xff9361);
    }
    GP0=0xe1000000;
}
#endif
#ifdef NSFU_INSTRUMENTS
#include "instruments.h"
#else
static void hud(void) {
    int speed=mag(JOB->speed);
    rect(7,7,80,24,INK);
    rect(7,7,3,24,ICE);
    word(15,11,"POS",1,ICE);
    num(15,19,JOB->place,1,2,WHITE);
    word(24,19,"/2",2,WHITE);
    word(48,11,"SPLITS",1,ICE);
    num(48,19,JOB->checkpoint,1,2,LEMON);
    word(57,19,"/2",2,WHITE);
    rect(236,7,77,24,INK);
    rect(310,7,3,24,PINK);
    word(242,11,"TIME",1,PINK);
    clock_text(242,19,JOB->elapsed,2,WHITE);
    rect(94,8,133,3,0x222c47);
    rect(94,8,JOB->progress,3,ICE);
    rect(93+JOB->progress,7,3,5,WHITE);
    rect(118,14,79,9,INK);
    word(128,16,"LAP",1,WHITE);
    num(144,16,bound(JOB->lap+1,1,JOB->laps),1,1,LEMON);
    word(149,16,"/",1,WHITE);
    num(154,16,JOB->laps,1,1,WHITE);
    word(164,16,COURSE_NAME,1,ICE);
#ifdef NSFU_MIRROR
    if(JOB->pro) word(182,16,"PRO",1,PINK);
#endif
    rect(7,202,78,31,INK);
    word(12,207,CAR_NAME,2,WHITE);
    word(12,222,"N2O",1,ICE);
    rect(29,222,48,5,0x25304b);
    rect(29,222,JOB->boost*8/5,5,JOB->boosting?WHITE:ICE);
    rect(232,196,81,37,INK);
    num(238,202,speed,3,4,WHITE);
    word(288,203,"KM/H",1,ICE);
    if(JOB->speed<0) word(291,211,"R",2,PINK);
    else num(291,211,JOB->gear,1,2,LEMON);
    for(int j=0;j<16;j++) rect(239+4*j,225,3,4,j*4<JOB->rpm?(j<13?ICE:PINK):0x292c46);
    for(int j=0;j<JOB->shift;j++) rect(244+9*j,197,6,2,j<5?LEMON:PINK);
    if(JOB->urgency) rect(232,194,10*JOB->urgency,2,0xff9342);
    if(JOB->closing) glow(11,171,6*JOB->closing,3,0xff9127);
    if(JOB->warning) {
        rect(9,175,46,16,INK);
        word(12,178,"TRAFFIC",1,PINK);
        rect(12,186,7*JOB->warning,2,PINK);
    }
    if(JOB->gate) {
#ifdef NSFU_MIRROR
        rect(120,64,80,9,INK);
        word(125,66,"GATE",1,ICE);
        rect(145,66,8*JOB->gate,5,LEMON);
        if(JOB->gate_pulse) rect(121,73,11*JOB->gate_pulse,1,WHITE);
#else
        rect(120,26,80,9,INK);
        word(125,28,"GATE",1,ICE);
        rect(145,28,8*JOB->gate,5,LEMON);
        if(JOB->gate_pulse) rect(121,35,11*JOB->gate_pulse,1,WHITE);
#endif
    }
    if(JOB->corner_light) {
        GP0=0xe1000020;
        glow(8,45,61,3,JOB->corner_light*0x451209);
        GP0=0xe1000000;
    }
    if(JOB->turn>1) {
        rect(7,37,64,8,INK);
        word(10,39,"BEND",1,LEMON);
        rect(29,40,2*JOB->turn,3,PINK);
    }
    if(JOB->slip && JOB->speed>0) word(142,217,"DRAFT",2,ICE);
    if(JOB->damage) {
        rect(7,194,78,7,INK);
        word(12,195,"DMG",1,PINK);
        rect(29,196,3*JOB->damage,3,PINK);
    }
    if(JOB->heat) { word(260,184,"BRAKE",1,WHITE); rect(283,184,JOB->heat*3,4,PINK); }
    if(JOB->marker) { word(95,16,"CP",1,ICE); num(106,16,JOB->marker,1,1,WHITE); }
#ifdef NSFU_MIRROR
    if(JOB->danger) { rect(72,37,22,8,JOB->danger>=2?PINK:LEMON); word(75,39,"SLOW",1,INK); }
#else
    if(JOB->danger) { rect(72,37,34,8,JOB->danger>=2?PINK:LEMON); word(77,39,"SLOW",1,INK); }
#endif
    if(JOB->delta) {
        for(int i=0;i<JOB->delta;i++) rect(143+i*5,231,4,2,ICE);
    }
    if(JOB->rescue) {
        glow(0,0,320,240,0x192d5b+JOB->rescue*0x0d1620);
        word(119,68,"RECOVERED",2,WHITE);
    }
#ifdef NSFU_DISC
    if(!JOB->phase || JOB->phase==3) return; // menu.h draws these.
#endif
    if(JOB->phase==1) {
        for(int i=0;i<3;i++) rect(148+i*9,34,6,4,i<JOB->launch?PINK:INK);
        rect(146,41,29,35,INK);
        num(153,46,drive_digit(&driver),1,5,LEMON);
        word(113,80,"W THROTTLE  E RACE MENU",1,WHITE);
    } else if(JOB->phase==3) {
        rect(61,49,198,102,INK);
        rect(61,49,198,3,ICE);
#ifdef NSFU_MIRROR
        word(76,56,"QUICK RACE",2,WHITE);
        word(76,70,"F     RIVAL",2,ICE);
        word(190,70,JOB->next_pro?"PRO":"CLUB",2,LEMON);
#else
        word(76,61,"QUICK RACE",3,WHITE);
#endif
        word(76,84,"A/D   PAINT",2,ICE);
#ifdef NSFU_RECORDS
        num(198,84,JOB->style+1,1,2,LEMON);
        word(208,84,"/",2,WHITE);
        num(218,84,paint_count(RECORDS->beaten),1,2,WHITE);
#endif
        word(76,100,"W/S   LAPS",2,ICE);
        num(198,100,JOB->selection,1,2,LEMON);
        word(76,119,"R   START NEW RACE",2,LEMON);
        word(76,135,"E   RESUME",2,WHITE);
    } else if(JOB->phase==4 || JOB->phase==5) {
        rect(69,45,182,95,INK);
        rect(69,45,182,3,JOB->place==1?LEMON:PINK);
        word(86,59,JOB->place==1?"FIRST PLACE":"SECOND PLACE",3,JOB->place==1?LEMON:PINK);
        word(86,84,"TIME",2,WHITE);
        clock_text(157,84,JOB->elapsed,2,WHITE);
        word(86,100,"BEST LAP",2,ICE);
        if(JOB->best) clock_text(157,100,JOB->best,2,ICE);
        word(86,121,"R  RACE AGAIN",2,LEMON);
    } else if(JOB->wrong || driver.missed || JOB->elapsed<45) {
        rect(119,40,82,17,INK);
        word(125,44,driver.missed?"MISS GATE":JOB->wrong?"WRONG WAY":"    GO",2,LEMON);
    }
#ifdef NSFU_RECORDS
    if(circuit>=0 && JOB->phase>=3 && JOB->phase<=5) {
        rect(61,153,198,25,INK);
        word(70,158,"CIRCUIT WINS",1,WHITE);
        num(125,158,trophies(RECORDS->beaten),1,1,LEMON);
        word(130,158,"/8",1,WHITE);
        for(int j=0;j<8;j++) {
            rect(70+j*10,168,8,4,(RECORDS->beaten&(1u<<j))?LEMON:0x374564);
            if(j==circuit) rect(70+j*10,174,8,1,ICE);
        }
        word(163,158,"BEST LAP",1,ICE);
        if(JOB->best) clock_text(163,166,JOB->best,1,WHITE);
        else word(163,166,"--:--.--",1,WHITE);
        word(207,158,"WINS",1,ICE);
        num(207,166,RECORDS->wins,6,1,WHITE);
    }
#endif
}
#endif
