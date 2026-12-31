/* SPDX-License-Identifier: Apache-2.0
 * The rules of the career: which events are open, what they pay, and what the
 * player may buy. Adapted from Michael Malura's re-nfsu, engine/game/career.cpp
 * and career_run.cpp. See NOTICE. The changes are listed in docs/career.md.
 * Nothing in here touches the board, so tests/career.c runs it on a PC too.
 * scripts/career.py writes the table and checks its limits. */
#pragma once
#include <stdint.h>
#include "bodywork.h"
#include "style.h"
enum { CAREER_SLOTS=128, CAREER_STAGES=4, CAREER_RIVALS=3, CAREER_NEEDS=6, CAREER_REWARDS=8, CAREER_OPEN=12,
       CAREER_PARTS=9, CAREER_LOOKS=3, CAREER_COATS=COAT_KINDS-1, CAREER_ZONES=126, CAREER_CARS=24, CAREER_TEXT=512, CAREER_NEVER=255, CAREER_RICHEST=999999,
       CAREER_LAYERS=4, CAREER_STICKERS=7 };
enum { KIND_TOURNAMENT=1, KIND_SAFETY=8 };
/* Among the rewards of an event, a prize: 128 plus its bit in CareerPrizes. First come the unique parts of the body by
 * their kind of shape.h, from PRIZE_PART on those of parts.h, and the last one stands for the vinyls that nobody sells. */
enum { CAREER_PRIZE=128, PRIZE_PART=16, PRIZE_VINYLS=31 };
enum { CAREER_FINE, CAREER_LOCKED, CAREER_POOR, CAREER_SAFETY_FIRST, CAREER_PARTS_FIRST, CAREER_STARS_FIRST };

typedef struct {
    char title[48], name[CAREER_RIVALS][12];
    uint8_t kind, event, stages, rivals;            /* An event of race.c. */
    uint8_t need[CAREER_NEEDS], any, traffic;       /* Events to win first, all of them or any. */
    uint8_t course[CAREER_STAGES], laps[CAREER_STAGES];
    uint8_t skill[3][CAREER_RIVALS];                /* 0 to 9 by difficulty and rival. */
    uint8_t ride[CAREER_RIVALS];                    /* The places of their cars in HubCast, or CAREER_NEVER for any. */
    /* Three levels of nine parts, from 32 on of three looks, cars from 64 on, and from 96 on of ten parts of the body.
     * The next two are the places for stickers on the sides and on the hood. Behind them come the prizes. */
    uint8_t reward[CAREER_REWARDS];
    uint32_t purse[3], limit[3], factor[3], band;   /* Limits in 1/60 s, for a race against the clock. */
} CareerEvent;
/* The car that the game lends the player for the first event. All that it wears is in the words of the save page. */
typedef struct {
    uint32_t car;                                   /* Counts from one. */
    uint32_t look, coat[2], levels;                 /* As in CareerLooks and CareerCoat. */
    uint32_t layer[CAREER_LAYERS], sticker[CAREER_STICKERS], accent; /* As in Extras of profile.h. */
} CareerLoan;
/* The place of an event is its number. An empty place has the kind CAREER_NEVER. */
typedef struct {
    uint32_t magic, events, final;
    uint32_t price[CAREER_PARTS][3], look_price[CAREER_LOOKS][3], worth[CAREER_CARS], coat_price[CAREER_COATS][3];
    /* The event that unlocks each of them. The looks are paint, tint and neon, as in looks.h. The coats are the
     * parts of the body in the order of shape.h, without the body itself. */
    uint8_t part_by[CAREER_PARTS*3], car_by[CAREER_CARS], look_by[CAREER_LOOKS*3], coat_by[CAREER_COATS*3], zone_by[2];
    CareerEvent event[CAREER_SLOTS];
    CareerLoan loan;
} CareerTable;
#define CAREER_MAGIC 0x3143484eu /* NHC1 */
_Static_assert(sizeof(CareerEvent)==164 && sizeof(CareerLoan)==68 && sizeof(CareerTable)==464+CAREER_SLOTS*164+68,"layout of the career");
_Static_assert(STYLE_EVENTS==CAREER_SLOTS && STYLE_LOOKS==CAREER_COATS+CAREER_LOOKS,"the stars belong to another career");

