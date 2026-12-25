/* SPDX-License-Identifier: Apache-2.0
 * What the player has done in all races so far, by the four kinds of the PC
 * game: a lap knockout is one of the circuits, and a time trial one of the
 * sprints. A race counts once, when it is over. See re-nfsu's race_stats.h. */
#pragma once

enum { STATS_CIRCUIT, STATS_SPRINT, STATS_DRAG, STATS_DRIFT, STATS_KINDS };
enum { STATS_MOST=999999, STATS_RICHEST=99999999 }; /* Races, and points. */
typedef struct {
    struct { unsigned starts, wins, style; } kind[STATS_KINDS];
    unsigned totaled;                  /* Cars, in drag races. */
    unsigned metres;                   /* Also those of the races that the player has left, and of the free runs. */
} Stats;

static inline unsigned stats_sum(unsigned a,unsigned b,unsigned most) { return b>most || a+b>most?most:a+b; }
static inline void stats_race(volatile Stats *s,int kind,int won,int style,int totaled) {
    s->kind[kind].starts=stats_sum(s->kind[kind].starts,1,STATS_MOST);
    s->kind[kind].wins=stats_sum(s->kind[kind].wins,!!won,STATS_MOST);
    s->kind[kind].style=stats_sum(s->kind[kind].style,style>0?(unsigned)style:0,STATS_RICHEST);
    s->totaled=stats_sum(s->totaled,!!totaled,STATS_MOST);
}
static inline void stats_road(volatile Stats *s,int metres) {
    if (metres>0) s->metres=s->metres+(unsigned)metres<s->metres?~0u:s->metres+(unsigned)metres;
}
/* Whole percents, as in the PC game. The ARM60 cannot divide. */
static inline int stats_percent(unsigned wins,unsigned starts) {
    int percent=0;
    if (!starts) return 0;
    for (wins*=100;wins>=starts;wins-=starts) ++percent;
    return percent;
}
/* A tenth of a kilometre or of a mile. */
static inline unsigned stats_distance(unsigned metres,int miles) {
    unsigned tenths=metres/100;
    return miles?tenths/256*159+((tenths%256*159)>>8):tenths;
}
