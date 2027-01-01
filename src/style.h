/* SPDX-License-Identifier: Apache-2.0
 * Style points: what a race pays for how it was driven, and the stars that a
 * car gets for its looks. Adapted from Michael Malura's re-nfsu,
 * engine/game/style_points.cpp, engine/game/car_reputation.cpp and the queue
 * of messages in engine/hud/hud_model.cpp. See NOTICE. The changes are listed
 * in docs/style.md. Nothing in here touches the board, so tests/style.c runs
 * it on a PC too. scripts/style.py writes the table and checks its limits.
 *
 * Time is in steps of 1/60 s, speed in Q8 m/s, angles in Q8 degrees and
 * places in Q8 metres. Points are Q12 and strengths Q8. */
#pragma once
#include <stdint.h>

enum { STYLE_ITEMS=31, STYLE_PRIZES=120, STYLE_LOOKS=13, STYLE_EVENTS=128, STYLE_NEWS=10, STYLE_CARS=6 };
/* The rows of the table. The others never come up: this port has no zones, no
 * full spins and no shortcuts. */
enum { STYLE_WALL=2, STYLE_CHAIN=3, STYLE_LONG=4, STYLE_LONGEST=10, STYLE_SLIDE=11, STYLE_AIR=12, STYLE_VICTORY=13, STYLE_PURGE=14,
       STYLE_TRAFFIC=15, STYLE_LEAD=16, STYLE_SECTION=17, STYLE_LAP=18, STYLE_RACE=19, STYLE_MISS=22, STYLE_DRAFT=26,
       STYLE_TIME=27, STYLE_START=28, STYLE_WRECK=29, STYLE_ENGINE=30 };
/* The kinds of race, a bit each. */
enum { STYLE_CIRCUIT=1, STYLE_DRAG=2, STYLE_DRIFT=4, STYLE_SPRINT=8 };
#define STYLE_FULL (400000<<12)     /* No item goes beyond, and none pays more at once. */
#define STYLE_RICHEST 99999999u

typedef struct {
    int32_t limit, cap;             /* It counts beyond the limit and stops at the cap. Zero is no cap. */
    int32_t rate;                   /* Q12 points in a step for an item that lasts, Q4 points at once for the others. */
    int32_t least;                  /* An item that lasts counts after so many steps. A long drift needs so many points. */
    int16_t pause, most;            /* It ends after a longer pause, and comes at most so often. Below zero is any number. */
    uint8_t kinds, lasting;
    int8_t top, climb;              /* It climbs so many levels each time, up to the highest. */
} StyleItem;
typedef struct {
    uint32_t magic, prizes;
    StyleItem item[STYLE_ITEMS];
    struct {
        uint32_t points;            /* The player has it from so many on. They rise from row to row. */
        char name[16];
    } prize[STYLE_PRIZES];
    uint16_t star[5];               /* What a car needs for one to five stars. */
    uint16_t worth[STYLE_LOOKS][4]; /* Points for each level: ten parts in the order of shape.h, paint, tint and neon. Prizes have the fourth one. */
    uint8_t asked[STYLE_EVENTS];    /* The stars that an event of the career asks for. */
} StyleTable;
#define STYLE_MAGIC 0x3153544eu     /* NTS1 */
_Static_assert(sizeof(StyleItem)==24 && sizeof(StyleTable)==3396,"layout of the style points");

/* What happened to the player in one step. */
typedef struct {
    int live, purge;                /* The race is on. Before that, the player lets nitrous off. */
    int speed, slip;
    int time, place, racers;
    int gate, lap;                  /* The furthest gate, counted over all laps, and the laps that are done. */
    int hit, car_hit, traffic_hit;  /* How much the hardest hit changed the speed: any, one by a car, one by the traffic. */
    int back;                       /* The car was put back on the road. */
    int valid, gaining, chain;      /* A drift counts, it gains points now, and how many it has. */
    int cars;
    struct { int ahead, across, speed, side; } car[STYLE_CARS]; /* Seen from the player. The speeds are their own. */
    int side;                       /* The player's own speed to the side. */
    int air;                        /* How high the wheels are above the road, in centimetres. Zero on it. */
} StyleStep;

