/* SPDX-License-Identifier: Apache-2.0
 * ARM60 GP0 instruments. Native 640x480 coordinates. Atlas: scripts/instruments.py.
 * The guest owns all placement, readouts, animation, clipping and route geometry.
 */
#pragma once
#if RES != 2
#error The indexed instrument page requires native 640x480 output.
#endif

#ifdef COURSE_FINISH
#define H_BEST "BEST TIME"
#else
#define H_BEST "BEST LAP"
#endif
/* Blue-gray, white and amber modulation. PS1 texture unity is 128. */
enum { H_COOL=0x4e7180, H_WHITE=0x808080, H_GOLD=0x806729, H_HOT=0x802b1f,
       H_TEX=0x009e, H_CLUT=(511u*64u)<<16 };

static inline void h_sprite(int x,int y,int u,int v,int w,int h,unsigned ink) {
    GP0=0x66000000|RGB(ink); GP0=rawxy(x,y);
    GP0=H_CLUT|(unsigned)u|((unsigned)v<<8); GP0=rawxy(w,h);
}

static void h_line(int x,int y,int w,int h,unsigned rgb) {
    GP0=0x60000000|RGB(rgb); GP0=rawxy(x,y); GP0=rawxy(w,h);
}

static void h_char(int x,int y,int c,unsigned ink) {
    int n=c>='0' && c<='9'?c-'0':c>='A' && c<='Z'?c-'A'+10:
        c=='-'?36:c=='/'?37:c==':'?38:c=='.'?39:-1;
    if(n>=0) { h_sprite(x,y,(n%18)*14,208+n/18*16,14,16,ink); return; }
    n=c=='!'?0:c=='#'?1:c=='?'?2:c=='$'?3:c==',' || c=='\''?4:-1;
    int wide=n>0 && n<4;
    if(n>=0) h_sprite(x+2*wide,y+(c==','?3:c=='\''?-5:2),206+10*n,196,10,12,ink);
#ifdef NSFU_HUB
    if(c=='(' || c==')') { /* These are not on the sheet. A letter has twice its ink. */
        unsigned rgb=(ink<<1&0xfefefe)|(ink>>7&0x10101)*255;
        int side=c=='('?1:-1, middle=x+6-2*side;
        h_line(middle,y+4,2,8,rgb);
        h_line(middle+2*side,y+2,2,2,rgb);
        h_line(middle+2*side,y+12,2,2,rgb);
    }
#endif
}
/* How far a character moves the next one. */
static int h_advance(int c) { return c==' ' || c==',' || c=='\''?5:c=='!' || c=='.' || c=='(' || c==')'?6:c=='I'?8:10; }
/* One character of a text, and where the next one goes. A full stop stands close to its word. */
static int h_letter(int x,int y,int c,unsigned ink) {
    h_char(c=='.'?x-4:x,y,c,ink);
    return x+h_advance(c);
}
static void h_text(int x,int y,const char *p,unsigned ink) { while(*p) x=h_letter(x,y,*p++,ink); }

static void h_number(int right,int y,unsigned value,int digits,unsigned ink) {
    while(digits--) {
        right-=10;
        h_char(right-2,y,'0'+value%10,ink);
        value/=10;
    }
}

/* As many digits as the number has, up to four. */
static void h_metres(int right,int y,int metres,unsigned ink) {
    metres=bound(metres,0,9999);
    h_number(right,y,metres,1+(metres>9)+(metres>99)+(metres>999),ink);
}

static void h_clock(int x,int y,int ticks,unsigned ink) {
    unsigned seconds=(unsigned)ticks/60;
    h_number(x+20,y,seconds/60,2,ink);
    h_char(x+16,y,':',ink);
    h_number(x+46,y,seconds%60,2,ink);
    h_char(x+42,y,'.',ink);
    h_number(x+72,y,((unsigned)ticks%60)*5/3,2,ink);
}

/* Darkens the street behind text. */
static void h_shade(int x,int y,int w,int h) {
    glow(x>>1,y>>1,w>>1,h>>1,0x02091a);
    glow(x>>1,y>>1,w>>1,h>>1,0x02091a);
}

