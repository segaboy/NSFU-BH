/* SPDX-License-Identifier: Apache-2.0
 * The pages of the career in the menu: the open events, a briefing, the
 * first car, the shop and the result of a race. prize_menu.h has the one
 * with the prizes. Part of front.h. */
#pragma once
enum { EVENT_LEVEL, EVENT_START, EVENT_ROWS };
enum { BEGIN_CAR, BEGIN_GO, BEGIN_ROWS };
_Static_assert(CAREER_LAYERS==SKIN_LAYERS && CAREER_STICKERS==STICKER_WORDS,"the car on loan wears something else");

static uint8_t career_list[CAREER_OPEN]; /* The events on the map. */
static int career_count;
static int career_answer;                /* What the shop said last. */
static unsigned prize_event;             /* The event that owes the player one of its prizes, on their page. */
static const char *const career_levels[]={"EASY","MEDIUM","HARD"};

/* ------------------------------------------------------------- moving ---- */

/* The player's own car and parts, and nothing that the shop only shows. */
static void career_car(void) {
    unsigned car=career_ride(CAREER,SAVE);
    if(car) HUB->car=car-1;
    HUB->tune=HUB_OWN;
    career_mix=career_worn();
    career_sure=0;
    career_answer=CAREER_FINE;
}
static void career_page(int page,int row) {
    career_car();
    career_count=career_open(CAREER,SAVE,career_stars(),career_list);
    papers_due=page==PAGE_CAREER;
    front_page=page;
    front_row=row;
    unsaved=1;
}
static void career_shop(int row) { career_page(PAGE_SHOP,row); }
static void coat_trade(void), prize_take(void), front_draw_prizes(void);
static int prize_count(void), prize_list(int x,int y,int right,uint32_t all,unsigned ink);
static void ranks_open(void), issues_open(void), front_draw_ranks(void), front_draw_issues(void);
static int paper_beaten;                 /* The race that is over has broken the record of its track. See papers_menu.h. */
/* The next car that the player may have, to either side. The first one has to be paid for in cash. */
static unsigned career_showroom(unsigned car,int step) {
    do car=(unsigned)front_wrap((int)car+step,(int)HUB_DISC->cars);
    while(!(SAVE->car?career_free(CAREER,SAVE,CAREER->car_by[car]):career_first(CAREER,SAVE,car)));
    return car;
}
/* What the player's car wears from now on. Nothing of it is paid for. */
static void career_dress(const CareerLoan *l) {
    coat_strip(&RECORDS->shell);
    for(int i=0;i<2;i++) RECORDS->shell.worn[i]=l?l->coat[i]:0;
    RECORDS->shell.levels=l?l->levels:0;
    for(int i=0;i<SKIN_LAYERS;i++) EXTRAS->own[i]=l?l->layer[i]:0;
    for(int i=0;i<STICKER_WORDS;i++) EXTRAS->own_sticker[i]=l?l->sticker[i]:0;
    RECORDS->dress.worn=l?l->look:0;
    EXTRAS->own_accent=l?l->accent:0;
    for(int i=0;i<CAREER_LOOKS;i++) RECORDS->dress.owned[i]=0;
}
/* Where the career goes on. That is the first event in the car on loan, then the choice of a car, and behind that the map.
 * Whoever has won a prize picks it first. */