enum { STYLE_VALID, STYLE_RUNNING, STYLE_READY, STYLE_BANKED };
typedef struct {
    int32_t total, current, raw, strength;
    int32_t last, start;
    int16_t count;
    uint8_t state, level;
} StyleTally;
typedef struct { int points; uint8_t item, level, lasting, age; } StyleNews;
typedef struct {
    const StyleItem *item;          /* Zero without a table. Then nothing counts. */
    int kind, now, sum, over;
    unsigned awake;                 /* A bit for each item that is not ready. */
    StyleTally tally[STYLE_ITEMS];
    int gate, lap;
    int section_clean, lap_clean, race_clean;
    int hit;                        /* When the last hit was. */
    int missing, touched;           /* A car that the player just passes closely, and one that was touched. Zero is none. */
    int marks, peak;                /* How many marks the drift has passed, and its widest angle. */
    int count;
    StyleNews news[STYLE_NEWS];
} Style;

static inline int style_size(int n) { return n<0?-n:n; }
/* a/b in Q8, for a from zero to b. The board has no divider. */
static inline int style_ratio(int a,int b) {
    int q=0;
    if(a>=b) return 256;
    for(int i=0;i<8;i++) {
        a<<=1; q<<=1;
        if(a>=b) { a-=b; q|=1; }
    }
    return q;
}

static inline void style_reset(Style *s,const StyleItem *item,int kind) {
    s->item=item;
    s->kind=kind;
    s->now=s->sum=s->over=0;
    s->awake=0;
    for(int i=0;i<STYLE_ITEMS;i++) {
        StyleTally *t=s->tally+i;
        t->total=t->current=t->raw=t->strength=t->last=t->start=0;
        t->count=0;
        t->state=STYLE_READY;
        t->level=1;
    }
    s->gate=s->lap=0;
    s->section_clean=s->lap_clean=s->race_clean=1;
    s->hit=-1000;
    s->missing=s->touched=s->marks=s->peak=s->count=0;
}

/* The player reads one message after the other. News about an item that is
 * still in the line only change it. What costs points comes first. */
static inline void style_note(Style *s,int item) {
    const StyleTally *t=s->tally+item;
    int points=t->current/4096, at=0;
    if(!points) return;
    while(at<s->count && s->news[at].item!=item) ++at;
    if(at==s->count) {
        if(at==STYLE_NEWS) return;
        ++s->count;
        if(points<0) for(;at;at--) s->news[at]=s->news[at-1];
    }
    s->news[at]=(StyleNews){points,(uint8_t)item,t->level,s->item[item].lasting,0};
}
/* The message on display, or zero. What happens at once comes before what lasts. */
static inline const StyleNews *style_news(const Style *s) {
    for(int i=0;i<s->count;i++) if(!s->news[i].lasting) return s->news+i;
    return s->count?s->news:0;
}
/* Once for each picture. A message stays for a second, or for half of one if others wait. */
static inline void style_read(Style *s) {
    const StyleNews *shown=style_news(s);
    if(!shown) return;
    int at=(int)(shown-s->news);
    if(++s->news[at].age<(s->count>1?15:30)) return;
    --s->count;
    for(;at<s->count;at++) s->news[at]=s->news[at+1];
}