/* What the save page keeps. */
typedef struct {
    uint32_t car;            /* Counts from one. Zero before the first car. */
    uint32_t level;          /* Easy, medium or hard, as picked last. */
    uint32_t cash, earned;
    uint32_t bought;         /* A bit for each level of each part. */
    uint32_t fitted;         /* A mix of parts.h. */
    uint32_t won[4], used;   /* A bit for each event, and for each safety race that is over. */
    uint32_t races, wins;
} Career;
typedef struct {
    uint32_t worn;           /* A look of looks.h. */
    uint32_t owned[CAREER_LOOKS]; /* A bit for each tint and each neon light. Paint needs none. */
} CareerLooks;

/* What the player has won beyond the purses. It lies in another place of the save, which older ones have empty. */
typedef struct {
    uint32_t taken;          /* A bit for each event that has prizes, in their order: the player took one of them. */
    uint32_t gained;         /* What it was, a bit for each kind of prize. */
} CareerPrizes;

static inline int career_won(const volatile Career *c,unsigned event) { return c->won[event>>5]>>(event&31)&1; }
/* Something that an event unlocks. */
static inline int career_free(const CareerTable *t,const volatile Career *c,unsigned event) {
    return event==CAREER_NEVER || career_won(c,event) || career_won(c,t->final);
}
static inline int career_part_free(const CareerTable *t,const volatile Career *c,int part,int level) {
    return !level || career_free(t,c,t->part_by[3*part+level-1]);
}
static inline int career_bought(const volatile Career *c,int part,int level) {
    return !level || (c->bought>>(3*part+level-1)&1);
}
/* What the unlocked levels cost that the player has not bought. Their number goes to count. */
static inline unsigned career_missing(const CareerTable *t,const volatile Career *c,int *count) {
    unsigned cost=0;
    *count=0;
    for(int part=0;part<CAREER_PARTS;part++) for(int level=1;level<4;level++) {
        if(career_bought(c,part,level) || !career_part_free(t,c,part,level)) continue;
        cost+=t->price[part][level-1];
        ++*count;
    }
    return cost;
}
/* What the player's car gets for its looks, and what the events ask for. */
typedef struct {
    const uint8_t *asked;    /* Whole stars for each event. Without any table this is zero. */
    int stars;
    unsigned next;           /* The price of the cheapest level that is worth more than what the car wears, or zero. */
} CareerStars;
static inline int career_dull(const CareerStars *l,unsigned event) { return l->asked && l->asked[event]>l->stars>>8; }
static inline int career_ready(const CareerTable *t,const volatile Career *c,unsigned event) {
    const CareerEvent *e=t->event+event;
    int all=1, any=0;
    if(!event || e->kind==CAREER_NEVER || e->kind==KIND_SAFETY || career_won(c,event)) return 0;
    for(int i=0;i<CAREER_NEEDS && e->need[i]!=CAREER_NEVER;i++) {
        if(career_won(c,e->need[i])) any=1;
        else all=0;
    }
    return e->any?any:all;
}
/* The events on the map in their order. A player who is left with tournaments
 * and cannot pay for the parts or the looks they ask for gets a safety race. */
