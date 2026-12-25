/* SPDX-License-Identifier: Apache-2.0
 * What the player can change about a quick race: its laps, how many rivals
 * there are and how good, the traffic, and whether those who fall behind may
 * catch up. As in the PC game every kind of event keeps its own options. The
 * save has a word for each, and zero stands for the race as it comes. */
#pragma once
#include <stdint.h>

/* The kinds of event. The first six are those of race.c. A free run is one on the streets of the circuits and sprints, with
 * nobody to beat. */
enum { QUICK_CIRCUIT, QUICK_ATTACK, QUICK_KNOCKOUT, QUICK_DRIFT, QUICK_DRAG, QUICK_SPRINT, QUICK_FREE, QUICK_KINDS };
/* What there is to choose. */
enum { QUICK_LAPS=1, QUICK_RIVALS=2, QUICK_SKILL=4, QUICK_TRAFFIC=8, QUICK_CATCH=16 };
/* How skilled the rivals are. The last one was added behind the others, and lies between them. */
enum { QUICK_CLUB, QUICK_PRO, QUICK_SEMI, QUICK_SKILLS };
enum { QUICK_LONGEST=9, QUICK_USUAL=3, /* The most laps, and the most on the page of records that board v19 shares. */
       QUICK_ALONE=16 };               /* Nobody catches up. */

static const uint8_t quick_options[QUICK_KINDS]={
    [QUICK_CIRCUIT]=QUICK_LAPS|QUICK_RIVALS|QUICK_SKILL|QUICK_TRAFFIC|QUICK_CATCH,
    [QUICK_KNOCKOUT]=QUICK_SKILL|QUICK_TRAFFIC|QUICK_CATCH, /* It takes a lap for each of three rivals. */
    [QUICK_DRIFT]=QUICK_LAPS|QUICK_RIVALS|QUICK_SKILL,
    [QUICK_DRAG]=QUICK_RIVALS|QUICK_SKILL|QUICK_TRAFFIC,
    [QUICK_SPRINT]=QUICK_RIVALS|QUICK_SKILL|QUICK_TRAFFIC|QUICK_CATCH,
    [QUICK_FREE]=QUICK_TRAFFIC};
static inline int quick_has(unsigned kind,int option) { return quick_options[kind]&option; }

/* The rest of a word are two bits for the rivals who stay at home, two for the traffic, four for more laps and two for the skill. */
static inline int quick_rivals(unsigned kind,unsigned word) {
    return kind==QUICK_FREE?0:quick_has(kind,QUICK_RIVALS)?3-(int)(word&3):3;
}
/* Three cars are the usual traffic of a race, and none in a free run. */
static inline int quick_traffic(unsigned kind,unsigned word) {
    int level=quick_has(kind,QUICK_TRAFFIC)?(int)(word>>2&3):0;
    return kind==QUICK_FREE?level:3-level;
}
static inline int quick_catching(unsigned kind,unsigned word) { return !(quick_has(kind,QUICK_CATCH) && (word&QUICK_ALONE)); }
/* laps is the number on the page of records for a circuit, and one for a drift track. Only the longest of them can be longer. */
static inline int quick_most(unsigned kind) { return kind==QUICK_DRIFT?QUICK_USUAL:QUICK_LONGEST; }
static inline int quick_laps(unsigned kind,unsigned word,int laps) {
    int more=(int)(word>>5&15), first=kind==QUICK_DRIFT?1:QUICK_USUAL;
    if(kind==QUICK_KNOCKOUT) return QUICK_USUAL;
    if(!quick_has(kind,QUICK_LAPS)) return 1;
    if(laps!=first) return laps;
    return laps+more>quick_most(kind)?quick_most(kind):laps+more;
}

static inline int quick_around(int value,int step,int count) {
    value+=step;
    return value<0?count-1:value>=count?0:value;
}
/* The next word for a step to either side. */
static inline unsigned quick_turn_rivals(unsigned word,int step) {
    return (word&~3u)|(unsigned)quick_around((int)(word&3),-step,4);
}
static inline unsigned quick_turn_traffic(unsigned kind,unsigned word,int step) {
    return (word&~12u)|(unsigned)quick_around((int)(word>>2&3),kind==QUICK_FREE?step:-step,4)<<2;
}
/* Laps go into two places: *laps has up to three of a circuit, and the word the others. */
static inline unsigned quick_turn_laps(unsigned kind,unsigned word,int *laps,int step) {
    int next=quick_around(quick_laps(kind,word,*laps)-1,step,quick_most(kind))+1;
    int first=kind==QUICK_DRIFT?1:next<QUICK_USUAL?next:QUICK_USUAL;
    *laps=first;
    return (word&~(15u<<5))|(unsigned)(next-first)<<5;
}
/* The skills in the order of their strength, counted from one. An event without a choice has the usual one: that of the save's
 * first KiB, which all events shared before they had options. */
static inline unsigned quick_skill(unsigned word,unsigned usual) {
    static const uint8_t order[QUICK_SKILLS]={QUICK_CLUB,QUICK_SEMI,QUICK_PRO};
    unsigned own=word>>9&3;
    return own?order[own-1]:usual;
}
static inline unsigned quick_turn_skill(unsigned word,unsigned usual,int step) {
    int at=0;
    while(at<QUICK_SKILLS-1 && quick_skill((unsigned)(at+1)<<9,0)!=quick_skill(word,usual)) ++at;
    return (word&~(3u<<9))|(unsigned)(quick_around(at,step,QUICK_SKILLS)+1)<<9;
}
