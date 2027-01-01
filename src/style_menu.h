/* SPDX-License-Identifier: Apache-2.0
 * Style points for the player: the account in the save page, the news during
 * a race and the page behind its results. Next to them the stars that the
 * car gets for its looks. The rules are in style.h. Part of front.h. */
#pragma once

enum { STYLE_PACE=9, STYLE_FILL=32, STYLE_THERE=1<<20 }; /* Pictures from row to row, for the new points, and beyond all of that. */
static unsigned style_before;            /* The player's points without the ones of this race, */
static int style_gain, style_shines;     /* what the race adds to them, and the stars of the car. */

/* ----------------------------------------------------------- the stars --- */

static void style_colors(uint8_t *level,unsigned look) {
    unsigned paint=look_get(look,LOOK_PAINT), tint=look_get(look,LOOK_TINT), neon=look_get(look,LOOK_NEON);
    level[CAREER_COATS+LOOK_PAINT]=paint?LOOKS->paint[paint-1].level:0;
    level[CAREER_COATS+LOOK_TINT]=tint?LOOKS->tint[tint-1].level:0;
    level[CAREER_COATS+LOOK_NEON]=neon?LOOKS->neon[neon-1].level:0;
}
/* A wide body counts as both bumpers and the skirts, each of the highest level. */
static void style_coats(uint8_t *level,int wide) { if(wide) for(int i=0;i<BLOCK_SKIRTS;i++) level[i]=COAT_PRIZE; }
/* The stars of the car on display in Q8, with what it only tries on. */
static int style_shine(void) {
    uint8_t level[STYLE_LOOKS];
    int listed=coat_here() && coat_listed();
    if(!style_here()) return 0;
    for(int kind=1;kind<COAT_KINDS;kind++) level[kind-1]=listed?SHAPES->shape[SHAPES->first[kind]+front_part(kind)].level:0;
    style_coats(level,listed && front_wide());
    style_colors(level,look_worn);
    return style_stars(STYLE,level);
}
/* The levels of what the player's own car in the career wears, whatever is on display. */
static void career_looks(uint8_t *level) {
    for(int kind=1;kind<COAT_KINDS;kind++) level[kind-1]=(uint8_t)coat_level(&RECORDS->shell,kind);
    style_coats(level,coat_level(&RECORDS->shell,BLOCK_BODY));
    style_colors(level,look_here()?look_check(LOOKS,RECORDS->dress.worn):0);
}
static const CareerStars *career_stars(void) {
    static CareerStars own;
    uint8_t level[STYLE_LOOKS];
    own.asked=0;
    own.stars=0;
    own.next=0;
    if(!style_here()) return &own;
    career_looks(level);
    career_shine(CAREER,STYLE,SAVE,level,&own);
    return &own;
}
/* Five of them, 90 wide. The one that is not complete yet is as bright as the part of it that is there. */
static void style_draw_stars(int x,int y,int stars) {
    static const int8_t at[10][2]={{0,-9},{9,-3},{5,7},{-5,7},{-9,-3},{2,-3},{3,1},{0,3},{-3,1},{-2,-3}};
    static const uint8_t face[3][3]={{1,4,7},{0,2,8},{0,3,6}};
    for(int i=0;i<5;i++,x+=18) {
        int part=bound(stars-(i<<8),0,256);
        unsigned rgb=(unsigned)(0x24+(0xdb*part>>8))<<16|(unsigned)(0x38+(0x93*part>>8))<<8|(unsigned)(0x4f-(0x0a*part>>8));
        for(int k=0;k<3;k++) {
            const uint8_t *f=face[k];
            tri(rawxy(x+9+at[f[0]][0],y+9+at[f[0]][1]),rawxy(x+9+at[f[1]][0],y+9+at[f[1]][1]),
                rawxy(x+9+at[f[2]][0],y+9+at[f[2]][1]),rgb);
        }
    }
}

/* -------------------------------------------------------- the account --- */

/* What the news of one kind brought. All long drifts are one row. */
static int style_row(int item) {
    int points=style.tally[item].total/4096;
    if(item>STYLE_LONG && item<=STYLE_LONGEST) return 0;
    if(item==STYLE_LONG) for(int i=item+1;i<=STYLE_LONGEST;i++) points+=style.tally[i].total/4096;
    return points;
}
/* The pictures until every row and the new points are on the page. */
static int style_time(void) {
    int rows=1;
    for(int i=0;i<STYLE_ITEMS;i++) rows+=style_row(i)!=0;
    return rows*STYLE_PACE+STYLE_FILL;
}
/* The page comes behind the results of a race that brought or cost something. */
static int style_waits(void) { return style.item && style.sum && !style_page; }
/* After the race the keys come through here. What it returns is left for the results. */
static int style_result(int down) {
    if(!style.item) return down;
    if(!style_booked) {
        style_booked=1;
        style_shines=style_shine();
        style_gain=style_award(style.sum,style_shines);
        style_before=EXTRAS->style;
        if(style_gain>(int)(STYLE_RICHEST-style_before)) style_gain=(int)(STYLE_RICHEST-style_before);
        EXTRAS->style=style_before+(unsigned)style_gain;
        if(style_gain) unsaved=1;
    }
    if(style_page) ++style_page;
    if(!(down&(64|512))) return down;
    if(style_waits()) style_page=1;
    else if(style_page && style_page<=style_time()) style_page=STYLE_THERE;
    else return down;
    return down&~(64|512);
}

/* ------------------------------------------------------------- drawing --- */