static void h_big(int x,int y,int digit,unsigned ink) {
    h_sprite(x,y,56+20*bound(digit,0,9),164,20,23,ink);
}

/* The speed of the engine in hundreds of turns per minute. */
static int h_revs(void) {
#ifdef NSFU_HUB
    /* It is the speed that one hears, so the needle also moves while the car waits for the start. */
    if(recorded && JOB->phase<4) return (heard.turns*41+8192)>>14;
#endif
#ifdef NSFU_REDLINE
    return (JOB->rpm*NSFU_REDLINE+3000)/6000;
#else
    return (JOB->rpm*8+3)/6;
#endif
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
    int n=bound(h_revs(),0,100);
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
    if(gauges_off) return;
    h_sprite(x,y,0,0,148,136,H_WHITE);
    int rows=bound(JOB->boost,0,30)*2;
    if(rows) h_sprite(x+6,y+67-rows,0,196-rows,36,rows,JOB->boosting?H_WHITE:0x208052);
#ifdef NSFU_PACK
    if(!lineup.dry)
#endif
    h_text(x-17,y+71,"N2O",JOB->boosting?H_WHITE:0x397662);
    h_needle(x+82,y+70);
    int speed=bound(mag(JOB->speed),0,999);
    if(option(OPTION_MILES)) {
        speed=in_miles(speed);
        h_line(x+101,y+107,38,13,0x0b1420); // The dial has KM/H painted on it.
        h_text(x+104,y+106,"MPH",H_COOL);
    }
    for(int j=0;j<3;j++) {
        h_sprite(x+122-j*19,y+80,56+20*(speed%10),136,20,28,speed || !j?H_WHITE:0x263136);
        speed/=10;
    }
    if(JOB->speed<0) h_char(x+63,y+104,'R',H_HOT);
#ifdef NSFU_DRAG_COURSE
    else if(!JOB->gear) h_text(x+66,y+103,"N",H_GOLD);
#endif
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

#ifdef NSFU_PACK
// Stable car identities follow the mesh/atlas order. Place comes from the
// simulation, so inserting the player in that slot keeps ties and the final
// classification consistent even on interpolated display frames.
static unsigned h_paint(int id) {
    static const unsigned first[]={0x73abff,0xabf334,0xff852b};
    return id<3?rider_mark(id,first[id]):0x50eaff; /* The last one is the player. */
}
static void h_standings(void) {
    int order[3],dist[3],cars=1+lineup.rivals,slot=bound(JOB->place,1,cars)-1;
    if(cars==1 || option(OPTION_NO_PLACES)) return;
    for(int id=0;id<cars-1;id++) {
        int j=id;
        dist[id]=JOB->field[id].distance;
#ifdef NSFU_DRIFT
        if(elimination && knockout.out[id]) dist[id]=-0x10000000-knockout.out[id];
#endif
        while(j && dist[order[j-1]]<dist[id]) {
            order[j]=order[j-1];
            --j;
        }
        order[j]=id;
    }
    h_shade(16,44,154,17*cars);
    int player=driver.distance;
    for(int i=0;i<cars;i++) {
        int id=i==slot?3:order[i-(i>slot)];
        int y=44+17*i;
        if(id==3) h_line(16,y,154,16,0x0b3653);
        h_line(16,y+1,4,14,h_paint(id));
        h_char(23,y,'1'+i,id==3?H_WHITE:H_COOL);
        h_text(42,y,id==3?CAR_NAME:lineup.name[id],H_WHITE);
#ifdef NSFU_DRIFT
        if(elimination && knockout.out[id]) {
            h_text(131,y,"OUT",H_HOT);
        } else
#endif
        if(id==3) {
            h_text(131,y,"YOU",0x328080);
        } else {
            h_metres(153,y,(mag(dist[id]-player)+128)>>8,H_COOL);
            h_char(153,y,'M',H_COOL);
        }
    }
}
#endif

#ifdef NSFU_PACK
static void h_place(void) {
    h_sprite(20,19,56,188,34,16,H_COOL);
    h_big(56,16,JOB->place,H_WHITE);
    h_char(75,21,'/',H_WHITE);
    h_char(85,21,'1'+lineup.rivals,H_WHITE);
}
#endif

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
#ifndef NSFU_PACK
    const struct RadarPoint *r=h_point(JOB->opponent);
#endif
#ifndef NSFU_PACK
    const struct RadarPoint *t=h_point(JOB->traffic);
#endif
    int x=16+p->x, y=356+p->y, dx=p->dx, dy=p->dy;
    int gx=bound(JOB->marker,1,3);
    int dst=gx==3?LENGTH:drive_fraction(LENGTH,gx==1?COURSE_SPLIT1_Q24:COURSE_SPLIT2_Q24);
    const struct RadarPoint *g=h_point(dst);
    if(JOB->marker) h_line(14+g->x,354+g->y,5,5,0xa0ef5d);
#ifdef NSFU_PACK
    for(int i=3;i<6;i++) {
#ifdef NSFU_DRIFT
        if(solo) break;
#endif
        if(pack_absent(i)) break;
        int d=JOB->scene[i].distance;
        if(mag(physical_gap(d,JOB->distance))<128*256) {
            const struct RadarPoint *spot=h_point(d);
            h_line(15+spot->x,355+spot->y,3,3,0xa4b5ce);
        }
    }
    int last_x[3],last_y[3];
    for(int i=0;i<lineup.rivals;i++) {
#ifdef NSFU_DRIFT
        if(solo) break;
        if(elimination && knockout.out[i]) {
            last_x[i]=last_y[i]=-20;
            continue;
        }
#endif
        int distance=JOB->scene[i].distance;
        const struct RadarPoint *r=h_point(distance);
        int rx=16+r->x,ry=356+r->y;
        // Fan the close pack across the road normal, keeping the player
        // arrow clear. One course-map pixel can cover several car lengths.
        if(mag(rx-x)<9 && mag(ry-y)<9) {
            int side=distance>=JOB->distance?1:-1;
            rx=x+side*(dx+(dx>>1))+(i-1)*dy;
            ry=y+side*(dy+(dy>>1))-(i-1)*dx;
        } else {
            for(int j=0;j<i;j++) {
                if(mag(rx-last_x[j])<5 && mag(ry-last_y[j])<5) {
                    int sign=i==1?-1:1;
                    rx+=sign*r->dy;
                    ry-=sign*r->dx;
                }
            }
        }
        last_x[i]=rx=bound(rx,20,119);
        last_y[i]=ry=bound(ry,360,459);
        h_line(rx-3,ry-3,7,7,0x071429);
        h_line(rx-2,ry-2,5,5,h_paint(i));
        h_line(rx-1,ry-1,2,1,0xffffff);
    }
#else
    if(mag(JOB->traffic-JOB->distance)<128*256) h_line(15+t->x,355+t->y,3,3,0xff684e);
    h_sprite(8+r->x,348+r->y,188,188,16,16,H_GOLD);
    h_line(14+r->x,354+r->y,5,5,0xff8d24);
#endif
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
    if(!option(OPTION_NO_MAP)) {
        h_sprite(16,356,148,0,108,108,H_WHITE);
        h_markers();
    }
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

/* The course's name and how much of it is done. The finish gate, the moon or a
 * lit wall can stand behind them. */
static void h_title(void) {
    if(option(OPTION_NO_LAPS)) return;
    h_shade(236,14,168,32);
    h_sprite(220,18,56,240,200,16,H_WHITE);
    h_line(253,40,133,2,0x2c475f);
    if(JOB->progress) h_line(253,40,JOB->progress,2,0x66cfed);
}
static void h_corner(int x,int w,int flip) {
    int l=flip?255:148, r=flip?148:255;
    GP0=0x2e000000|RGB(H_WHITE);
    GP0=rawxy(x,14);   GP0=H_CLUT|l|(108<<8);
    GP0=rawxy(x+w,14); GP0=(H_TEX<<16)|r|(108<<8);
    GP0=rawxy(x,42);   GP0=l|(135<<8);
    GP0=rawxy(x+w,42); GP0=r|(135<<8);
}

#ifdef NSFU_DRIFT
#include "drift_hud.h"
#ifdef NSFU_DRAG_COURSE
#include "drag_hud.h"
#endif
#endif
#if defined(NSFU_HUB) && !defined(COURSE_FINISH)
/* A free run has no last lap to show behind the number of this one. */
static void h_endless(int x,int y) {
    int lap=1+free_laps, tens=0;
    while(lap>9) { lap-=10; tens=tens<9?tens+1:0; }
    if(tens) h_big(x,y,tens,H_WHITE);
    h_big(x+17*!!tens,y,lap,H_WHITE);
}
#else
#define h_endless(x,y)
#endif
#ifdef NSFU_PACK
/* In place of the standings for a driver who is alone: the last lap and the best one. */
static void h_practice(void) {
    int y=45;
#ifndef COURSE_FINISH
    h_shade(16,44,154,35);
    h_text(23,y,"LAST",H_COOL);
    if(driver.lap_time) h_clock(90,y,driver.lap_time,H_WHITE);
    else h_text(90,y,"--:--.--",H_WHITE);
    y+=17;
#else
    h_shade(16,44,154,18);
#endif
    h_text(23,y,"BEST",H_COOL);
    if(JOB->best) h_clock(90,y,JOB->best,H_WHITE);
    else h_text(90,y,"--:--.--",H_WHITE);
}
/* The rivals of a quick race with more than the least skill. Those of the career have a skill of their own each. */
static void h_skill(void) {
    if(!lineup.rivals) return;
    if(JOB->pro) h_text(436,19,"PRO",H_GOLD);
#ifdef NSFU_HUB
    else if(lineup.skill[0] && !career_live()) h_text(428,19,"SEMI",H_GOLD);
#endif
}
#endif
static void h_stats(void) {
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG) { h_drag(); return; }
#endif
#ifdef NSFU_DRIFT
#ifdef NSFU_DRIFT_COURSE
    h_track(); return;
#endif
    if(attack) { h_attack(); return; }
#endif
    const int place=!option(OPTION_NO_POSITION), laps=!option(OPTION_NO_LAPS), splits=!option(OPTION_NO_SPLITS);
    if(place || laps) h_corner(14,place && laps?168:88,0);
    if(place) {
#ifdef NSFU_PACK
        if(!lineup.rivals) h_text(26,21,race_free?"FREE":"TRIAL",H_GOLD);
        else h_place();
#else
        h_sprite(20,19,56,188,34,16,H_COOL);
        h_big(56,16,JOB->place,H_WHITE);
        h_text(75,21,"/2",H_WHITE);
#endif
    }
    if(laps) {
        const int x=place?100:20; // Without the place, this moves over to where it was.
#ifdef COURSE_FINISH
        // A flag and the metres to it.
        for(int i=0;i<12;i++) h_line(x+6+4*(i&3),22+4*(i>>2),4,4,(i^(i>>2))&1?0x14222e:0xe8fdff);
        h_metres(x+67,21,(LENGTH-JOB->distance+255)>>8,H_WHITE);
        h_char(x+68,21,'M',H_COOL);
#else
        h_sprite(x,19,92,188,34,16,H_COOL);
        if(race_free) h_endless(x+36,16);
        else {
            h_big(x+36,16,bound(JOB->lap+1,1,JOB->laps),H_WHITE);
            h_char(x+53,21,'/',H_WHITE);
            h_char(x+63,21,'0'+JOB->laps,H_WHITE);
        }
#endif
    }
    if(place || laps) h_line(21,41,place && laps?149:69,1,0x739eb8);

    // A race against the clock always has it. The gates move up to its place if it is away.
#ifdef NSFU_PACK
    const int clock=laps || lineup.limit;
#else
    const int clock=laps;
#endif
    const int gates=clock?44:16;
    if(clock || splits) {
        // The moon or a lit wall can stand right behind the clock.
        h_shade(478,16,146,gates-16+(!splits?0:JOB->marker?42:18));
        h_corner(477,148,1);
    }
    if(clock) {
#ifdef NSFU_PACK
        if(lineup.limit) {
            int left=bound(lineup.limit-JOB->elapsed,0,lineup.limit);
            h_text(485,19,"LEFT",H_COOL);
            h_clock(541,19,left,left<=600?H_HOT:H_WHITE);
        } else if(race_free) {
            h_sprite(482,19,128,188,44,16,H_COOL);
            h_clock(541,19,JOB->elapsed-driver.lap_start,H_WHITE);
        } else
#endif
        {
            h_sprite(482,19,128,188,44,16,H_COOL);
            h_clock(541,19,JOB->elapsed,H_WHITE);
        }
        h_line(485,41,132,1,0x739eb8);
    }
    if(splits) {
        h_text(507,gates,"SPLITS",H_COOL);
        h_char(580,gates,'0'+JOB->checkpoint,H_WHITE);
        h_text(590,gates,"/2",H_WHITE);
    }

#ifdef NSFU_PACK
    if(race_free && laps) h_practice();
    h_standings();
    if(place) h_skill();
#else
    h_text(21,44,CAR_NAME,H_WHITE);
#ifdef NSFU_MIRROR
    if(JOB->pro) h_text(122,44,"PRO",H_GOLD);
#endif
#endif
    h_title();
    if(laps) h_line(252+JOB->progress,38,3,6,0xf2fcff);
    if(splits) {
        if(JOB->marker) {
            h_text(506,gates+21,"GATE",H_COOL);
            h_char(551,gates+21,'0'+JOB->marker,H_WHITE);
        }
        if(JOB->gate) h_line(573,gates+28,7*JOB->gate,3,0xffc947);
        if(JOB->gate_pulse) h_line(573,gates+32,6*JOB->gate_pulse,2,0xfcfcff);
    }
#ifdef NSFU_PACK
    const int bend_y=115;
#else
    const int bend_y=65;
#endif
    if(JOB->turn>1) {
        h_text(21,bend_y,"BEND",H_GOLD);
        h_line(72,bend_y+7,3*JOB->turn,3,0xff9748);
    }
    if(JOB->corner_light) glow(10,(bend_y+15)>>1,37,2,JOB->corner_light*0x451809);
    if(JOB->danger) h_text(128,bend_y,"SLOW",JOB->danger>=2?H_HOT:H_GOLD);
    if(gauges_off) return;
    // Below the car, or to its right for the close camera.
    const int close=JOB->view==VIEW_CLOSE, x=close?398:288, y=close?443:435;
#ifdef NSFU_PACK
    if(JOB->drift>=16 && JOB->phase==2) {
        int strength=bound(JOB->drift,16,256);
        h_text(x+7,y,"DRIFT",strength>=192?H_HOT:H_GOLD);
        h_line(x,y+(close?14:18),64,3,0x212b40);
        h_line(x,y+(close?14:18),strength>>2,3,strength>=192?0xff603c:0xffca45);
        return;
    }
#endif
    if(JOB->slip && JOB->speed>0) h_text(x,y,"DRAFT",H_COOL);
    if(JOB->delta) h_line(x+6,y+(close?14:19),JOB->delta*7,2,0x7cefff);
}

