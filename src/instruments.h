/* SPDX-License-Identifier: Apache-2.0
 * ARM60 GP0 instruments. Native 640x480 coordinates. Atlas: scripts/instruments.py.
 * The guest owns all placement, readouts, animation, clipping and route geometry.
 */
#pragma once
#if RES != 2
#error The indexed instrument page requires native 640x480 output.
#endif

/* Blue-gray, white and amber modulation. PS1 texture unity is 128. */
enum { H_COOL=0x4e7180, H_WHITE=0x808080, H_GOLD=0x806729, H_HOT=0x802b1f,
       H_TEX=0x009e, H_CLUT=(511u*64u)<<16 };

static inline void h_sprite(int x,int y,int u,int v,int w,int h,unsigned ink) {
    GP0=0x66000000|RGB(ink); GP0=rawxy(x,y);
    GP0=H_CLUT|(unsigned)u|((unsigned)v<<8); GP0=rawxy(w,h);
}

static void h_char(int x,int y,int c,unsigned ink) {
    int n=c>='0' && c<='9'?c-'0':c>='A' && c<='Z'?c-'A'+10:
        c=='-'?36:c=='/'?37:c==':'?38:c=='.'?39:-1;
    if(n>=0) h_sprite(x,y,(n%18)*14,208+n/18*16,14,16,ink);
}

static void h_text(int x,int y,const char *p,unsigned ink) {
    for(;*p;++p) {
        h_char(x,y,*p,ink);
        x+=*p==' '?5:*p=='I'?8:10;
    }
}

static void h_number(int right,int y,unsigned value,int digits,unsigned ink) {
    while(digits--) {
        right-=10;
        h_char(right-2,y,'0'+value%10,ink);
        value/=10;
    }
}

static void h_clock(int x,int y,int ticks,unsigned ink) {
    unsigned seconds=(unsigned)ticks/60;
    h_number(x+20,y,seconds/60,2,ink);
    h_char(x+16,y,':',ink);
    h_number(x+46,y,seconds%60,2,ink);
    h_char(x+42,y,'.',ink);
    h_number(x+72,y,((unsigned)ticks%60)*5/3,2,ink);
}

static void h_line(int x,int y,int w,int h,unsigned rgb) {
    GP0=0x60000000|RGB(rgb); GP0=rawxy(x,y); GP0=rawxy(w,h);
}

static void h_big(int x,int y,int digit,unsigned ink) {
    h_sprite(x,y,56+20*bound(digit,0,9),164,20,23,ink);
}

/* Every 100 rpm moves the needle through 1.8 degrees. Rotation uses a 63-pixel
 * vector from the fixed hub to the tip. The 16x70 source points downwards. */
static void h_needle(int cx,int cy) {
    static const signed char tip[101][2]={
        {-45,45},{-46,43},{-47,42},{-49,40},{-50,39},{-51,37},{-52,35},{-53,34},{-54,32},{-55,30},
        {-56,29},{-57,27},{-58,25},{-59,23},{-59,21},{-60,19},{-60,18},{-61,16},{-61,14},{-62,12},
        {-62,10},{-63,8},{-63,6},{-63,4},{-63,2},{-63,0},{-63,-2},{-63,-4},{-63,-6},{-63,-8},
        {-62,-10},{-62,-12},{-61,-14},{-61,-16},{-60,-18},{-60,-19},{-59,-21},{-59,-23},{-58,-25},{-57,-27},
        {-56,-29},{-55,-30},{-54,-32},{-53,-34},{-52,-35},{-51,-37},{-50,-39},{-49,-40},{-47,-42},{-46,-43},
        {-45,-45},{-43,-46},{-42,-47},{-40,-49},{-39,-50},{-37,-51},{-35,-52},{-34,-53},{-32,-54},{-30,-55},
        {-29,-56},{-27,-57},{-25,-58},{-23,-59},{-21,-59},{-19,-60},{-18,-60},{-16,-61},{-14,-61},{-12,-62},
        {-10,-62},{-8,-63},{-6,-63},{-4,-63},{-2,-63},{0,-63},{2,-63},{4,-63},{6,-63},{8,-63},
        {10,-62},{12,-62},{14,-61},{16,-61},{18,-60},{19,-60},{21,-59},{23,-59},{25,-58},{27,-57},
        {29,-56},{30,-55},{32,-54},{34,-53},{35,-52},{37,-51},{39,-50},{40,-49},{42,-47},{43,-46},
        {45,-45},
    };
#ifdef NSFU_REDLINE
    int n=bound((JOB->rpm*NSFU_REDLINE+3000)/6000,0,100);
#else
    int n=bound((JOB->rpm*8+3)/6,0,100);
#endif
    int x=tip[n][0], y=tip[n][1], wx=(y+4)>>3, wy=(4-x)>>3;
    int tx=cx-wx, ty=cy-wy, bx=tx-((x+4)>>3), by=ty-((y+4)>>3);
    GP0=0x2e000000|RGB(0xff573a);
    GP0=rawxy(bx,by);           GP0=H_CLUT|40|(136<<8);
    GP0=rawxy(bx+2*wx,by+2*wy); GP0=(H_TEX<<16)|55|(136<<8);
    GP0=rawxy(tx+x,ty+y);       GP0=40|(205<<8);
    GP0=rawxy(tx+x+2*wx,ty+y+2*wy); GP0=55|(205<<8);
}