static void career_open_page(void) {
    if(SAVE->car) {
        prize_event=career_owes(CAREER,SAVE,&EXTRAS->prizes);
        career_page(prize_event?PAGE_PRIZE:PAGE_CAREER,0);
    } else if(career_won(SAVE,0)) {
        career_dress(0);
        career_page(PAGE_BEGIN,BEGIN_CAR);
        if(!career_first(CAREER,SAVE,HUB->car)) HUB->car=career_showroom(HUB->car,1);
    } else {
        career_dress(&CAREER->loan);
        RUN->event=RUN->stage=0;
        career_page(PAGE_EVENT,EVENT_START);
    }
}
/* From a race back to the menu. */
static void career_home(void) {
    front_open(PAGE_CAREER,0);
    career_open_page();
}
/* The same when the event is over. */
static void career_ends(void) {
    int won=RUN->state==RUN_WON;
    career_home();
    movies_scene(RUN->event,won?SCENE_WON:SCENE_LOST);
}
static void career_new(int level) {
    career_begin(SAVE,level);
    EXTRAS->seen=EXTRAS->prizes.taken=EXTRAS->prizes.gained=EXTRAS->issues=EXTRAS->fresh=0;
    career_open_page();
}
static void career_enter(void) {
    front_keep();
    RUN->live=1;
    /* The first career of all begins with medium. Later ones keep what the player raced with last. */
    if(SAVE->car || career_won(SAVE,0)) career_open_page();
    else career_new(SAVE->races?(int)SAVE->level:1);
}
/* Back to the quick races with their own car. */
static void career_leave(void) {
    RUN->live=0;
    HUB->car=RECORDS->menu_car-1;
    HUB->tune=RECORDS->menu_tune;
    front_page=PAGE_MAIN;
    front_row=0;
}
/* Load the stage of the event and go. After a race this opens the menu first. */
static void career_launch(void) {
    const CareerEvent *e=career_event();
    HUB->event=e->event;
    career_car();
    if(JOB->phase) front_open(PAGE_EVENT,EVENT_START);
    unsaved=1;
    front_pick=e->course[RUN->stage];
    front_launch=LAUNCH_FITTING;
}
/* The row to start over with. Above it are the shop and, if the disc has them, the rankings and the magazines. */
static int career_last(void) { return career_count+1+2*papers_here(); }
static void career_update(int down) {
    int step=front_change(down), space=down&512;
    if(front_page>PAGE_PRIZE) {
        papers_update(down);
    } else if(front_page==PAGE_PRIZE) {
        int count=prize_count();
        if(space) prize_take();
        else if(step && count) front_row=front_wrap(front_row+step,count);
    } else if(front_page==PAGE_BEGIN) {
        if(space && front_row==BEGIN_GO) {
            if(career_trade(CAREER,SAVE,HUB->car)==CAREER_FINE) career_page(PAGE_CAREER,0);
        } else if(front_row==BEGIN_CAR && (step || space)) HUB->car=career_showroom(HUB->car,step?step:1);
    } else if(front_page==PAGE_CAREER) {
        if(!space) return;
        if(front_row<career_count) {
            RUN->event=career_list[front_row];
            RUN->stage=0;
            front_page=PAGE_EVENT;
            front_row=EVENT_START;
        } else if(front_row==career_count) {
            career_shop(SHOP_PARTS);
            movies_first(FIRST_SHOP);
        } else if(front_row<career_last()) {
            if(front_row==career_count+1) ranks_open();
            else issues_open();
        } else if(!career_sure) career_sure=1;
        else career_new((int)SAVE->level);
    } else if(front_page==PAGE_EVENT) {
        if(space && front_row==EVENT_START) {
            if(career_lock(CAREER,SAVE,career_stars(),career_list,career_count,RUN->event)!=CAREER_FINE) return;
            career_start(RUN,RUN->event);
            career_launch();
            movies_scene(RUN->event,SCENE_BEFORE);
            if(HUB->event==DRAG) movies_first(FIRST_DRAG);
            if(HUB->event==DRIFT_COURSE) movies_first(FIRST_DRIFT);
        } else if(front_row==EVENT_LEVEL && (step || space)) SAVE->level=(unsigned)front_wrap((int)SAVE->level+(step?step:1),3);
    } else if(front_page==PAGE_SHOP) {
        int part=front_row-SHOP_PARTS;
        if(front_row>=SHOP_COAT) {
            if(space && front_row==SHOP_LOOKS) look_open();
            if(space && front_row==SHOP_COAT && coat_here()) coat_open();
            if(space && front_row==SHOP_VINYLS) livery_open();
            if(space && front_row==SHOP_DECALS) decal_open();
            return;
        }
        if(step) career_answer=CAREER_FINE;
        if(front_row==SHOP_CAR) {
            if(step) HUB->car=career_showroom(HUB->car,step);
            /* What the new car gets depends on the list of its parts. */
            if(space && HUB->car+1!=SAVE->car && (!coat_here() || HUB->shapes_car==HUB->car)) {
                career_answer=career_trade(CAREER,SAVE,HUB->car);
                if(career_answer==CAREER_FINE) coat_trade();
            }
        } else {
            int level=(int)part_level(career_mix,part);
            if(step) career_mix=part_set(career_worn(),part,(unsigned)front_wrap(level+step,4));
            if(space) career_answer=career_buy(CAREER,SAVE,part,level);
        }
        if(space) unsaved=1;
    }
}
static int career_refused(void) { return career_answer!=CAREER_FINE; }
/* The rows of a page, and what happens to a preview when the player leaves its row. */
static int career_rows(void) {
    return front_page==PAGE_RANKS?1:front_page==PAGE_ISSUES || front_page==PAGE_COVER?ISSUES:
           front_page==PAGE_PRIZE?prize_count()+!prize_count():front_page==PAGE_BEGIN?BEGIN_ROWS:front_page==PAGE_CAREER?1+career_last():front_page==PAGE_EVENT?EVENT_ROWS:
           decal_here()?SHOP_DECALS+1:livery_here()?SHOP_VINYLS+1:SHOP_LOOKS+look_here();
}
static void career_moved(void) {
    if(front_page!=PAGE_BEGIN) career_car();
}
static void career_back(void) {
    if(front_page==PAGE_CAREER || front_page==PAGE_PRIZE || !SAVE->car) { career_leave(); return; }
    int row=0;
    if(front_page==PAGE_SHOP) row=career_count;
    else if(front_page==PAGE_RANKS) row=career_count+1;
    else if(front_page==PAGE_ISSUES) row=career_count+2;
    else while(row<career_count-1 && career_list[row]!=RUN->event) ++row;
    career_page(PAGE_CAREER,row);
}
/* The results of a race are on the screen. */
static void career_result(int down) {
    career_settle();
    JOB->phase=3+driver.finish;
    front_save();
    if(down&(64|512)) {
        if(RUN->state==RUN_NEXT) {
            ++RUN->stage;
            RUN->state=RUN_RACING;
            career_launch();
        } else career_ends();
    } else if((down&256) && RUN->state==RUN_LOST && career_event()->kind!=KIND_SAFETY) {
        career_start(RUN,RUN->event);
        career_launch();
    }
}
/* The player gives the event up in a pause. */
static void career_paused(void) {
    RUN->state=RUN_LOST;
    career_ends();
}