/* The 32X mirror is disabled until the start signal has cleared. */
#ifdef NSFU_HUB
static void career_draw_title(int y);
#endif
static void h_start(void) {
#ifdef NSFU_PACK
    const int dy=-53;
#else
    const int dy=0;
#endif
    int u=56+20*bound(drive_digit(&driver),0,3);
    GP0=0x2e000000|RGB(0x80a8bf);
    GP0=rawxy(296,131+dy); GP0=H_CLUT|u|(164<<8);
    GP0=rawxy(344,131+dy); GP0=(H_TEX<<16)|(u+19)|(164<<8);
    GP0=rawxy(296,186+dy); GP0=u|(186<<8);
    GP0=rawxy(344,186+dy); GP0=(u+19)|(186<<8);
    for(int i=0;i<3;i++)
        h_sprite(292+20*i,185+dy,188,188,16,16,i<JOB->launch?H_HOT:0x292d32);
#ifdef NSFU_HUB
    if(career_live() && JOB->countdown>108) { career_draw_title(210+dy); return; }
    if(race_free) {
        h_shade(160,152,320,46);
        h_text(283,157,"FREE RUN",H_GOLD);
        if(mode==CIRCUIT) h_text(210,177,"DRIVE AS LONG AS YOU LIKE",H_WHITE);
        else h_text(260,177,"LEARN THE WAY",H_WHITE);
        return;
    }
#endif
#ifdef NSFU_DRIFT
    if(mode!=CIRCUIT) h_shade(160,152,320,mode==DRAG?66:76);
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG && keys_changed) {
        h_text(239,177,"SHIFT IN THE GREEN",H_WHITE); // The player knows the keys.
        return;
    }
    if(mode==DRAG) {
        h_text(225,157,"W THROTTLE    F NITROUS",H_WHITE);
        h_text(207,177,"A/D LANE    SPACE SHIFT UP",H_COOL);
        h_text(225,197,"S AND SPACE SHIFT DOWN",H_WHITE);
        return;
    }