static void h_dash(void) {
    const int x=476, y=336;
    h_sprite(x,y,0,0,148,136,H_WHITE);
    int rows=bound(JOB->boost,0,30)*2;
    if(rows) h_sprite(x+6,y+67-rows,0,196-rows,36,rows,JOB->boosting?H_WHITE:0x208052);
    h_text(x-17,y+71,"N2O",JOB->boosting?H_WHITE:0x397662);
    h_needle(x+82,y+70);
    int speed=bound(mag(JOB->speed),0,999);
    for(int j=0;j<3;j++) {
        h_sprite(x+122-j*19,y+80,56+20*(speed%10),136,20,28,speed || !j?H_WHITE:0x263136);
        speed/=10;
    }
    if(JOB->speed<0) h_char(x+63,y+104,'R',H_HOT);
    else h_big(x+61,y+99,JOB->gear,H_GOLD);
    int lights=bound(JOB->shift,0,7);
    if(lights) h_sprite(x+98,y+69,206,188,7*lights,7,
                        lights>=6?H_HOT:lights>=4?H_GOLD:H_COOL);
    if(JOB->urgency) h_sprite(x+124,y+48,188,188,16,16,0x80131a+JOB->urgency*0x000902);
    if(JOB->heat) {
        h_text(x+87,y-18,"BRAKE",H_WHITE);
        h_line(x+89,y-3,JOB->heat*7,2,0xff563c);
    }
}

#ifdef NSFU_RADAR
#include "radar.h"
_Static_assert(sizeof(radar_nodes)/sizeof(radar_nodes[0])==COURSE_COUNT,"map and route disagree");

static const struct RadarPoint *h_point(int distance) {
    int i=distance>>11;
    while(i<0) i+=COURSE_COUNT;
    while(i>=COURSE_COUNT) i-=COURSE_COUNT;
    return radar_nodes+i;
}

static void h_markers(void) {
    const struct RadarPoint *p=radar_nodes+JOB->segment;
    const struct RadarPoint *r=h_point(JOB->opponent);
    const struct RadarPoint *t=h_point(JOB->traffic);
    int x=16+p->x, y=356+p->y, dx=p->dx, dy=p->dy;
    int gx=bound(JOB->marker,1,3);
    int dst=gx==3?0:drive_fraction(LENGTH,gx==1?COURSE_SPLIT1_Q24:COURSE_SPLIT2_Q24);
    const struct RadarPoint *g=h_point(dst);
    if(JOB->marker) h_line(14+g->x,354+g->y,5,5,0xa0ef5d);
    if(mag(JOB->traffic-JOB->distance)<128*256) h_line(15+t->x,355+t->y,3,3,0xff684e);
    h_sprite(8+r->x,348+r->y,188,188,16,16,H_GOLD);
    h_line(14+r->x,354+r->y,5,5,0xff8d24);
    int ax=x-(dx>>1), ay=y-(dy>>1);
    tri(rawxy(x+dx+(dx>>1),y+dy+(dy>>1)),rawxy(ax-dy,ay+dx),rawxy(ax+dy,ay-dx),0x05142b);
    tri(rawxy(x+dx,y+dy),rawxy(ax-((dy*3)>>2),ay+((dx*3)>>2)),
        rawxy(ax+((dy*3)>>2),ay-((dx*3)>>2)),0x53f5ff);
}
#else
/* Signed curvature is the same imported sequence used by the street renderer.
 * Walk 16 sectors in either direction at 3 pixels per 8m, north = heading.
 * Each 2-sector strip shares join vertices. Keep Q10 tangent and map positions.
 */
