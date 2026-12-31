/* SPDX-License-Identifier: Apache-2.0
 * The career between two pages of the menu: who starts in the race of an
 * event, and what its end brings. The rules are in career.h. */
#pragma once
#include "papers.h"
#ifndef CAREER /* tests/pack.c has no disc. */
#define CAREER ((const CareerTable *)HUB_CAREER)
#define RUN ((volatile CareerRun *)HUB_RUN)
#define SAVE (&RECORDS->career)
#define GAINED (&EXTRAS->prizes)
#define PAPERS ((const PaperTable *)HUB_PAPERS)
#define ROLL ((const uint8_t *)HUB_CREDITS)
#endif
/* The disc has a career, and the player is in it and not in a quick race. */
#define career_here() (hub_live() && CAREER->magic==CAREER_MAGIC)
#define career_live() (career_here() && RUN->live)
#define papers_here() (career_here() && PAPERS->magic==PAPER_MAGIC)

static const CareerEvent *career_event(void) { return CAREER->event+RUN->event; }
/* What drives the player's car. */
static inline unsigned career_worn(void) { return career_parts(SAVE,GAINED); }
static const CareerStars *career_stars(void); /* Of style_menu.h. */

/* In place of the field of a quick race. */
static void career_lineup(void) {
    static const short skill[]={0,28,57,85,114,142,171,199,228,256};
    const CareerEvent *e=career_event();
    unsigned level=SAVE->level;
    JOB->laps=e->laps[RUN->stage];
    JOB->pro=level==2;
    lineup.rivals=e->rivals;
    lineup.civilians=e->traffic;
    for(int i=0;i<e->rivals;i++) {
        lineup.skill[i]=skill[e->skill[level][i]];
        lineup.name[i]=e->name[i];
    }
    lineup.band=(int)e->band;
    lineup.points=(int)e->factor[level];
    lineup.limit=(int)e->limit[level];
    lineup.dry=!part_level(SAVE->fitted,PART_NITROUS);
}

/* The larger one is ahead. */
static int career_rank(int i) {
#ifdef NSFU_DRIFT_COURSE
    return points[i];
#else
    const PackCar *c=pack_cars+i;
    if(elimination && knockout.out[i]) return -knockout.out[i];
    return c->done?0x40000000-c->done:c->distance;
#endif
}
static void career_places(void) {
    for(int i=0;i<lineup.rivals;i++) {
        int place=1, mine=career_rank(i);
        for(int j=0;j<lineup.rivals;j++) {
            int other=career_rank(j);
            place+=other>mine || (other==mine && j<i);
        }
        RUN->place[i]=(unsigned)(place+(place>=driver.place));
    }
    RUN->place[3]=(unsigned)driver.place;
}
/* Once, at the end of a race. A tournament goes on after a stage that another
 * racer has won, but not after a blown engine. */
static void career_settle(void) {
    uint8_t list[CAREER_OPEN];
    int open, won, finished=driver.finish==1 || career_event()->kind==KIND_TOURNAMENT;
    unsigned purse;
    if(RUN->state!=RUN_RACING) return;
#ifdef NSFU_DRAG_COURSE
    if(drag.status) finished=0;
#endif
    career_places();
    career_race(career_event(),RUN,finished);
    if(RUN->state==RUN_NEXT) return;
    won=RUN->state==RUN_WON;
    open=career_open(CAREER,SAVE,career_stars(),list);
    purse=won?career_purse(CAREER,list,open,RUN->event,(int)SAVE->level):0;
    career_finish(CAREER,SAVE,RUN->event,purse,won);
    RUN->paid=purse;
}