#endif
    if(solo) {
        h_text(264,210+dy,"DRIFT TRACK",H_GOLD);
        h_text(185,230+dy,"SLIDE THROUGH THE CORNERS",H_WHITE);
        if(lineup.rivals==3) h_text(196,250+dy,"BEAT THREE RIVAL SCORES",H_COOL);
        return;
    }
    if(elimination) {
        h_text(256,210+dy,"LAP KNOCKOUT",H_GOLD);
        h_text(186,230+dy,"LAST CAR OUT AFTER EACH LAP",H_WHITE);
        h_text(237,250+dy,"SURVIVE THREE LAPS",H_COOL);
        return;
    }
    if(attack) {
        h_text(256,210+dy,"DRIFT ATTACK",H_GOLD);
        h_text(173,230+dy,"BRAKE AND STEER   /   LINK SLIDES",H_WHITE);
        h_text(190,250+dy,"STRAIGHTEN TO BANK POINTS",H_COOL);
        return;
    }
    if(mode==SPRINT) {
        h_text(lineup.limit?275:290,210+dy,lineup.limit?"TIME TRIAL":"SPRINT",H_GOLD);
        h_text(lineup.limit?258:203,230+dy,lineup.limit?"BEAT THE CLOCK":"FIRST TO THE FINISH LINE",H_WHITE);
        return;
    }