static void h_route(int sign,int rival,int traffic) {
    int x=70*1024, y=410*1024, dx=0, dy=1024;
    int i=JOB->segment;
    int a=rawxy(68,410), b=rawxy(72,410);
    int rx=0,ry=0,tx=0,ty=0;
    for(int j=0;j<16;j++) {
        if(sign<0 && --i<0) i=COURSE_COUNT-1;
        int bend=bound(course[i].bend,-220,220)*sign;
        if(sign>0 && ++i==COURSE_COUNT) i=0;
        int c=1024-((bend*bend)>>11);
        int nx=(dx*c+dy*bend+512)>>10, ny=(dy*c-dx*bend+512)>>10;
        dx=nx; dy=ny;
        x+=sign*dx*3; y-=sign*dy*3;
        if((rival>>11)==j) {
            int f=(rival&2047)-2048;
            rx=(x+((sign*dx*3*f)>>11)+512)>>10;
            ry=(y-((sign*dy*3*f)>>11)+512)>>10;
        }
        if((traffic>>11)==j) { tx=(x+512)>>10; ty=(y+512)>>10; }
        if(j&1) {
            unsigned l=rawxy((x-2*dy+512)>>10,(y-2*dx+512)>>10);
            unsigned r=rawxy((x+2*dy+512)>>10,(y+2*dx+512)>>10);
            quad(a,b,l,r,sign>0?0xe4f4ff:0x7995b1);
            a=l; b=r;
        }
    }
    if(tx) h_line(tx-2,ty-2,4,4,0xff684e);
    if(rx) {
        h_sprite(rx-7,ry-8,188,188,16,16,H_GOLD);
        h_line(rx-2,ry-2,5,5,0xff8d24);
    }
}

static void h_markers(void) {
    int gap=JOB->opponent-JOB->distance, traffic=JOB->traffic-JOB->distance;
    if(gap>LENGTH/2) gap-=LENGTH;
    if(gap<-LENGTH/2) gap+=LENGTH;
    h_route(-1,-gap,-traffic);
    h_route(1,gap,traffic);
    int side=bound(JOB->lateral>>9,-3,3);
    tri(rawxy(70+side,400),rawxy(62+side,418),rawxy(78+side,418),0x041223);
    h_sprite(64+side,403,174,188,12,14,0x278080);
}
#endif

static void h_map(void) {
    h_sprite(16,356,148,0,108,108,H_WHITE);
    h_markers();
    if(JOB->damage) {
        h_text(21,335,"DMG",H_HOT);
        h_line(59,342,JOB->damage*4,3,0xff6540);
    }
    if(JOB->warning) {
        h_text(31,308,"TRAFFIC",H_GOLD);
        h_line(32,325,JOB->warning*14,2,0xff8839);
    }
    if(JOB->closing) glow(15,163,JOB->closing*6,2,0xff7429);
}

static void h_corner(int x,int w,int flip) {
    int l=flip?255:148, r=flip?148:255;
    GP0=0x2e000000|RGB(H_WHITE);
    GP0=rawxy(x,14);   GP0=H_CLUT|l|(108<<8);
    GP0=rawxy(x+w,14); GP0=(H_TEX<<16)|r|(108<<8);
    GP0=rawxy(x,42);   GP0=l|(135<<8);
    GP0=rawxy(x+w,42); GP0=r|(135<<8);
}

static void h_stats(void) {
    h_corner(14,168,0);
    h_sprite(20,19,56,188,34,16,H_COOL);
    h_big(56,16,JOB->place,H_WHITE);
    h_text(75,21,"/2",H_WHITE);
    h_sprite(100,19,92,188,34,16,H_COOL);
    h_big(136,16,bound(JOB->lap+1,1,JOB->laps),H_WHITE);
    h_char(153,21,'/',H_WHITE);
    h_char(163,21,'0'+JOB->laps,H_WHITE);
    h_line(21,41,149,1,0x739eb8);

    h_corner(477,148,1);
    h_sprite(482,19,128,188,44,16,H_COOL);
    h_clock(541,19,JOB->elapsed,H_WHITE);
    h_line(485,41,132,1,0x739eb8);
    h_text(507,44,"SPLITS",H_COOL);
    h_char(580,44,'0'+JOB->checkpoint,H_WHITE);
    h_text(590,44,"/2",H_WHITE);

    h_text(21,44,CAR_NAME,H_WHITE);
#ifdef NSFU_MIRROR
    if(JOB->pro) h_text(122,44,"PRO",H_GOLD);
#endif
    h_sprite(220,18,56,240,200,16,H_WHITE);
    h_line(253,40,133,2,0x2c475f);
    if(JOB->progress) h_line(253,40,JOB->progress,2,0x66cfed);
    h_line(252+JOB->progress,38,3,6,0xf2fcff);
    if(JOB->marker) {
        h_text(506,65,"GATE",H_COOL);
        h_char(551,65,'0'+JOB->marker,H_WHITE);
    }
    if(JOB->gate) h_line(573,72,7*JOB->gate,3,0xffc947);
    if(JOB->gate_pulse) h_line(573,76,6*JOB->gate_pulse,2,0xfcfcff);
    if(JOB->turn>1) {
        h_text(21,65,"BEND",H_GOLD);
        h_line(72,72,3*JOB->turn,3,0xff9748);
    }
    if(JOB->corner_light) glow(10,40,37,2,JOB->corner_light*0x451809);
    if(JOB->danger) h_text(128,65,"SLOW",JOB->danger>=2?H_HOT:H_GOLD);
    if(JOB->slip && JOB->speed>0) h_text(288,435,"DRAFT",H_COOL);
    if(JOB->delta) h_line(294,454,JOB->delta*7,2,0x7cefff);
}