/* What an item has after another step, or after another time. */
static inline int style_more(const StyleItem *d,StyleTally *t) {
    int add=d->lasting?(d->rate*t->strength+128)>>8:d->rate*t->strength, sum=t->current+add*t->level;
    if(d->cap>0 && sum>d->cap) sum=d->cap;
    if(d->cap<0 && sum<d->cap) sum=d->cap;
    if(sum>STYLE_FULL) sum=STYLE_FULL;
    if(t->state!=STYLE_VALID) t->raw+=add<sum?add:sum;
    return sum;
}
static inline void style_bank(StyleTally *t) {
    if(style_size(t->current)<=STYLE_FULL-style_size(t->total)) t->total+=t->current;
    else t->total=t->current<0?-STYLE_FULL:STYLE_FULL;
    t->state=STYLE_BANKED;
}
/* Ready for the next time. */
static inline void style_again(Style *s,int item) {
    const StyleItem *d=s->item+item;
    StyleTally *t=s->tally+item;
    if(t->state==STYLE_BANKED) {
        ++t->count;
        if(t->level<d->top) t->level=(uint8_t)(t->level+d->climb);
    }
    t->current=t->raw=0;
    t->state=STYLE_READY;
    s->awake&=~(1u<<item);
}
static inline void style_trigger(Style *s,int item,int strength) {
    const StyleItem *d=s->item+item;
    StyleTally *t=s->tally+item;
    if(!(d->kinds&s->kind) || (d->most>=0 && t->count>=d->most) || t->state==STYLE_BANKED) return;
    t->strength=strength;
    t->last=s->now;
    if(d->lasting) {
        if(t->state!=STYLE_READY) return;
        t->state=STYLE_RUNNING;
        t->start=s->now;
    } else {
        int sum=style_more(d,t);
        if(d->rate<0?sum>=d->limit:sum<=d->limit) return;
        t->current=sum;
        style_bank(t);
    }
    s->awake|=1u<<item;
}
static inline void style_level(Style *s,int item) { s->tally[item].level=1; }
static inline void style_count(Style *s) {
    s->sum=0;
    for(int i=1;i<STYLE_ITEMS;i++) s->sum+=s->tally[i].total/4096;
}
static inline void style_tick(Style *s) {
    int i=0, banked=0;
    for(unsigned left=s->awake;left;left>>=1,i++) {
        const StyleItem *d=s->item+i;
        StyleTally *t=s->tally+i;
        if(!(left&1)) continue;
        if(t->state!=STYLE_RUNNING) style_note(s,i);
        if(t->state==STYLE_BANKED) {
            banked=1;
            style_again(s,i);
            continue;
        }
        int since=s->now-t->last;
        if(since>d->pause) {
            if(t->state==STYLE_RUNNING) {
                style_again(s,i);
                continue;
            }
            style_bank(t);
            banked=1;
        } else if(since<2) t->current=style_more(d,t);
        if(t->state==STYLE_RUNNING && s->now-t->start>d->least && (d->rate>0?t->raw>d->limit:t->raw<d->limit)) {
            ++t->count;
            t->state=STYLE_VALID;
        }
    }
    if(banked) style_count(s);
}

/* A mass of the original's collisions weighs 1.93 times the change of speed. */
static inline int style_force(int hit) { return (hit*494)>>8; }
static inline void style_dirty(Style *s) { s->section_clean=s->lap_clean=s->race_clean=0; }
static inline void style_hits(Style *s,const StyleStep *f) {
    int force=style_force(f->hit), traffic=style_force(f->traffic_hit);
    if(force<5*256) return;
    if(force>10*256) style_dirty(s);
    if(style_force(f->car_hit)>=5*256) {
        if(traffic>=5*256) style_trigger(s,STYLE_TRAFFIC,traffic<40*256?(traffic*205+4096)>>13:256);
        style_level(s,STYLE_MISS);
    }
    s->hit=s->now;
}
/* A clean part of the race counts, and the next one counts more. After a hit it starts again. */
static inline void style_part(Style *s,int item,int *clean) {
    if(*clean) style_trigger(s,item,256);
    else style_level(s,item);
    *clean=1;
}
static inline void style_parts(Style *s,int gate,int lap,int first) {
    if(gate>s->gate) {
        s->gate=gate;
        style_part(s,STYLE_SECTION,&s->section_clean);
    }
    if(lap>s->lap) {
        s->lap=lap;
        style_part(s,STYLE_LAP,&s->lap_clean);
        if(first) style_trigger(s,STYLE_LEAD,256);
        else style_level(s,STYLE_LEAD);
    }
}
/* More than 5 degrees above 25 m/s, on the road. The strength is the speed times the angle, over 20. */
static inline void style_slide(Style *s,const StyleStep *f) {
    int angle=style_size(f->slip);
    if(angle<=5*256 || f->speed<=25*256 || f->air) return;
    int strength=((((f->speed*angle)>>10)*915)+(1<<17))>>18;
    style_trigger(s,STYLE_SLIDE,strength<256?strength:256);
}
/* More than 0.75 m above the road, and not thrown up there by a hit. Who has to be put back on the road gets nothing. */
static inline void style_fly(Style *s,const StyleStep *f) {
    const int counts=s->tally[STYLE_AIR].state==STYLE_VALID;
    if(f->back && (s->awake>>STYLE_AIR&1)) {
        style_again(s,STYLE_AIR);
        for(int i=0;i<s->count;i++) if(s->news[i].item==STYLE_AIR) {
            --s->count;
            for(;i<s->count;i++) s->news[i]=s->news[i+1];
        }
    } else if(f->air>75 && (counts || s->now-s->hit>30)) style_trigger(s,STYLE_AIR,256);
}
/* The square of the distance between the outlines of two cars, and zero where they touch. */
static inline int style_gap(const StyleStep *f,int i) {
    int along=style_size(f->car[i].ahead)-1088, across=style_size(f->car[i].across)-448;
    if(along>480 || across>480) return 481*481;
    if(along<0) along=0;
    if(across<0) across=0;
    return along*along+across*across;
}
/* A quick pass at less than 1.5 m counts once the other car is 1.875 m away.
 * It moves the same way here, never against the player as in the original, so
 * half of the original's difference in speed is enough. */