static const char *style_name(int item) {
    static const char *const name[STYLE_ITEMS]={[STYLE_WALL]="WALL HIT",[STYLE_CHAIN]="CHAINED DRIFT",[STYLE_LONG]="LONG DRIFT",
        [STYLE_SLIDE]="POWERSLIDE",[STYLE_AIR]="HANG TIME",[STYLE_VICTORY]="VICTORY",[STYLE_PURGE]="NITROUS PURGE",[STYLE_TRAFFIC]="HIT TRAFFIC",
        [STYLE_LEAD]="LEAD LAP",[STYLE_SECTION]="CLEAN SECTION",[STYLE_LAP]="CLEAN LAP",[STYLE_RACE]="CLEAN RACE",
        [STYLE_MISS]="NEAR MISS",[STYLE_DRAFT]="DRAFTING",[STYLE_TIME]="TIME BONUS",[STYLE_START]="HEAD START",
        [STYLE_WRECK]="TOTALLED",[STYLE_ENGINE]="BLOWN ENGINE"};
    if(item>STYLE_LONG && item<=STYLE_LONGEST) item=STYLE_LONG;
    return name[item]?name[item]:"STYLE";
}
static int style_points(int right,int y,int points,unsigned ink) {
    int left=front_sum(right,y,(unsigned)mag(points),ink);
    if(points<0) h_char(left-11,y,'-',ink);
    return points<0?left-11:left;
}
/* Below the clock during a race: all points so far, and the latest news. */
static void style_draw_race(void) {
#ifdef NSFU_DRIFT_COURSE
    int y=74;
#else
    int y=mode==DRAG?124:attack?70:90;
#endif
    const StyleNews *n;
    if(!style.item) return;
    style_read(&style);
    if(option(OPTION_NO_STYLE)) return; /* They count all the same. */
    n=style_news(&style);
    h_shade(478,y,146,n?56:20);
    h_text(485,y+2,"STYLE",H_COOL);
    style_points(616,y+2,style.sum,style.sum<0?H_HOT:H_WHITE);
    if(!n) return;
    unsigned ink=n->points<0?H_HOT:H_GOLD;
    const char *name=style_name(n->item);
    h_text(616-front_width(name),y+20,name,ink);
    style_points(616,y+38,n->points,ink);
    if(n->level>1) {
        h_char(485,y+38,'X',H_WHITE);
        h_char(496,y+38,'0'+n->level%10,H_WHITE);
    }
}
/* How many times the points count. */
static int style_times(void) { return style_shines>>8?style_shines>>8:1; }
static void style_draw_page(void) {
    int left=style_page-1, x=114, y=86, rows=0;
    h_line(100,50,440,231,0x071526);
    h_line(100,50,440,3,0x55eafa);
    h_text(114,59,"STYLE POINTS",H_WHITE);
    h_text(526-front_width(HUB_DISC->car[HUB->car].name),59,HUB_DISC->car[HUB->car].name,H_COOL);
    h_line(112,79,416,1,0x43617c);
    for(int i=0;i<STYLE_ITEMS;i++) {
        int points=style_row(i);
        if(!points) continue;
        if(rows==7) { x=328; y=86; }
        if(rows++<14 && left>=0) {
            h_text(x,y,style_name(i),H_COOL);
            style_points(x+198,y,points,points<0?H_HOT:H_WHITE);
        }
        y+=17;
        left-=STYLE_PACE;
    }
    h_line(112,207,416,1,0x43617c);
    if(left>=0) {
        h_text(114,212,"TOTAL",H_COOL);
        style_points(312,212,style.sum,style.sum<0?H_HOT:H_WHITE);
        style_draw_stars(326,209,style_shines);
        h_char(424,212,'X',H_COOL);
        h_char(435,212,'0'+style_times(),H_WHITE);
        style_points(526,212,style_gain,H_GOLD);
    }
    left=bound(left-STYLE_PACE,0,STYLE_FILL);
    unsigned now=style_before+(unsigned)((style_gain>>5)*left+((style_gain&31)*left>>5));
    int had=style_prizes(STYLE,style_before), has=style_prizes(STYLE,now), all=(int)STYLE->prizes;
    h_text(114,230,"YOUR POINTS",H_COOL);
    front_sum(312,230,now,H_GOLD);
    if(has>had) {
        /* One after the other. */
        static int turn, rest;
        if(++rest>=45) { rest=0; ++turn; }
        if(turn>=has-had) turn=0;
        h_text(328,230,"UNLOCKED",H_GOLD);
        h_text(328,247,STYLE->prize[had+turn].name,H_WHITE);
    } else if(has<all) {
        h_text(328,230,"NEXT AT",H_COOL);
        front_sum(526,230,STYLE->prize[has].points,H_WHITE);
        h_text(328,247,STYLE->prize[has].name,H_COOL);
    } else if(all) h_text(328,230,"EVERYTHING UNLOCKED",H_GOLD);
    if(all) {
        unsigned low=has?STYLE->prize[has-1].points:0;
        h_line(114,251,198,5,0x24384f);
        h_line(114,251,has<all?bound(198*style_ratio((int)(now-low),(int)(STYLE->prize[has].points-low))>>8,2,198):198,5,0xffcb45);
    }
    h_text(114,264,"SPACE",H_GOLD);
    h_text(174,264,career_live()?"CONTINUE":"MAIN MENU",H_WHITE);
    if(!career_live() || (RUN->state==RUN_LOST && career_event()->kind!=KIND_SAFETY)) {
        h_text(328,264,"R",H_GOLD);
        h_text(346,264,career_live()?"TRY AGAIN":"RACE AGAIN",H_WHITE);
    }
}