static inline int career_open(const CareerTable *t,volatile Career *c,const CareerStars *l,uint8_t list[CAREER_OPEN]) {
    int count=0, stuck=0, dull=1, missing;
    for(unsigned i=0;i<CAREER_SLOTS;i++) {
        if(!career_ready(t,c,i)) continue;
        if(t->event[i].kind!=KIND_TOURNAMENT) stuck=-1;
        else if(!stuck) stuck=1;
        if(!career_dull(l,i)) dull=0;
        if(count<CAREER_OPEN) list[count++]=(uint8_t)i;
    }
    if(stuck<=0 || (career_missing(t,c,&missing)<=c->cash && !(dull && l->next>c->cash))) return count;
    for(int again=0;again<2;again++) {
        int bit=0;
        for(unsigned i=0;i<CAREER_SLOTS;i++) {
            if(t->event[i].kind!=KIND_SAFETY) continue;
            if(!(c->used>>bit++&1)) {
                int k=count<CAREER_OPEN?count++:CAREER_OPEN-1;
                for(;k && list[k-1]>i;k--) list[k]=list[k-1];
                list[k]=(uint8_t)i;
                return count;
            }
        }
        c->used=0; /* All of them are over. They start again. */
    }
    return count;
}
/* Why an event on the map cannot start. */
static inline int career_lock(const CareerTable *t,const volatile Career *c,const CareerStars *l,const uint8_t *list,int count,
                              unsigned event) {
    int missing;
    if(t->event[event].kind==KIND_SAFETY) return CAREER_FINE;
    if(career_dull(l,event)) return CAREER_STARS_FIRST;
    for(int i=0;i<count;i++) if(t->event[list[i]].kind==KIND_SAFETY) return CAREER_SAFETY_FIRST;
    if(t->event[event].kind!=KIND_TOURNAMENT) return CAREER_FINE;
    career_missing(t,c,&missing);
    return missing?CAREER_PARTS_FIRST:CAREER_FINE;
}
/* Only a win pays. A safety race pays by how far the player has come. */
static inline unsigned career_purse(const CareerTable *t,const uint8_t *list,int count,unsigned event,int level) {
    static const uint32_t rescue[3][3]={{225,300,375},{525,700,825},{2250,3000,3750}};
    unsigned first=0;
    if(t->event[event].kind!=KIND_SAFETY) return t->event[event].purse[level];
    for(int i=count-1;i>=0;i--) if(t->event[list[i]].kind!=KIND_SAFETY) first=list[i];
    return rescue[first<50?0:first<78?1:2][level];
}
/* Fit a level of a part. The first time it costs money. */
static inline int career_buy(const CareerTable *t,volatile Career *c,int part,int level) {
    if(!career_bought(c,part,level)) {
        unsigned price=t->price[part][level-1];
        if(!career_part_free(t,c,part,level)) return CAREER_LOCKED;
        if(price>c->cash) return CAREER_POOR;
        c->cash-=price;
        c->bought|=1u<<(3*part+level-1);
    }
    c->fitted=(c->fitted&~(3u<<2*part))|(unsigned)level<<2*part;
    return CAREER_FINE;
}
/* The third level of paint brings the second one along. */
static inline int career_look_free(const CareerTable *t,const volatile Career *c,int look,int level) {
    return !level || (!look && level==1) || career_free(t,c,t->look_by[3*look+level-1]) ||
           (!look && level==2 && career_free(t,c,t->look_by[2]));
}
static inline unsigned career_look_cost(const CareerTable *t,const volatile CareerLooks *l,int look,unsigned number,int level) {
    return level && !(l->owned[look]>>(number&31)&1)?t->look_price[look][level-1]:0;
}
/* Pay for a paint, a tint or a neon light. The player only pays for the first time. */
static inline int career_look_buy(const CareerTable *t,volatile Career *c,volatile CareerLooks *l,int look,unsigned number,int level) {
    unsigned cost=career_look_cost(t,l,look,number,level);
    if(!career_look_free(t,c,look,level)) return CAREER_LOCKED;
    if(cost>c->cash) return CAREER_POOR;
    c->cash-=cost;
    if(look && number) l->owned[look]|=1u<<(number&31);
    return CAREER_FINE;
}
/* The same for a part of the body. place is its bit from coat_place(). Nobody sells the prizes. */
static inline int career_coat_free(const CareerTable *t,const volatile Career *c,int kind,int level) {
    return !level || (level<COAT_PRIZE && career_free(t,c,t->coat_by[3*(kind-1)+level-1]));
}
static inline unsigned career_coat_cost(const CareerTable *t,const volatile CareerCoat *l,int kind,unsigned place,int level) {
    return level && level<COAT_PRIZE && !coat_owned(l,place)?t->coat_price[kind-1][level-1]:0;
}
static inline int career_coat_buy(const CareerTable *t,volatile Career *c,volatile CareerCoat *l,int kind,unsigned number,
                                  unsigned place,int level) {
    unsigned cost=career_coat_cost(t,l,kind,place,level);
    if(!career_coat_free(t,c,kind,level) && !coat_owned(l,place)) return CAREER_LOCKED;
    if(cost>c->cash) return CAREER_POOR;
    c->cash-=cost;
    coat_wear(l,kind,number,place,level);
    return CAREER_FINE;
}
/* The places for stickers cost nothing. The windows are free from the start, the sides and then the hood are not. */
static inline int career_zone_free(const CareerTable *t,const volatile Career *c,int hood) { return career_free(t,c,t->zone_by[hood]); }
/* The stars of the player's car, for the levels of its looks in the order of style.h. */
static inline void career_shine(const CareerTable *t,const StyleTable *s,const volatile Career *c,
                                const uint8_t level[STYLE_LOOKS],CareerStars *l) {
    unsigned least=~0u;
    l->asked=s->asked;
    l->stars=style_stars(s,level);
    for(int i=0;i<STYLE_LOOKS;i++) for(int more=1;more<4;more++) {
        int look=i-CAREER_COATS, worn=level[i]?s->worth[i][level[i]-1]:0;
        unsigned price=look<0?t->coat_price[i][more-1]:t->look_price[look][more-1];
        if(s->worth[i][more-1]>worn && price<least && (look<0?career_coat_free(t,c,i+1,more):career_look_free(t,c,look,more)))
            least=price;
    }
    l->next=least==~0u?0:least;
}
/* The car that the player races with, counted from one. The first event is in the one on loan, and behind
 * it nobody has a car until the player picks one. */