static inline void style_miss(Style *s,const StyleStep *f) {
    enum { FAST=5150, NEAR=384*384, AWAY=480*480 };
    if(s->touched && (s->touched>f->cars || style_gap(f,s->touched-1)>AWAY)) s->touched=0;
    if(f->back || f->speed<=FAST || s->now-s->hit<=30) {
        s->missing=0;
        return;
    }
    if(!s->missing) {
        for(int i=0;i<f->cars && !s->missing;i++) {
            int gap=style_gap(f,i);
            if(gap>=NEAR || !gap || s->touched==i+1) continue;
            int along=f->speed-f->car[i].speed, across=f->side-f->car[i].side;
            if(along*along+across*across>FAST*FAST) s->missing=i+1;
        }
        return;
    }
    int gap=s->missing>f->cars?AWAY+1:style_gap(f,s->missing-1);
    if(gap>AWAY) style_trigger(s,STYLE_MISS,256);
    else if(!gap) s->touched=s->missing;
    else return;
    s->missing=0;
}
/* How much another car shelters the player, Q8. It has to be ahead on its own
 * way, within 18 degrees and within a reach that grows with its speed. */
static inline int style_draft(const StyleStep *f,int i) {
    static const short step[6]={256,230,192,141,77,0};
    int ahead=f->car[i].ahead, across=f->car[i].across, speed=f->car[i].speed, side=f->car[i].side;
    if(ahead<=0 || ahead>60*256 || speed<256 || 3*style_size(across)>2*ahead || 2*style_size(side)>speed) return 0;
    int angle=style_ratio(style_size(across),ahead), way=style_ratio(style_size(side),speed);
    angle=(across<0?-angle:angle)-(side<0?-way:way);
    int cone=256-((10*angle*angle)>>8);
    if(cone<=0) return 0;
    int reach=speed<=5*256?((speed-256)*5)>>1:10*256+(((speed-5*256)*353)>>10);
    reach=(reach*cone)>>8;
    if(ahead>=reach) return 0;
    int at=5*style_ratio(ahead,reach), low=at>>8;
    return step[low]+(((step[low+1]-step[low])*(at&255))>>8);
}
/* The drift tracks. Cars turn at most 24 degrees from their way here, so the
 * angles of a chained drift are two thirds of the original's. */
