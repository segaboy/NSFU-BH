/* SPDX-License-Identifier: Apache-2.0 */
#include <assert.h>
#include <string.h>
#include "profile.h"

/* Steps to one side until the values of the page come back, and how many there are. */
static int around(unsigned kind,int option,int step) {
    unsigned word=0, seen=0;
    int laps=1, count=0;
    for (;;) {
        int value=option==QUICK_LAPS?quick_laps(kind,word,laps):option==QUICK_RIVALS?quick_rivals(kind,word):
                  option==QUICK_TRAFFIC?quick_traffic(kind,word):(int)quick_skill(word,QUICK_PRO);
        assert(value>=0 && value<32);
        if (seen>>value&1) return count;
        seen|=1u<<value;
        ++count;
        if (option==QUICK_LAPS) word=quick_turn_laps(kind,word,&laps,step);
        else if (option==QUICK_RIVALS) word=quick_turn_rivals(word,step);
        else if (option==QUICK_TRAFFIC) word=quick_turn_traffic(kind,word,step);
        else word=quick_turn_skill(word,QUICK_PRO,step);
        assert(laps>=1 && laps<=3);
    }
}

int main(void) {
    /* Without a change every race is the one of board v19, and nobody else is out in a free run. */
    for (unsigned kind=0;kind<QUICK_KINDS;kind++) {
        int free=kind==QUICK_FREE;
        assert(quick_rivals(kind,0)==(free?0:3) && quick_traffic(kind,0)==(free?0:3) && quick_catching(kind,0));
        for (int laps=1;laps<4;laps++)
            assert(quick_laps(kind,0,laps)==(kind==QUICK_CIRCUIT || kind==QUICK_DRIFT?laps:kind==QUICK_KNOCKOUT?3:1));
    }
    /* A save with any other word is still a race. */
    for (unsigned kind=0;kind<QUICK_KINDS;kind++) for (unsigned word=0;word<2048;word++) for (int laps=1;laps<4;laps++) {
        int number=quick_laps(kind,word,kind==QUICK_DRIFT?1:laps);
        assert(number>=1 && number<=(quick_has(kind,QUICK_LAPS)?quick_most(kind):3));
        assert(quick_rivals(kind,word)>=0 && quick_rivals(kind,word)<=3 && quick_traffic(kind,word)>=0 && quick_traffic(kind,word)<=3);
        if (!quick_has(kind,QUICK_RIVALS)) assert(quick_rivals(kind,word)==quick_rivals(kind,0));
        if (!quick_has(kind,QUICK_TRAFFIC)) assert(quick_traffic(kind,word)==quick_traffic(kind,0));
        if (!quick_has(kind,QUICK_CATCH)) assert(quick_catching(kind,word));
    }
    /* A list goes round to either side. */
    for (int step=-1;step<2;step+=2) {
        assert(around(QUICK_CIRCUIT,QUICK_LAPS,step)==9 && around(QUICK_DRIFT,QUICK_LAPS,step)==3);
        for (unsigned kind=0;kind<QUICK_KINDS;kind++) {
            if (quick_has(kind,QUICK_RIVALS)) assert(around(kind,QUICK_RIVALS,step)==4);
            if (quick_has(kind,QUICK_TRAFFIC)) assert(around(kind,QUICK_TRAFFIC,step)==4);
        }
        assert(around(0,QUICK_SKILL,step)==3);
    }
    /* To the right there are more of them, and the rivals get better. */
    assert(quick_rivals(QUICK_CIRCUIT,quick_turn_rivals(0,1))==0 && quick_rivals(QUICK_CIRCUIT,quick_turn_rivals(0,-1))==2);
    assert(quick_traffic(QUICK_SPRINT,quick_turn_traffic(QUICK_SPRINT,0,-1))==2 && quick_traffic(QUICK_FREE,quick_turn_traffic(QUICK_FREE,0,1))==1);
    assert(quick_skill(0,QUICK_CLUB)==QUICK_CLUB && quick_skill(0,QUICK_PRO)==QUICK_PRO && quick_skill(~0u,QUICK_CLUB)==QUICK_PRO);
    assert(quick_skill(quick_turn_skill(0,QUICK_CLUB,1),0)==QUICK_SEMI && quick_skill(quick_turn_skill(0,QUICK_CLUB,-1),0)==QUICK_PRO);
    assert(quick_skill(quick_turn_skill(0,QUICK_PRO,1),QUICK_PRO)==QUICK_CLUB && quick_skill(quick_turn_skill(0,QUICK_PRO,-1),0)==QUICK_SEMI);
    /* No choice touches another one. */
    unsigned all=quick_turn_skill(quick_turn_traffic(QUICK_CIRCUIT,quick_turn_rivals(QUICK_ALONE,-1),-1),0,1);
    assert(quick_rivals(QUICK_CIRCUIT,all)==2 && quick_traffic(QUICK_CIRCUIT,all)==2 && quick_skill(all,0)==QUICK_SEMI &&
           !quick_catching(QUICK_CIRCUIT,all) && quick_laps(QUICK_CIRCUIT,all,3)==3);
    /* Board v19 only knows three laps of a circuit. Once it has set fewer, the others are forgotten. */
    int laps=3;
    unsigned word=quick_turn_laps(QUICK_CIRCUIT,QUICK_ALONE|5,&laps,1);
    assert(laps==3 && quick_laps(QUICK_CIRCUIT,word,laps)==4 && (word&31)==(QUICK_ALONE|5));
    assert(quick_laps(QUICK_CIRCUIT,word,2)==2);
    assert(!quick_catching(QUICK_CIRCUIT,QUICK_ALONE) && quick_catching(QUICK_DRAG,QUICK_ALONE));

    /* A new save page has the races as they come. */
    static Extras more;
    extras_open(&more);
    for (int kind=0;kind<QUICK_KINDS;kind++) assert(!more.quick[kind]);
    assert(!more.stats.metres);

    /* The statistics count each race once, and never turn over. */
    Stats *s=&more.stats;
    stats_race(s,STATS_SPRINT,1,250,0);
    stats_race(s,STATS_SPRINT,0,-40,0);
    stats_race(s,STATS_DRAG,0,0,1);
    stats_road(s,1072);
    stats_road(s,-5);
    assert(s->kind[STATS_SPRINT].starts==2 && s->kind[STATS_SPRINT].wins==1 && s->kind[STATS_SPRINT].style==250);
    assert(s->kind[STATS_DRAG].starts==1 && !s->kind[STATS_DRAG].wins && s->totaled==1 && s->metres==1072);
    assert(!s->kind[STATS_CIRCUIT].starts && !s->kind[STATS_DRIFT].starts);
    s->kind[STATS_DRIFT].starts=s->kind[STATS_DRIFT].wins=STATS_MOST;
    s->kind[STATS_DRIFT].style=STATS_RICHEST-3;
    s->metres=~0u-3;
    stats_race(s,STATS_DRIFT,1,10,0);
    stats_road(s,10);
    assert(s->kind[STATS_DRIFT].starts==STATS_MOST && s->kind[STATS_DRIFT].wins==STATS_MOST && s->kind[STATS_DRIFT].style==STATS_RICHEST);
    assert(s->metres==~0u);
    /* Percents are cut off, as in the PC game. */
    assert(!stats_percent(0,0) && !stats_percent(0,7) && stats_percent(1,3)==33 && stats_percent(2,3)==66 && stats_percent(7,7)==100);
    assert(stats_percent(STATS_MOST-1,STATS_MOST)==99);
    /* 12,345 metres are 123 tenths of a kilometre and 76 of a mile. */
    assert(stats_distance(12345,0)==123 && stats_distance(12345,1)==76 && stats_distance(~0u,1)>26600000);
    return 0;
}