/* Countdown stays below the 32X mirror (x192..447, y68..123). */
static void h_start(void) {
    int u=56+20*bound(drive_digit(&driver),0,3);
    GP0=0x2e000000|RGB(0x80a8bf);
    GP0=rawxy(296,131); GP0=H_CLUT|u|(164<<8);
    GP0=rawxy(344,131); GP0=(H_TEX<<16)|(u+19)|(164<<8);
    GP0=rawxy(296,186); GP0=u|(186<<8);
    GP0=rawxy(344,186); GP0=(u+19)|(186<<8);
    for(int i=0;i<3;i++)
        h_sprite(292+20*i,185,188,188,16,16,i<JOB->launch?H_HOT:0x292d32);
    h_text(214,210,"W  THROTTLE     E  RACE MENU",H_WHITE);
}

static void h_menu(void) {
    glow(78,66,164,105,0x061325);
    glow(78,66,164,105,0x061325);
    h_line(156,132,328,2,0x6bd9ff);
    h_text(176,142,JOB->phase==3?"QUICK RACE":JOB->place==1?"FIRST PLACE":"SECOND PLACE",H_WHITE);
    h_text(366,142,CAR_NAME,H_COOL);
    h_line(171,163,297,1,0x43617c);
    if(JOB->phase==3) {
#ifdef NSFU_MIRROR
        h_text(176,172,"F     RIVAL",H_COOL);
        h_text(370,172,JOB->next_pro?"PRO":"CLUB",H_GOLD);
#endif
        h_text(176,194,"A/D   PAINT",H_COOL);
#ifdef NSFU_RECORDS
        h_char(370,194,'1'+JOB->style,H_GOLD);
        h_char(381,194,'/',H_COOL);
        h_char(392,194,'0'+paint_count(RECORDS->beaten),H_WHITE);
#endif
        h_text(176,216,"W/S   LAPS",H_COOL);
        h_char(370,216,'0'+JOB->selection,H_GOLD);
        h_text(176,245,"R  NEW RACE",H_GOLD);
        h_text(370,245,"E  RESUME",H_WHITE);
    } else {
        h_text(176,180,"TIME",H_WHITE);
        h_clock(366,180,JOB->elapsed,H_WHITE);
        h_text(176,205,"BEST LAP",H_COOL);
        if(JOB->best) h_clock(366,205,JOB->best,H_COOL);
        h_text(176,245,"R  RACE AGAIN",H_GOLD);
    }
#ifdef NSFU_RECORDS
    if(circuit>=0) {
        h_line(171,270,297,1,0x43617c);
        h_text(176,279,"CIRCUIT",H_COOL);
        h_char(255,279,'0'+trophies(RECORDS->beaten),H_GOLD);
        h_text(266,279,"/8",H_WHITE);
        h_text(327,279,"WINS",H_COOL);
        h_number(453,279,RECORDS->wins,6,H_WHITE);
        for(int i=0;i<8;i++) {
            h_line(179+14*i,309,11,5,(RECORDS->beaten&(1u<<i))?0xffce55:0x405e7a);
            if(i==circuit) h_line(179+14*i,317,11,2,0xffffff);
        }
        h_text(327,303,"BEST",H_COOL);
        if(JOB->best) h_clock(381,303,JOB->best,H_WHITE);
        else h_text(381,303,"--:--.--",H_WHITE);
    }
#endif
}

static void hud(void) {
    GP0=0xe1000000|H_TEX;
    if(JOB->rescue) {
        glow(0,0,320,240,0x192d5b+JOB->rescue*0x0d1620);
        h_text(275,131,"RECOVERED",H_WHITE);
    }
    h_stats();
    h_map();
    h_dash();
    if(JOB->phase==1) h_start();
    else if(JOB->phase>=3 && JOB->phase<=5) h_menu();
    else if(driver.missed) h_text(276,144,"MISS GATE",H_GOLD);
    else if(JOB->wrong) h_text(276,144,"WRONG WAY",H_GOLD);
    else if(JOB->elapsed<45) h_text(310,144,"GO",H_GOLD);
    GP0=0xe1000000;
}