static inline unsigned career_ride(const CareerTable *t,const volatile Career *c) {
    return c->car?c->car:career_won(c,0)?0:t->loan.car;
}
/* Whether the player's cash pays for a car that nobody trades in. */
static inline int career_first(const CareerTable *t,const volatile Career *c,unsigned car) {
    return career_free(t,c,t->car_by[car]) && t->worth[car]<=c->cash;
}
/* What another car costs. The old one is part of the payment. */
static inline unsigned career_trade_cost(const CareerTable *t,const volatile Career *c,unsigned car) {
    unsigned old=c->car?t->worth[c->car-1]:0;
    return t->worth[car]>old?t->worth[car]-old:0;
}
static inline int career_trade(const CareerTable *t,volatile Career *c,unsigned car) {
    unsigned cost=career_trade_cost(t,c,car);
    if(!career_free(t,c,t->car_by[car])) return CAREER_LOCKED;
    if(cost>c->cash) return CAREER_POOR;
    c->cash-=cost;
    c->car=car+1;
    return CAREER_FINE;
}
/* Nothing yet, not even a car. The purse of the first event pays for that. */
static inline void career_begin(volatile Career *c,int level) {
    c->car=c->cash=c->earned=c->bought=c->fitted=c->used=c->races=c->wins=0;
    for(int i=0;i<4;i++) c->won[i]=0;
    c->level=(unsigned)level;
}
static inline void career_finish(const CareerTable *t,volatile Career *c,unsigned event,unsigned purse,int won) {
    if(t->event[event].kind==KIND_SAFETY) {
        int bit=0;
        for(unsigned i=0;i<event;i++) bit+=t->event[i].kind==KIND_SAFETY;
        c->used|=1u<<bit;
    } else if(won) c->won[event>>5]|=1u<<(event&31);
    ++c->races;
    if(!won) return;
    c->cash=c->cash+purse>CAREER_RICHEST?CAREER_RICHEST:c->cash+purse;
    c->earned=c->earned+purse>CAREER_RICHEST?CAREER_RICHEST:c->earned+purse;
    ++c->wins;
}