#endif
    if(keys_changed) { h_text(274,210+dy,"E  RACE MENU",H_WHITE); return; }
    h_text(214,210+dy,"W  THROTTLE     E  RACE MENU",H_WHITE);
}

static void h_menu(void) {
#ifdef NSFU_DRAG_COURSE
    if(mode==DRAG) { h_drag_results(); return; }
#endif
#ifdef NSFU_DRIFT
#ifdef NSFU_DRIFT_COURSE
    if(JOB->phase!=3) { h_track_results(); return; }
#endif
    if(elimination && JOB->phase!=3) { h_ko_results(); return; }
    if(attack || JOB->phase==3) { h_event_menu(); return; }
#endif
#ifdef NSFU_PACK
    // Leave the chase model unobstructed at the bottom of the screen.
    static const char *const title[]={"FIRST PLACE","SECOND PLACE","THIRD PLACE","FOURTH PLACE"};
    int pause=JOB->phase==3;
    glow(89,29,142,87,0x061325);
    glow(89,29,142,87,0x061325);
    h_line(178,58,284,2,pause?0x6bd9ff:0xffcd57);
    h_text(192,65,pause?"QUICK RACE":lineup.rivals?title[bound(JOB->place,1,4)-1]:"FINISHED",H_WHITE);
    h_text(366,65,CAR_NAME,H_COOL);
    h_line(190,86,260,1,0x43617c);
    if(pause) {
        h_text(192,90,"F     RIVALS",H_COOL);
        h_text(392,90,JOB->next_pro?"PRO":"CLUB",H_GOLD);
        h_text(192,110,"A/D   PAINT",H_COOL);
        h_char(392,110,'1'+JOB->style,H_GOLD);
#ifdef NSFU_RECORDS
        h_char(403,110,'/',H_COOL);
        h_char(414,110,'0'+paint_count(RECORDS->beaten),H_WHITE);
#endif
        h_text(192,130,"W/S   LAPS",H_COOL);
        h_char(392,130,'0'+JOB->selection,H_GOLD);
        h_text(192,151,"R  NEW RACE",H_GOLD);
        h_text(357,151,"E  RESUME",H_WHITE);
    } else {
        h_text(192,93,"TIME",H_WHITE);
        h_clock(372,93,JOB->elapsed,H_WHITE);
        h_text(192,116,H_BEST,H_COOL);
        if(JOB->best) h_clock(372,116,JOB->best,H_COOL);
        else h_text(372,116,"--:--.--",H_COOL);
        h_text(192,148,"R  RACE AGAIN",H_GOLD);
    }
#ifdef NSFU_RECORDS
    if((unsigned)circuit<RECORD_CIRCUITS) {
        h_line(190,172,260,1,0x43617c);
        h_text(192,178,"CIRCUIT",H_COOL);
        h_char(267,178,'0'+trophies(RECORDS->beaten),H_GOLD);
        h_text(278,178,"/8",H_WHITE);
        h_text(327,178,"WINS",H_COOL);
        h_number(444,178,RECORDS->wins,6,H_WHITE);
        for(int i=0;i<8;i++) {
            h_line(193+14*i,205,11,5,(RECORDS->beaten&(1u<<i))?0xffce55:0x405e7a);
            if(i==circuit) h_line(193+14*i,213,11,2,0xffffff);
        }
        h_text(312,201,"BEST",H_COOL);
        if(JOB->best) h_clock(365,201,JOB->best,H_WHITE);
        else h_text(365,201,"--:--.--",H_WHITE);
    }
#endif
#else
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
#endif
}