static inline void style_drift(Style *s,const StyleStep *f) {
    enum { WIDE=3911, BACK=2607, FAST=4578 };
    int force=style_force(f->hit);
    if(!f->valid) {
        s->peak=s->marks=0;
        style_level(s,STYLE_CHAIN);
    } else {
        int next=STYLE_LONG+s->marks;
        if(next<=STYLE_LONGEST && f->chain>s->item[next].least) {
            style_trigger(s,next,256);
            ++s->marks;
        }
        if(!s->peak || (f->slip*s->peak>0 && style_size(f->slip)>style_size(s->peak))) s->peak=f->slip;
    }
    if(force>5*256) {
        style_dirty(s);
        if(!f->car_hit) style_trigger(s,STYLE_WALL,force<100*256?force:100*256);
    }
    if(f->valid && f->gaining && f->slip*s->peak<0 && style_size(f->slip)>BACK) {
        if(style_size(s->peak)>WIDE && f->speed>FAST) style_trigger(s,STYLE_CHAIN,256);
        s->peak=f->slip;
    }
}
/* Once for each step of the race and of the countdown before it. */
static inline void style_update(Style *s,const StyleStep *f) {
    if(!s->item || s->over) return;
    ++s->now;
    if(f->live) {
        style_hits(s,f);
        style_parts(s,f->gate,f->lap,f->place==1);
        style_slide(s,f);
        style_fly(s,f);
        style_miss(s,f);
        if(f->racers>1 && f->time>60 && f->time<90 && f->place==1) style_trigger(s,STYLE_START,256);
        if(f->speed>20*256) {
            int draft=0;
            for(int i=0;i<f->cars;i++) draft+=style_draft(f,i);
            if(draft>64) style_trigger(s,STYLE_DRAFT,draft<230?draft:230);
        }
        if(s->kind==STYLE_DRIFT) style_drift(s,f);
    } else if(f->purge) style_trigger(s,STYLE_PURGE,256);
    style_tick(s);
}
/* The end of the race. laps are all that it has, limit is the time of a race
 * against the clock or zero. A wreck or a blown engine takes everything away. */
static inline void style_finish(Style *s,const StyleStep *f,int laps,int limit,int lost) {
    if(!s->item || s->over) return;
    s->over=1;
    ++s->now;
    style_parts(s,f->gate,f->lap,f->place==1);
    if(!lost && s->race_clean && f->lap>=laps) style_trigger(s,STYLE_RACE,256);
    if(f->racers>1 || s->kind==STYLE_DRIFT) {
        if(!lost && f->place==1) style_trigger(s,STYLE_VICTORY,256);
    } else if(!lost && f->time<limit) {
        int saved=limit-f->time;
        style_trigger(s,STYLE_TIME,saved<18000?(saved*17476)>>12:300*256);
    }
    style_count(s);
    if(lost && s->sum>0) {
        int all=s->sum<STYLE_FULL/4096?s->sum*4096:STYLE_FULL;
        s->tally[lost].total=s->tally[lost].current=-all;
        s->tally[lost].state=STYLE_BANKED;
        s->awake|=1u<<lost;
    }
    for(int i=0;i<STYLE_ITEMS;i++) {
        StyleTally *t=s->tally+i;
        if(!(s->awake>>i&1)) continue;
        if(t->state==STYLE_VALID) style_bank(t);
        if(t->state==STYLE_BANKED) style_note(s,i);
        style_again(s,i);
    }
    style_count(s);
}

/* What the player's account gets for a race: whole stars, at least one, times the sum. */
static inline int style_award(int sum,int stars) {
    if(sum<=0) return 0;
    return sum*(stars>>8?stars>>8:1);
}
/* The stars of a car in Q8, for the levels of its looks. Zero is what it came with. */
static inline int style_stars(const StyleTable *t,const uint8_t level[STYLE_LOOKS]) {
    int sum=0, low=0;
    for(int i=0;i<STYLE_LOOKS;i++) if(level[i]) sum+=t->worth[i][level[i]-1];
    for(int i=0;i<5;i++) {
        int high=t->star[i];
        if(sum<high) return (i<<8)+style_ratio(sum-low,high-low);
        low=high;
    }
    return 5<<8;
}
/* How many prizes the player has with so many points. They are the first ones of the table. */
static inline int style_prizes(const StyleTable *t,unsigned points) {
    int count=0;
    while(count<(int)t->prizes && t->prize[count].points<=points) ++count;
    return count;
}