/* The prizes of an event, a bit for each kind. */
static inline uint32_t career_prizes(const CareerEvent *e) {
    uint32_t all=0;
    for(int i=0;i<CAREER_REWARDS;i++) if(e->reward[i]>=CAREER_PRIZE && e->reward[i]!=CAREER_NEVER) all|=1u<<(e->reward[i]-CAREER_PRIZE);
    return all;
}
/* The first event that the player has won without taking one of its prizes, or zero. */
static inline unsigned career_owes(const CareerTable *t,const volatile Career *c,const volatile CareerPrizes *p) {
    unsigned bit=0;
    for(unsigned i=1;i<CAREER_SLOTS;i++) {
        if(!career_prizes(t->event+i)) continue;
        if(career_won(c,i) && !(p->taken>>bit&1)) return i;
        ++bit;
    }
    return 0;
}
static inline void career_take(const CareerTable *t,volatile CareerPrizes *p,unsigned event,uint32_t prizes) {
    unsigned bit=0;
    for(unsigned i=1;i<event;i++) bit+=career_prizes(t->event+i)!=0;
    p->taken|=1u<<bit;
    p->gained|=prizes;
}
/* The player's car as a mix of parts.h. The unique parts come on top of what the shop has fitted. */
static inline unsigned career_parts(const volatile Career *c,const volatile CareerPrizes *p) {
    return c->fitted|(p->gained>>PRIZE_PART&((1u<<CAREER_PARTS)-1))<<(2*CAREER_PARTS);
}

/* One event on its way. It outlives the race programs of its stages. */
enum { RUN_RACING, RUN_NEXT, RUN_WON, RUN_LOST };
typedef struct {
    uint32_t live;                /* The player is in the career and not in a quick race. */
    uint32_t event, stage, state;
    uint32_t place[4], points[4]; /* Of the rivals in the last race and altogether. The player is the last one. */
    uint32_t paid;                /* The purse of a win. */
} CareerRun;

static inline void career_start(volatile CareerRun *r,unsigned event) {
    r->event=event;
    r->stage=r->state=r->paid=0;
    for(int i=0;i<4;i++) r->place[i]=r->points[i]=0;
}
/* A race is over and place[] is set. The player has to finish every stage. In a
 * tournament places are worth 8, 6, 4 and 2 points, and the player wins a tie. */
static inline void career_race(const CareerEvent *e,volatile CareerRun *r,int finished) {
    int first=1;
    for(int i=0;i<4;i++) if(i==3 || i<e->rivals) r->points[i]+=10-2*r->place[i];
    for(int i=0;i<e->rivals;i++) if(r->points[i]>r->points[3]) first=0;
    if(e->kind!=KIND_TOURNAMENT) first=r->place[3]==1;
    r->state=!finished?RUN_LOST:r->stage+1<e->stages && e->kind==KIND_TOURNAMENT?RUN_NEXT:first?RUN_WON:RUN_LOST;
}

/* Repair what a damaged or older save page may hold. */
static inline void career_check(const CareerTable *t,volatile Career *c,unsigned cars) {
    unsigned car=0;
    if(c->car>cars || !career_won(c,0)) c->car=0;
    if(c->level>2) c->level=1;
    if(c->cash>CAREER_RICHEST) c->cash=0;
    c->bought&=(1u<<(3*CAREER_PARTS))-1;
    c->fitted&=(1u<<(2*CAREER_PARTS))-1;
    for(int part=0;part<CAREER_PARTS;part++)
        if(!career_bought(c,part,(int)(c->fitted>>2*part&3))) c->fitted&=~(3u<<2*part);
    /* Who has neither a car nor the cash for one begins with the first event again. */
    while(car<cars && !career_first(t,c,car)) ++car;
    if(!c->car && car==cars) c->won[0]&=~1u;
}