#ifdef NSFU_HUB
static void front_draw(void);
static void front_draw_pause(void);
static int front_deep(void);
#define h_behind front_deep() /* A page of the options lies over the race. */
static void front_draw_exit(void);
static void career_draw_result(void);
static void style_draw_race(void);
static void style_draw_page(void);
static void song_draw(void);
#else
#define h_behind 0
#endif
static void hud(void) {
    GP0=0xe1000000|H_TEX;
#ifdef NSFU_HUB
    if(!JOB->phase) {
        front_draw();
        GP0=0xe1000000;
        return;
    }
#endif
    if(JOB->rescue) {
        glow(0,0,320,240,0x192d5b+JOB->rescue*0x0d1620);
        h_text(275,131,"RECOVERED",H_WHITE);
    }
    if(!display_off && !h_behind) {
        h_stats();
#ifdef NSFU_DRAG_COURSE
        if(mode==DRAG) h_strip();
        else
#endif
        h_map();
        h_dash();
#ifdef NSFU_HUB
        if(!driver.finish) style_draw_race();
        if(hub_live()) song_draw();
#endif
    }
#ifdef NSFU_DISC
    if(!JOB->phase || JOB->phase==3) { GP0=0xe1000000; return; } // menu.h draws these.
#endif
    if(JOB->phase==1) h_start();
#ifdef NSFU_HUB
    else if(JOB->phase==3 && hub_live()) front_draw_pause();
    else if(style_page) style_draw_page();
    else if(career_live() && (JOB->phase==4 || JOB->phase==5)) career_draw_result();
#endif
    else if(JOB->phase>=3 && JOB->phase<=5) {
        h_menu();
#ifdef NSFU_HUB
        if(hub_live()) front_draw_exit();
#endif
    }
    else if(driver.missed) h_text(276,144,"MISS GATE",H_GOLD);
    else if(JOB->wrong) h_text(276,144,"WRONG WAY",H_GOLD);
    else if(JOB->elapsed<45) h_text(310,144,"GO",H_GOLD);
#ifdef NSFU_DRIFT
    else if(elimination && JOB->phase==2) h_ko_alert();
#endif
    GP0=0xe1000000;
}