/* ------------------------------------------------------------- drawing --- */

static void career_money(int right,int y,unsigned value,unsigned ink) {
    h_char(front_sum(right,y,value,ink)-12,y,'$',ink);
}
static const char *career_kind(const CareerEvent *e) {
    static const char *const names[]={"CIRCUIT","DRIFT ATTACK","KNOCKOUT","DRIFT","DRAG","SPRINT"};
    return e->kind==KIND_TOURNAMENT?"TOURNAMENT":e->limit[0]?"TIME TRIAL":names[e->event];
}
static unsigned career_pays(const CareerEvent *e) {
    return career_purse(CAREER,career_list,career_count,(unsigned)(e-CAREER->event),(int)SAVE->level);
}
/* Two or three lines at the top right. */
static void career_cash(void) {
    h_shade(392,30,224,style_here()?64:44);
    h_text(404,34,"CASH",H_COOL);
    career_money(606,34,SAVE->cash,H_GOLD);
    h_text(404,54,"EVENTS WON",H_COOL);
    h_number(606,54,SAVE->wins,SAVE->wins>99?3:SAVE->wins>9?2:1,H_WHITE);
    if(!style_here()) return;
    h_text(404,74,"STYLE POINTS",H_COOL);
    front_sum(606,74,EXTRAS->style,H_WHITE);
}
static void career_draw_begin(void) {
    front_line(BEGIN_CAR,"FIRST CAR",HUB_DISC->car[HUB->car].name,0);
    front_line(BEGIN_GO,"BUY AND BEGIN",0,0);
    h_text(46,front_top+72,"YOUR CASH",H_COOL);
    career_money(280,front_top+72,SAVE->cash,H_WHITE);
    h_text(46,front_top+92,"THIS CAR",H_COOL);
    career_money(280,front_top+92,CAREER->worth[HUB->car],H_GOLD);
    h_text(46,front_top+116,"PARTS CAN WAIT UNTIL YOU WIN",H_COOL);
    front_draw_facts();
}
static void career_draw_events(void) {
    int y=112, last=career_last();
    h_shade(24,104,592,16+20*(last+(career_count?1:2)));
    for(int i=0;i<=last;i++,y+=20) {
        int on=i==front_row;
        unsigned ink=on?H_WHITE:H_COOL;
        if(on) h_slash(28,y-2,584,20,0x123f58);
        if(i<career_count) {
            const CareerEvent *e=CAREER->event+career_list[i];
            h_text(46,y,e->title,ink);
            h_text(440,y,career_kind(e),e->kind==KIND_TOURNAMENT?H_GOLD:ink);
            career_money(606,y,career_pays(e),on?H_GOLD:H_COOL);
        } else if(i==last) h_text(46,y,career_sure?"START A NEW CAREER   PRESS SPACE AGAIN":"START OVER",career_sure?H_HOT:ink);
        else {
            h_text(46,y,i==career_count?"PARTS AND CARS":i==career_count+1?"RANKINGS":"MAGAZINES",ink);
            if(i==career_count+2 && EXTRAS->fresh) h_text(440,y,"NEW",H_GOLD);
        }
    }
    if(!career_count) h_text(46,y,"YOU HAVE WON EVERY EVENT",H_GOLD);
    career_cash();
}
/* Behind the last line comes a zero. A percent sign stands for the time limit. */
static int career_text(int x,int y,const char *p,int limit) {
    int left=x;
    for(;*p;++p) {
        if(*p=='\n') { x=left; y+=18; continue; }
        if(*p=='%') {
            h_char(x,y,'0'+limit/3600,H_WHITE);
            h_char(x+10,y,':',H_WHITE);
            h_number(x+40,y,(unsigned)limit%3600/60,2,H_WHITE);
            x+=40;
            continue;
        }
        x=h_letter(x,y,*p,H_WHITE);
    }
    return y+18;
}
static void career_draw_event(void) {
    static const char *const needs[]={"","YOUR CAR NEEDS 1 STAR","YOUR CAR NEEDS 2 STARS","YOUR CAR NEEDS 3 STARS",
        "YOUR CAR NEEDS 4 STARS","YOUR CAR NEEDS 5 STARS"};
    const CareerEvent *e=career_event();
    const HubCourse *c=HUB_DISC->course+e->course[RUN->stage];
    int lock=career_lock(CAREER,SAVE,career_stars(),career_list,career_count,RUN->event), level=(int)SAVE->level, y=250;
    h_shade(24,84,592,118);
    h_text(46,88,e->title,H_GOLD);
    if(career_told==1+RUN->event/4)
        career_text(46,110,(const char *)HUB_TEXT+CAREER_TEXT*(RUN->event&3),(int)e->limit[level]);
    h_shade(20,206,300,206);
    front_line(EVENT_LEVEL,"DIFFICULTY",career_levels[level],0);
    front_line(EVENT_START,lock==CAREER_FINE?"START":"NOT YET",0,0);
    career_money(280,front_top+30,career_pays(e),H_GOLD);
    y=front_top+60;
    if(lock!=CAREER_FINE) h_text(46,y,lock==CAREER_STARS_FIRST?needs[bound(STYLE->asked[RUN->event],0,5)]:
                                 lock==CAREER_PARTS_FIRST?"BUY THE NEW PARTS FIRST":"RACE FOR MONEY FIRST",H_HOT);
    else if(e->limit[0]) {
        h_text(46,y,"TIME LIMIT",H_COOL);
        h_clock(208,y,(int)e->limit[level],H_WHITE);
    }
    y+=22;
    for(int i=0;i<e->stages;i++,y+=18) {
        const HubCourse *stage=HUB_DISC->course+e->course[i];
        int laps=e->laps[i];
        h_text(46,y,stage->title,H_WHITE);
        if(stage->event==SPRINT || stage->event==DRAG) h_text(222,y,"ONE WAY",H_COOL);
        else {
            h_char(222,y,'0'+laps,H_COOL);
            h_text(237,y,laps==1?"LAP":"LAPS",H_COOL);
        }
    }
    y+=4;
    if(career_prizes(e)) {
        const uint32_t all=career_prizes(e);
        h_text(46,y,all>>PRIZE_VINYLS?"WIN WHAT NOBODY SELLS":all&(all-1)?"WIN ONE OF THESE UNIQUE PARTS":"WIN A UNIQUE PART",H_COOL);
        y=prize_list(46,y+18,312,all,H_GOLD);
    }
    for(int i=0,x=46;i<e->rivals;i++) {
        h_text(x,y,e->name[i],H_COOL);
        x+=front_width(e->name[i])+14;
    }
    if(!SAVE->car) { /* The car on loan stands above this, in place of the map. */
        h_shade(392,400,224,44);
        h_text(404,404,"ON LOAN TO YOU",H_COOL);
        h_text(404,424,HUB_DISC->car[HUB->car].name,H_WHITE);
        return;
    }
    h_shade(392,206,224,206);
    front_map(c,416,212);
    h_text(404,392,"LENGTH",H_COOL);
    h_metres(576,392,(int)c->metres,H_WHITE);
    h_text(581,392,"M",H_COOL);
}
static void career_draw_shop(void) {
    static const char *const state[]={"IN YOUR CAR","YOURS","LOCKED"};
    int part=front_row-SHOP_PARTS, level=part<0 || part>=PARTS?0:(int)part_level(career_mix,part), kind;
    unsigned price;
    front_line(SHOP_CAR,"CAR",HUB_DISC->car[HUB->car].name,0);
    for(int i=0;i<PARTS;i++) front_line(SHOP_PARTS+i,front_parts[i],front_tuned(career_mix,i),0);
    front_line(SHOP_COAT,"BODY AND RIMS",coat_here()?0:"NOT ON THIS DISC",1);
    if(look_here()) front_line(SHOP_LOOKS,"PAINT AND LIGHTS",0,0);
    if(livery_here()) front_line(SHOP_VINYLS,"VINYLS",0,0);
    if(decal_here()) front_line(SHOP_DECALS,"DECALS",0,0);
    front_draw_facts();
    if(part<0) {
        kind=HUB->car+1==SAVE->car?0:3;
        price=career_trade_cost(CAREER,SAVE,HUB->car);
    } else if(part>=PARTS) {
        kind=price=0;
    } else {
        kind=part_level(SAVE->fitted,part)==(unsigned)level?0:career_bought(SAVE,part,level)?1:
             career_part_free(CAREER,SAVE,part,level)?3:2;
        price=level?CAREER->price[part][level-1]:0;
    }
    h_shade(316,196,300,46);
    h_text(328,200,"CASH",H_COOL);
    career_money(606,200,SAVE->cash,H_WHITE);
    if(kind==3) {
        h_text(328,220,price>SAVE->cash?"TOO EXPENSIVE":part<0?"SPACE TRADES":"SPACE BUYS",price>SAVE->cash?H_HOT:H_GOLD);
        career_money(606,220,price,price>SAVE->cash?H_HOT:H_GOLD);
    } else {
        h_text(328,220,part>=PARTS?"SPACE OPENS":state[kind],kind==2?H_HOT:H_WHITE);
        h_text(456,220,kind==1?"SPACE FITS IT":kind==2?"WIN MORE EVENTS":"",H_COOL);
    }
}
/* The first second of the countdown. What to do comes after it. */
static void career_draw_title(int y) {
    const CareerEvent *e=career_event();
    const char *kind=career_kind(e);
    h_shade(110,y-5,420,46);
    h_text(317-front_width(e->title)/2,y,e->title,H_GOLD);
    if(e->stages==1) { h_text(317-front_width(kind)/2,y+20,kind,H_WHITE); return; }
    h_text(265,y+20,"STAGE",H_COOL);
    h_char(320,y+20,'1'+(int)RUN->stage,H_WHITE);
    h_text(335,y+20,"OF",H_COOL);
    h_char(360,y+20,'0'+e->stages,H_WHITE);
}
static const char *career_lost(void) {
#ifdef NSFU_DRAG_COURSE
    if(drag.status) return drag.status==DR_BLOWN?"BLOWN ENGINE":"TOTALLED";
#endif
    return elimination?"KNOCKED OUT":lineup.limit?"TIME IS UP":"NOT WON";
}
static void career_draw_result(void) {
    static const char *const looks[]={"PAINTS","TINTS","NEON"};
    static const char *const coats[]={"FRONTS","REARS","SKIRTS","HOODS","SCOOPS","SPOILERS","HEADLIGHTS","TAILLIGHTS","RIMS",
        "EXHAUSTS"};
    const CareerEvent *e=career_event();
    int cup=e->kind==KIND_TOURNAMENT, won=RUN->state==RUN_WON, next=RUN->state==RUN_NEXT, y=104;
    if(RUN->state==RUN_RACING) return; /* The race ended within this frame. The next one settles what it pays. */
    h_line(178,52,320,234,0x071526);
    h_line(178,52,320,3,won?0xffcb45:next?0x55eafa:0xff5437);
    h_text(192,62,won?"YOU WIN":next?"NEXT STAGE":career_lost(),won?H_GOLD:next?H_WHITE:H_HOT);
    if(cup) {
        h_text(392,62,"STAGE",H_COOL);
        h_char(451,62,'1'+(int)RUN->stage,H_WHITE);
        h_char(461,62,'/',H_COOL);
        h_char(471,62,'0'+e->stages,H_WHITE);
    }
    h_text(192,80,e->title,H_COOL);
    h_line(190,99,296,1,0x43617c);
    for(unsigned place=1;place<=4;place++) for(int i=0;i<4;i++) {
        if((i<3 && i>=e->rivals) || RUN->place[i]!=place) continue;
        unsigned ink=i==3?H_WHITE:H_COOL;
        if(i==3) h_line(186,y,304,17,0x124563);
        h_char(192,y,'0'+(int)place,ink);
        h_text(212,y,i==3?player_name:lineup.name[i],ink);
#ifdef NSFU_DRIFT_COURSE
        h_number(cup?416:482,y,(unsigned)(i==3?slide.score:points[i]),6,ink);
#else
        if(i==3) h_clock(cup?340:410,y,JOB->elapsed,ink);
#endif
        if(cup) h_number(482,y,RUN->points[i],RUN->points[i]>9?2:1,H_GOLD);
        y+=17;
    }
    y=178;
    if(won) {
        h_text(192,y,"PURSE",H_COOL);
        career_money(482,y,RUN->paid,H_GOLD);
        int x=192;
        y+=20;
        if(papers_here() && PAPERS->issue[RUN->event]<ISSUE_PARTS) {
            h_text(x,y,"A MAGAZINE",H_GOLD);
            x=342;
        }
        for(int i=0;i<CAREER_REWARDS && e->reward[i]<CAREER_PRIZE && y<258;i++) {
            int what=e->reward[i], part=what/3, coat=what-96;
            const char *name=what>=CAREER_ZONES?what==CAREER_ZONES?"SIDE DECALS":"HOOD DECALS":coat>=0?coats[coat/3]:
                             what<3*PARTS?front_parts[part]:what<64?looks[(what-32)/3]:HUB_DISC->car[what-64].name;
            h_text(x,y,name,H_WHITE);
            if(what<64 || (coat>=0 && what<CAREER_ZONES))
                h_char(x+front_width(name)+4,y,'1'+(coat>=0?coat%3:what<3*PARTS?what-3*part:(what-32)%3),H_GOLD);
            if(x>192) { x=192; y+=17; } else x=342;
        }
    } else if(!next) h_text(192,y,"ONLY A WIN PAYS",H_COOL);
    if(paper_beaten) h_text(won?266:367,178,"TRACK RECORD",H_GOLD);
    h_line(190,258,296,1,0x43617c);
    h_text(192,265,"SPACE",H_GOLD);
    h_text(252,265,next?"NEXT STAGE":won && career_prizes(e)?"PICK YOUR PRIZE":"CONTINUE",H_WHITE);
    if(RUN->state==RUN_LOST && e->kind!=KIND_SAFETY) {
        h_text(368,265,"R",H_GOLD);
        h_text(384,265,"TRY AGAIN",H_WHITE);
    }
}
static void career_draw(void) {
    if(front_page==PAGE_RANKS) front_draw_ranks();
    else if(front_page==PAGE_ISSUES) front_draw_issues();
    else if(front_page==PAGE_PRIZE) front_draw_prizes();
    else if(front_page==PAGE_BEGIN) career_draw_begin();
    else if(front_page==PAGE_CAREER) career_draw_events();
    else if(front_page==PAGE_EVENT) career_draw_event();
    else career_draw_shop();
}
